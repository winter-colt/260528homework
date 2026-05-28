from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import ceil
from random import uniform
import re
from time import sleep
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

from backend.config import DEFAULT_SLEEP_MAX, DEFAULT_SLEEP_MIN
from backend.auth.session_store import auth_cookie_configured, build_auth_status, build_session_with_saved_cookie

SUPPORTED_SOURCES = {"remote"}


class CrawlerBlockedError(RuntimeError):
    """Raised when the public Weibo page cannot be safely scraped."""


class ManualAuthRequiredError(RuntimeError):
    """Raised when remote crawling requires user-managed authentication."""

    def __init__(self, message: str):
        super().__init__(message)
        self.detail = {
            "code": "MANUAL_AUTH_REQUIRED",
            "message": message,
            "auth": build_auth_status(),
        }


@dataclass(frozen=True)
class CrawlSettings:
    source: str = "remote"
    max_posts: int = 8
    max_comments: int = 3
    sleep_min: float = DEFAULT_SLEEP_MIN
    sleep_max: float = DEFAULT_SLEEP_MAX
    date_start: str | None = None
    date_end: str | None = None


class SafeWeiboCrawler:
    SEARCH_URL = "https://s.weibo.com/weibo?q="
    COMMENT_URL = "https://m.weibo.cn/comments/hotflow"
    PAGE_SIZE_ESTIMATE = 10
    SEARCH_MAX_PAGES = 30
    COMMENT_SAMPLE_SIZE = 20
    COMMENT_POSTS_CAP = 400
    REQUEST_TIMEOUT_SECONDS = 15
    RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
    MAX_REQUEST_ATTEMPTS = 3
    USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )

    def crawl(self, keywords: list[str], settings: CrawlSettings) -> list[dict]:
        if settings.source not in SUPPORTED_SOURCES:
            raise ValueError(f"Unsupported source: {settings.source}")

        if settings.max_posts == 0:
            return []

        return self._crawl_public_pages(keywords, settings)

    def _normalize_text(self, text: str) -> str:
        return re.sub(r"\s+", " ", text).strip()

    def _strip_html(self, text: str) -> str:
        return BeautifulSoup(text, "html.parser").get_text(" ", strip=True)

    def _extract_count(self, text: str) -> int:
        match = re.search(r"(\d+)", text.replace(",", ""))
        return int(match.group(1)) if match else 0

    def _parse_created_at(self, raw_text: str) -> str:
        text = self._normalize_text(raw_text)
        now = datetime.now()

        if not text or text == "刚刚":
            return now.isoformat(timespec="seconds")

        month_day_match = re.search(r"(\d{2})月(\d{2})日\s+(\d{2}:\d{2})", text)
        if month_day_match:
            month, day, time_text = month_day_match.groups()
            return datetime.strptime(
                f"{now.year}-{month}-{day} {time_text}",
                "%Y-%m-%d %H:%M",
            ).isoformat(timespec="seconds")

        full_date_match = re.search(r"(\d{4})-(\d{2})-(\d{2})\s+(\d{2}:\d{2})", text)
        if full_date_match:
            year, month, day, time_text = full_date_match.groups()
            return datetime.strptime(
                f"{year}-{month}-{day} {time_text}",
                "%Y-%m-%d %H:%M",
            ).isoformat(timespec="seconds")

        today_match = re.search(r"今天\s+(\d{2}:\d{2})", text)
        if today_match:
            return datetime.strptime(
                f"{now:%Y-%m-%d} {today_match.group(1)}",
                "%Y-%m-%d %H:%M",
            ).isoformat(timespec="seconds")

        yesterday_match = re.search(r"昨天\s+(\d{2}:\d{2})", text)
        if yesterday_match:
            day = now - timedelta(days=1)
            return datetime.strptime(
                f"{day:%Y-%m-%d} {yesterday_match.group(1)}",
                "%Y-%m-%d %H:%M",
            ).isoformat(timespec="seconds")

        minute_match = re.search(r"(\d+)分钟", text)
        if minute_match:
            return (now - timedelta(minutes=int(minute_match.group(1)))).isoformat(timespec="seconds")

        return now.isoformat(timespec="seconds")

    def _parse_comment_created_at(self, raw_text: str) -> str:
        text = self._normalize_text(raw_text)
        if not text:
            return datetime.now().isoformat(timespec="seconds")
        try:
            parsed = datetime.strptime(text, "%a %b %d %H:%M:%S %z %Y")
            return parsed.astimezone().replace(tzinfo=None).isoformat(timespec="seconds")
        except ValueError:
            return self._parse_created_at(text)

    def _parse_comment_payload(self, payload: dict) -> list[dict]:
        data = payload.get("data") or {}
        items = data.get("data") or []
        parsed = []
        for item in items:
            comment_id = str(item.get("id") or item.get("idstr") or "").strip()
            if not comment_id:
                continue
            raw_content = item.get("text_raw") or item.get("text") or ""
            content = self._normalize_text(self._strip_html(raw_content))
            if not content:
                continue
            user_info = item.get("user") or {}
            parsed.append(
                {
                    "id": comment_id,
                    "author": self._normalize_text(user_info.get("screen_name") or "未知用户"),
                    "content": content,
                    "created_at": self._parse_comment_created_at(item.get("created_at") or ""),
                }
            )
        return parsed

    def _fetch_comment_payload(self, session: requests.Session, post_id: str) -> dict:
        headers = {
            "Referer": f"https://m.weibo.cn/detail/{post_id}",
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json, text/plain, */*",
        }
        params = {"id": post_id, "mid": post_id, "max_id_type": 0}
        response = self._safe_get(
            session,
            self.COMMENT_URL,
            settings=None,
            params=params,
            headers=headers,
            purpose="评论接口",
        )
        try:
            payload = response.json()
        except ValueError as exc:
            if "Sina Visitor System" in response.text or "passport.weibo" in response.text:
                raise ManualAuthRequiredError(
                    "评论采样需要通过微博访客验证，请重新完成认证并更新 Cookie。"
                ) from exc
            raise CrawlerBlockedError("评论接口返回了非预期内容。") from exc

        if payload.get("ok") == 0:
            message = payload.get("msg") or "评论接口返回异常。"
            if "登录" in message or "验证" in message or "权限" in message:
                raise ManualAuthRequiredError(
                    "评论采样需要通过微博访客验证，请重新完成认证并更新 Cookie。"
                )
            raise CrawlerBlockedError(message)

        return payload

    def _fetch_hot_comments(self, session: requests.Session, post_id: str) -> list[dict]:
        payload = self._fetch_comment_payload(session, post_id)
        return self._parse_comment_payload(payload)

    def _sleep_with_jitter(self, sleep_min: float, sleep_max: float, extra_delay: float = 0.0) -> None:
        lower = max(0.0, min(sleep_min, sleep_max))
        upper = max(lower, max(sleep_min, sleep_max))
        sleep(uniform(lower, upper) + max(0.0, extra_delay))

    def _safe_get(
        self,
        session: requests.Session,
        url: str,
        *,
        settings: CrawlSettings | None,
        purpose: str,
        params: dict | None = None,
        headers: dict | None = None,
    ) -> requests.Response:
        last_error: Exception | None = None
        for attempt in range(1, self.MAX_REQUEST_ATTEMPTS + 1):
            try:
                response = session.get(
                    url,
                    params=params,
                    headers=headers,
                    timeout=self.REQUEST_TIMEOUT_SECONDS,
                )
                if response.status_code in self.RETRYABLE_STATUS_CODES:
                    if attempt == self.MAX_REQUEST_ATTEMPTS:
                        response.raise_for_status()
                    if settings is not None:
                        self._sleep_with_jitter(settings.sleep_min, settings.sleep_max, extra_delay=attempt * 2.0)
                    continue
                response.raise_for_status()
                return response
            except requests.Timeout as exc:
                last_error = exc
            except requests.ConnectionError as exc:
                last_error = exc
            except requests.HTTPError as exc:
                status_code = exc.response.status_code if exc.response is not None else None
                if status_code in self.RETRYABLE_STATUS_CODES and attempt < self.MAX_REQUEST_ATTEMPTS:
                    last_error = exc
                    if settings is not None:
                        self._sleep_with_jitter(settings.sleep_min, settings.sleep_max, extra_delay=attempt * 2.0)
                    continue
                raise CrawlerBlockedError(f"{purpose}请求失败，HTTP {status_code or 'unknown'}。") from exc

            if attempt < self.MAX_REQUEST_ATTEMPTS:
                if settings is not None:
                    self._sleep_with_jitter(settings.sleep_min, settings.sleep_max, extra_delay=attempt * 2.0)
                continue
            raise CrawlerBlockedError(f"{purpose}请求失败：{last_error}") from last_error

        raise CrawlerBlockedError(f"{purpose}请求失败，已超过最大重试次数。")

    def _attach_comment_samples(
        self,
        session: requests.Session,
        posts: list[dict],
        settings: CrawlSettings,
    ) -> list[dict]:
        if settings.max_comments == 0 or not posts:
            return posts

        posts_cap = self.COMMENT_POSTS_CAP
        per_post_limit = self.COMMENT_SAMPLE_SIZE if settings.max_comments < 0 else min(
            self.COMMENT_SAMPLE_SIZE,
            settings.max_comments,
        )
        sampled_any = False
        errors: list[str] = []
        prioritized_posts = sorted(
            posts,
            key=lambda item: int(item.get("comments_count") or 0),
            reverse=True,
        )

        for post in prioritized_posts[:posts_cap]:
            self._sleep_with_jitter(settings.sleep_min, settings.sleep_max)
            try:
                comments = self._fetch_hot_comments(session, post["id"])
            except CrawlerBlockedError as exc:
                errors.append(str(exc))
                continue

            post_comments = comments[:per_post_limit]
            post["comments"] = post_comments
            if post_comments:
                sampled_any = True

        if settings.max_comments != 0 and not sampled_any and errors:
            raise CrawlerBlockedError(errors[0])

        return posts

    def _parse_feed_cards(self, html: str, keyword: str, max_comments: int) -> list[dict]:
        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select("div.card-wrap[action-type='feed_list_item']")
        parsed_posts = []

        for card in cards:
            mid = (card.get("mid") or "").strip()
            if not mid:
                continue

            author_node = card.select_one(".content .info .name")
            content_node = card.select_one("[node-type='feed_list_content_full']") or card.select_one(
                "[node-type='feed_list_content']"
            )
            from_node = card.select_one(".from a")
            repost_node = card.select_one("[action-type='feed_list_forward']")
            comment_node = card.select_one("[action-type='feed_list_comment']")
            like_node = card.select_one("[action-type='feed_list_like']")

            content = self._normalize_text(content_node.get_text(" ", strip=True) if content_node else "")
            if not content:
                continue

            parsed_posts.append(
                {
                    "id": mid,
                    "keyword": keyword,
                    "author": self._normalize_text(
                        author_node.get_text(" ", strip=True) if author_node else "未知用户"
                    ),
                    "content": content,
                    "created_at": self._parse_created_at(from_node.get_text(" ", strip=True) if from_node else ""),
                    "likes": self._extract_count(like_node.get_text(" ", strip=True) if like_node else "0"),
                    "reposts": self._extract_count(repost_node.get_text(" ", strip=True) if repost_node else "0"),
                    "comments_count": self._extract_count(
                        comment_node.get_text(" ", strip=True) if comment_node else "0"
                    ),
                    "comments": [],
                }
            )

        for post in parsed_posts:
            post["comments"] = post["comments"][:max_comments]
        return parsed_posts

    def _build_search_url(self, keyword: str, page: int) -> str:
        url = f"{self.SEARCH_URL}{quote(keyword)}"
        if page > 1:
            return f"{url}&page={page}"
        return url

    def _page_budget(self, settings: CrawlSettings, per_keyword_limit: int) -> int:
        target_pages = max(1, ceil(per_keyword_limit / self.PAGE_SIZE_ESTIMATE))
        return min(target_pages, self.SEARCH_MAX_PAGES)

    def _crawl_public_pages(self, keywords: list[str], settings: CrawlSettings) -> list[dict]:
        if not auth_cookie_configured():
            raise ManualAuthRequiredError(
                "远程抓取前需要先完成人工认证。请在平台中打开微博登录页，完成认证后保存 Cookie。"
            )

        session = build_session_with_saved_cookie()
        parsed_posts: list[dict] = []
        seen_ids: set[str] = set()
        reached_limit = False
        if settings.max_posts < 0:
            per_keyword_limit = max(1, self.SEARCH_MAX_PAGES * self.PAGE_SIZE_ESTIMATE)
        else:
            per_keyword_limit = max(1, ceil(settings.max_posts / max(len(keywords), 1)))

        for keyword in keywords:
            keyword_budget = self._page_budget(settings, per_keyword_limit)
            collected_for_keyword = 0

            for page in range(1, keyword_budget + 1):
                self._sleep_with_jitter(settings.sleep_min, settings.sleep_max)
                response = self._safe_get(
                    session,
                    self._build_search_url(keyword, page),
                    settings=settings,
                    purpose=f"搜索页 {page}",
                )

                if "Sina Visitor System" in response.text or "passport.weibo" in response.text:
                    raise ManualAuthRequiredError(
                        "当前 Cookie 未通过微博访客验证。请重新在浏览器完成认证，并在平台中更新 Cookie。"
                    )

                keyword_posts = self._parse_feed_cards(
                    response.text,
                    keyword=keyword,
                    max_comments=settings.max_comments,
                )
                if not keyword_posts and page == 1:
                    raise CrawlerBlockedError(
                        "微博公开搜索页已返回内容，但未解析出可用微博卡片。请先检查认证状态或更新解析规则。"
                    )
                if not keyword_posts:
                    break

                for post in keyword_posts:
                    if post["id"] in seen_ids:
                        continue
                    seen_ids.add(post["id"])
                    parsed_posts.append(post)
                    collected_for_keyword += 1
                    if settings.max_posts > -1 and len(parsed_posts) >= settings.max_posts:
                        reached_limit = True
                        break
                    if collected_for_keyword >= per_keyword_limit:
                        break

                if reached_limit:
                    break

                if collected_for_keyword >= per_keyword_limit:
                    break

            if reached_limit:
                break

        if not parsed_posts:
            raise CrawlerBlockedError("远程抓取未获得可用微博样本。")

        self._attach_comment_samples(session, parsed_posts, settings)

        return parsed_posts
