from __future__ import annotations

import requests
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from fastapi.testclient import TestClient

from backend.auth.session_store import clear_manual_cookie
from backend.analysis.pipeline import (
    build_sample_comments,
    extract_keywords,
    load_platform_report,
    normalize_posts,
    run_pipeline,
    sentiment_label,
    sentiment_score,
)
from backend.api.main import app
from backend.crawler.client import CrawlSettings, SafeWeiboCrawler


def build_mock_posts(keyword: str = "#沈月向王鹤棣道歉#") -> list[dict]:
    return [
        {
            "id": "p1",
            "keyword": keyword,
            "author": "作者A",
            "content": f"{keyword} 讨论升温，整体围观较多。",
            "created_at": "2026-05-26T10:00:00",
            "likes": 100,
            "reposts": 20,
            "comments_count": 30,
            "comments": [
                {"id": "p1-c1", "author": "用户1", "content": "评论1", "created_at": "2026-05-26T10:01:00"},
                {"id": "p1-c2", "author": "用户2", "content": "评论2", "created_at": "2026-05-26T10:02:00"},
            ],
        },
        {
            "id": "p2",
            "keyword": keyword,
            "author": "作者B",
            "content": f"{keyword} 相关内容继续发酵。",
            "created_at": "2026-05-26T11:00:00",
            "likes": 80,
            "reposts": 10,
            "comments_count": 18,
            "comments": [
                {"id": "p2-c1", "author": "用户3", "content": "评论3", "created_at": "2026-05-26T11:01:00"},
                {"id": "p2-c2", "author": "用户4", "content": "评论4", "created_at": "2026-05-26T11:02:00"},
            ],
        },
    ]


class PlatformPipelineTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with patch("backend.analysis.pipeline.SafeWeiboCrawler.crawl", return_value=build_mock_posts()):
            run_pipeline(
                profile_slug="weibo-opinion-default",
                profile_title="微博热点话题默认配置",
                description="默认分析配置。",
                keywords=["#沈月向王鹤棣道歉#"],
                source="remote",
                max_posts=8,
                max_comments=3,
            )

    @classmethod
    def tearDownClass(cls) -> None:
        clear_manual_cookie()

    def test_pipeline_generates_platform_report(self) -> None:
        report = load_platform_report()
        self.assertGreaterEqual(report["summary"]["post_count"], 2)
        self.assertGreaterEqual(report["summary"]["sample_comment_count"], 4)
        self.assertEqual(report["platform"]["storage_backend"], "mysql")
        self.assertNotIn("try_run", report["summary"])

    def test_platform_report_endpoint_returns_data(self) -> None:
        client = TestClient(app)
        response = client.get("/api/platform/report")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("platform", payload)
        self.assertIn("dashboard", payload)
        self.assertEqual(payload["platform"]["storage_backend"], "mysql")
        self.assertIn("insight_cards", payload["dashboard"])
        self.assertIn("comment_insights", payload["dashboard"])
        self.assertIn("engagement_breakdown", payload["dashboard"])
        self.assertIn("post_keyword_stats", payload["dashboard"])
        self.assertIn("author_distribution", payload["dashboard"])
        self.assertIn("sampled_comment_post_count", payload["summary"])

    def test_platform_report_can_be_loaded_by_run_id(self) -> None:
        report = load_platform_report()
        client = TestClient(app)
        response = client.get(f"/api/platform/report/{report['summary']['run_id']}")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["summary"]["run_id"], report["summary"]["run_id"])

    def test_platform_history_run_can_be_deleted(self) -> None:
        client = TestClient(app)
        with patch(
            "backend.analysis.pipeline.SafeWeiboCrawler.crawl",
            side_effect=[build_mock_posts("沈月"), build_mock_posts("王鹤棣")],
        ):
            first_run = client.post(
                "/api/platform/run",
                json={
                    "profile_slug": "delete-history-a",
                    "profile_title": "删除历史 A",
                    "description": "删除历史 A",
                    "keywords": ["沈月"],
                    "source": "remote",
                    "max_posts": 4,
                    "max_comments": 0,
                },
            )
            second_run = client.post(
                "/api/platform/run",
                json={
                    "profile_slug": "delete-history-b",
                    "profile_title": "删除历史 B",
                    "description": "删除历史 B",
                    "keywords": ["王鹤棣"],
                    "source": "remote",
                    "max_posts": 4,
                    "max_comments": 0,
                },
            )
        self.assertEqual(first_run.status_code, 200)
        self.assertEqual(second_run.status_code, 200)

        deleted_run_id = second_run.json()["summary"]["run_id"]
        response = client.delete(f"/api/platform/history/{deleted_run_id}")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["deleted_run_id"], deleted_run_id)
        self.assertTrue(all(item["id"] != deleted_run_id for item in payload["recent_runs"]))
        self.assertIsNotNone(payload["fallback_run_id"])

        latest_response = client.get("/api/platform/report")
        self.assertEqual(latest_response.status_code, 200)
        self.assertEqual(latest_response.json()["summary"]["run_id"], payload["fallback_run_id"])

    def test_platform_run_endpoint_runs_safe_mode(self) -> None:
        client = TestClient(app)
        with patch("backend.analysis.pipeline.SafeWeiboCrawler.crawl", return_value=build_mock_posts()):
            response = client.post(
                "/api/platform/run",
                json={
                    "profile_slug": "weibo-opinion-default",
                    "profile_title": "微博热点话题默认配置",
                    "description": "默认分析配置",
                    "keywords": ["#沈月向王鹤棣道歉#"],
                    "source": "remote",
                    "max_posts": 4,
                    "max_comments": 2,
                },
            )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertNotIn("try_run", payload["summary"])

    def test_pipeline_supports_zero_limit_and_date_filter(self) -> None:
        report = run_pipeline(
            profile_slug="filter-check",
            profile_title="过滤测试",
            description="过滤测试",
            keywords=["沈月"],
            source="remote",
            max_posts=0,
            max_comments=-1,
            date_start="2030-01-01",
            date_end="2030-01-31",
        )
        self.assertEqual(report["summary"]["post_count"], 0)
        self.assertEqual(report["summary"]["sample_comment_count"], 0)

    def test_auth_status_endpoint_returns_guide(self) -> None:
        client = TestClient(app)
        response = client.get("/api/platform/auth/status")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("guide", payload)
        self.assertIn("risk_plan", payload)

    def test_remote_run_requires_manual_auth_when_cookie_missing(self) -> None:
        client = TestClient(app)
        client.delete("/api/platform/auth/session")
        response = client.post(
            "/api/platform/run",
            json={
                "profile_title": "远程抓取测试",
                "description": "测试人工认证门槛",
                "keywords": ["沈月"],
                "source": "remote",
                "max_posts": 2,
                "max_comments": 1,
            },
        )
        self.assertEqual(response.status_code, 409)
        payload = response.json()
        self.assertEqual(payload["detail"]["code"], "MANUAL_AUTH_REQUIRED")

    @patch("backend.api.main.verify_manual_cookie")
    def test_save_auth_session_endpoint_can_return_verified_status(self, verify_mock) -> None:
        verify_mock.return_value = {
            "configured": True,
            "verified": True,
            "last_saved_at": "2026-05-24T00:00:00",
            "last_verified_at": "2026-05-24T00:00:01",
            "message": "人工认证 Cookie 校验通过，可以尝试 remote 抓取。",
            "login_url": "https://weibo.com/login.php",
            "visitor_url": "https://s.weibo.com/top/summary",
            "search_url_template": "https://s.weibo.com/weibo?q={keyword}",
            "guide": ["step1"],
            "risk_plan": ["plan1"],
        }
        client = TestClient(app)
        response = client.post(
            "/api/platform/auth/session",
            json={"cookie_string": "SUB=mock_cookie; SUBP=mock_subp;"},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["configured"])
        self.assertTrue(payload["verified"])

    def test_remote_card_parser_extracts_basic_post_fields(self) -> None:
        html = """
        <div class="card-wrap" action-type="feed_list_item" mid="5302214231065781">
          <div class="card">
            <div class="card-feed">
              <div class="content">
                <div class="info">
                  <a class="name" nick-name="测试用户">测试用户</a>
                </div>
                <div class="from"><a>05月24日 21:37</a></div>
                <p class="txt" node-type="feed_list_content">测试微博正文</p>
              </div>
            </div>
            <div class="card-act">
              <ul>
                <li><a action-type="feed_list_forward"> 12</a></li>
                <li><a action-type="feed_list_comment"> 119</a></li>
                <li><a action-type="feed_list_like"><span class="woo-like-count">3826</span></a></li>
              </ul>
            </div>
          </div>
        </div>
        """
        posts = SafeWeiboCrawler()._parse_feed_cards(html, keyword="沈月", max_comments=0)
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["id"], "5302214231065781")
        self.assertEqual(posts[0]["author"], "测试用户")
        self.assertEqual(posts[0]["content"], "测试微博正文")
        self.assertEqual(posts[0]["reposts"], 12)
        self.assertEqual(posts[0]["comments_count"], 119)
        self.assertEqual(posts[0]["likes"], 3826)

    def test_page_budget_scales_for_larger_requested_samples(self) -> None:
        crawler = SafeWeiboCrawler()
        settings = CrawlSettings(source="remote", max_posts=150, max_comments=0)
        budget = crawler._page_budget(settings, per_keyword_limit=150)
        self.assertGreaterEqual(budget, 15)
        self.assertLessEqual(budget, crawler.SEARCH_MAX_PAGES)

    def test_comment_payload_parser_extracts_basic_fields(self) -> None:
        payload = {
            "ok": 1,
            "data": {
                "data": [
                    {
                        "id": "c001",
                        "text": "测试<b>评论</b>",
                        "created_at": "Sun May 25 11:20:00 +0800 2026",
                        "user": {"screen_name": "评论用户"},
                    }
                ]
            },
        }
        comments = SafeWeiboCrawler()._parse_comment_payload(payload)
        self.assertEqual(len(comments), 1)
        self.assertEqual(comments[0]["id"], "c001")
        self.assertEqual(comments[0]["author"], "评论用户")
        self.assertEqual(comments[0]["content"], "测试 评论")
        self.assertTrue(comments[0]["created_at"].startswith("2026-05-25"))

    @patch("backend.crawler.client.sleep", return_value=None)
    def test_safe_get_retries_on_retryable_status(self, _sleep_mock) -> None:
        crawler = SafeWeiboCrawler()
        first_response = Mock(status_code=503)
        first_response.raise_for_status.side_effect = requests.HTTPError(response=first_response)
        second_response = Mock(status_code=200)
        second_response.raise_for_status.return_value = None
        session = Mock()
        session.get.side_effect = [first_response, second_response]
        settings = CrawlSettings(source="remote", max_posts=1, max_comments=0, sleep_min=0, sleep_max=0)

        response = crawler._safe_get(
            session,
            "https://example.com",
            settings=settings,
            purpose="测试请求",
        )

        self.assertIs(response, second_response)
        self.assertEqual(session.get.call_count, 2)

    def test_comment_limit_means_per_post_limit(self) -> None:
        crawler = SafeWeiboCrawler()
        crawler._fetch_hot_comments = Mock(
            side_effect=[
                [
                    {"id": "c1", "author": "u1", "content": "a", "created_at": "2026-05-26T00:00:00"},
                    {"id": "c2", "author": "u2", "content": "b", "created_at": "2026-05-26T00:00:01"},
                    {"id": "c3", "author": "u3", "content": "c", "created_at": "2026-05-26T00:00:02"},
                ],
                [
                    {"id": "c4", "author": "u4", "content": "d", "created_at": "2026-05-26T00:00:03"},
                    {"id": "c5", "author": "u5", "content": "e", "created_at": "2026-05-26T00:00:04"},
                    {"id": "c6", "author": "u6", "content": "f", "created_at": "2026-05-26T00:00:05"},
                ],
            ]
        )
        posts = [
            {"id": "p1", "comments": []},
            {"id": "p2", "comments": []},
        ]
        settings = CrawlSettings(source="remote", max_posts=2, max_comments=2, sleep_min=0, sleep_max=0)

        result = crawler._attach_comment_samples(session=Mock(), posts=posts, settings=settings)

        self.assertEqual(len(result[0]["comments"]), 2)
        self.assertEqual(len(result[1]["comments"]), 2)

    def test_extract_keywords_can_separate_post_and_comment_clouds(self) -> None:
        posts = [
            {
                "content": "海报 剧情 角色",
                "comments": [
                    {"content": "路人 观望"},
                    {"content": "观望 支持"},
                ],
            }
        ]

        post_only = extract_keywords(posts, limit=12, include_comments=False)
        combined = extract_keywords(posts, limit=12, include_comments=True)

        self.assertTrue(any(item["word"] == "海报" for item in post_only))
        self.assertFalse(any(item["word"] == "观望" for item in post_only))
        self.assertTrue(any(item["word"] == "观望" for item in combined))

    @patch("backend.analysis.pipeline.SnowNLP")
    def test_sentiment_score_prefers_snownlp_when_available(self, snownlp_mock) -> None:
        snownlp_mock.return_value.sentiments = 0.88

        score = sentiment_score("这条文本用于测试 SnowNLP 情绪得分。")

        self.assertGreater(score, 0.7)
        self.assertEqual(sentiment_label(score), "positive")

    @patch("backend.analysis.pipeline.SnowNLP", None)
    def test_sentiment_score_falls_back_to_rule_based_method(self) -> None:
        self.assertEqual(sentiment_label(sentiment_score("这段内容好看又舒服")), "positive")
        self.assertEqual(sentiment_label(sentiment_score("这段内容有点尴尬而且无聊")), "negative")

    @patch("backend.analysis.pipeline.SnowNLP")
    def test_normalize_posts_updates_post_and_comment_sentiment_labels(self, snownlp_mock) -> None:
        comment_model = Mock()
        comment_model.sentiments = 0.18
        post_model = Mock()
        post_model.sentiments = 0.81
        snownlp_mock.side_effect = [comment_model, post_model]

        normalized = normalize_posts(
            [
                {
                    "id": "p1",
                    "keyword": "测试",
                    "author": "作者A",
                    "content": "帖子正文",
                    "created_at": "2026-05-26T10:00:00",
                    "likes": 12,
                    "reposts": 3,
                    "comments_count": 4,
                    "comments": [
                        {
                            "id": "c1",
                            "author": "评论用户",
                            "content": "评论文本",
                            "created_at": "2026-05-26T10:00:01",
                        }
                    ],
                }
            ],
            max_comments=2,
        )

        self.assertEqual(normalized[0]["comments"][0]["sentiment_label"], "negative")
        self.assertEqual(normalized[0]["sentiment_label"], "positive")

    def test_comment_sampling_covers_all_fetched_posts_within_safe_budget(self) -> None:
        crawler = SafeWeiboCrawler()
        crawler._fetch_hot_comments = Mock(
            return_value=[
                {"id": "c1", "author": "u1", "content": "a", "created_at": "2026-05-26T00:00:00"},
                {"id": "c2", "author": "u2", "content": "b", "created_at": "2026-05-26T00:00:01"},
            ]
        )
        posts = [
            {"id": f"p{i}", "comments": [], "comments_count": 100 - i}
            for i in range(40)
        ]
        settings = CrawlSettings(source="remote", max_posts=40, max_comments=2, sleep_min=0, sleep_max=0)

        result = crawler._attach_comment_samples(session=Mock(), posts=posts, settings=settings)

        self.assertEqual(crawler._fetch_hot_comments.call_count, 40)
        self.assertTrue(all(len(post["comments"]) == 2 for post in result))

    def test_sample_comments_rotate_across_runs_and_posts(self) -> None:
        posts = [
            {
                "id": "p1",
                "keyword": "k",
                "author": "a",
                "content": "x",
                "created_at": "2026-05-26T10:00:00",
                "likes": 10,
                "reposts": 5,
                "public_comment_count": 30,
                "engagement": 45,
                "sentiment_label": "neutral",
                "comments": [
                    {
                        "id": "p1-c1",
                        "post_id": "p1",
                        "author": "u1",
                        "content": "c1",
                        "created_at": "2026-05-26T10:00:01",
                        "sentiment_label": "neutral",
                    },
                    {
                        "id": "p1-c2",
                        "post_id": "p1",
                        "author": "u2",
                        "content": "c2",
                        "created_at": "2026-05-26T10:00:02",
                        "sentiment_label": "neutral",
                    },
                    {
                        "id": "p1-c3",
                        "post_id": "p1",
                        "author": "u3",
                        "content": "c3",
                        "created_at": "2026-05-26T10:00:03",
                        "sentiment_label": "neutral",
                    },
                ],
            },
            {
                "id": "p2",
                "keyword": "k",
                "author": "b",
                "content": "y",
                "created_at": "2026-05-26T11:00:00",
                "likes": 9,
                "reposts": 4,
                "public_comment_count": 20,
                "engagement": 33,
                "sentiment_label": "neutral",
                "comments": [
                    {
                        "id": "p2-c1",
                        "post_id": "p2",
                        "author": "u4",
                        "content": "c4",
                        "created_at": "2026-05-26T11:00:01",
                        "sentiment_label": "neutral",
                    },
                    {
                        "id": "p2-c2",
                        "post_id": "p2",
                        "author": "u5",
                        "content": "c5",
                        "created_at": "2026-05-26T11:00:02",
                        "sentiment_label": "neutral",
                    },
                    {
                        "id": "p2-c3",
                        "post_id": "p2",
                        "author": "u6",
                        "content": "c6",
                        "created_at": "2026-05-26T11:00:03",
                        "sentiment_label": "neutral",
                    },
                ],
            },
            {
                "id": "p3",
                "keyword": "k",
                "author": "c",
                "content": "z",
                "created_at": "2026-05-26T12:00:00",
                "likes": 8,
                "reposts": 3,
                "public_comment_count": 10,
                "engagement": 21,
                "sentiment_label": "neutral",
                "comments": [
                    {
                        "id": "p3-c1",
                        "post_id": "p3",
                        "author": "u7",
                        "content": "c7",
                        "created_at": "2026-05-26T12:00:01",
                        "sentiment_label": "neutral",
                    },
                    {
                        "id": "p3-c2",
                        "post_id": "p3",
                        "author": "u8",
                        "content": "c8",
                        "created_at": "2026-05-26T12:00:02",
                        "sentiment_label": "neutral",
                    },
                    {
                        "id": "p3-c3",
                        "post_id": "p3",
                        "author": "u9",
                        "content": "c9",
                        "created_at": "2026-05-26T12:00:03",
                        "sentiment_label": "neutral",
                    },
                ],
            },
        ]

        run_a = build_sample_comments(posts, sample_seed="run-a", limit=6)
        run_b = build_sample_comments(posts, sample_seed="run-b", limit=6)

        self.assertEqual(len({item["post_id"] for item in run_a[:3]}), 3)
        self.assertNotEqual([item["id"] for item in run_a], [item["id"] for item in run_b])


if __name__ == "__main__":
    unittest.main()
