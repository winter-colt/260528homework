from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import jieba
try:
    from snownlp import SnowNLP
except ImportError:
    SnowNLP = None

from backend.config import (
    DEFAULT_KEYWORDS,
    DEFAULT_PROFILE,
    DEFAULT_SLEEP_MAX,
    DEFAULT_SLEEP_MIN,
    DEFAULT_SOURCE,
    LATEST_REPORT_PATH,
    PLATFORM_NAME,
    PLATFORM_PAGES,
    PLATFORM_TAGLINE,
    PLATFORM_VERSION,
    PROCESSED_DIR,
    RAW_DIR,
    REPORTS_DIR,
    default_profile_payload,
    ensure_data_dirs,
)
from backend.crawler.client import CrawlSettings, SafeWeiboCrawler
from backend.storage.database import database_backend_name, database_location_label
from backend.storage.repositories import (
    delete_analysis_run,
    get_run_report_path,
    list_recent_runs,
    save_analysis_run,
)

STOPWORDS = {
    "一个",
    "一些",
    "这个",
    "那个",
    "真的",
    "还是",
    "就是",
    "已经",
    "觉得",
    "大家",
    "这次",
    "相关",
    "网友",
    "讨论",
    "热搜",
    "评论",
    "话题",
    "表示",
    "感觉",
}
FULL_CLOUD_KEYWORD_LIMIT = 36
POST_CLOUD_KEYWORD_LIMIT = 24
COMMENT_CLOUD_KEYWORD_LIMIT = 24
CURRENT_SENTIMENT_METHOD = "snownlp_primary_rule_fallback_v1"
SENTIMENT_POSITIVE_THRESHOLD = 0.2
SENTIMENT_NEGATIVE_THRESHOLD = -0.2
AUTHOR_DISTRIBUTION_BUCKETS = (
    ("1次", lambda count: count == 1),
    ("2次", lambda count: count == 2),
    ("3–5次", lambda count: 3 <= count <= 5),
    ("6–10次", lambda count: 6 <= count <= 10),
    (">10次", lambda count: count > 10),
)
POSITIVE_WORDS = {
    "好",
    "好笑",
    "好看",
    "惊喜",
    "稳定",
    "喜欢",
    "不错",
    "真诚",
    "自然",
    "舒服",
    "圈粉",
    "感染力",
    "期待",
}
NEGATIVE_WORDS = {
    "一般",
    "尴尬",
    "失望",
    "生硬",
    "争议",
    "疲惫",
    "普通",
    "刷屏",
    "下降",
    "宣传感",
    "有点",
    "无聊",
}

def _write_json(path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sentiment_engine_name() -> str:
    return "snownlp" if SnowNLP is not None else "rule-based"


def _clean_sentiment_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _rule_based_sentiment_score(text: str) -> float:
    positive = sum(text.count(word) for word in POSITIVE_WORDS)
    negative = sum(text.count(word) for word in NEGATIVE_WORDS)
    total = positive + negative
    if total == 0:
        return 0.0
    return round((positive - negative) / total, 4)


def _snownlp_sentiment_score(text: str) -> float:
    polarity = float(SnowNLP(text).sentiments)
    normalized = (polarity - 0.5) * 2
    return round(max(-1.0, min(1.0, normalized)), 4)


def sentiment_score(text: str) -> float:
    normalized_text = _clean_sentiment_text(text)
    if not normalized_text:
        return 0.0
    if SnowNLP is not None:
        return _snownlp_sentiment_score(normalized_text)
    return _rule_based_sentiment_score(normalized_text)


def sentiment_label(score: float) -> str:
    if score >= SENTIMENT_POSITIVE_THRESHOLD:
        return "positive"
    if score <= SENTIMENT_NEGATIVE_THRESHOLD:
        return "negative"
    return "neutral"


def annotate_sentiment_labels(posts: list[dict]) -> list[dict]:
    annotated_posts = []
    for post in posts:
        annotated_comments = []
        for comment in post.get("comments", []):
            comment_content = (comment.get("content") or "").strip()
            annotated_comments.append(
                {
                    **comment,
                    "content": comment_content,
                    "sentiment_label": sentiment_label(sentiment_score(comment_content)),
                }
            )

        post_content = (post.get("content") or "").strip()
        combined_text = " ".join(
            item for item in [post_content, *[comment["content"] for comment in annotated_comments]] if item
        )
        annotated_posts.append(
            {
                **post,
                "content": post_content,
                "sentiment_label": sentiment_label(sentiment_score(combined_text)),
                "comments": annotated_comments,
            }
        )
    return annotated_posts


def _normalize_limit(value: int, size: int) -> int:
    if value < 0:
        return size
    return max(0, value)


def _filter_posts_by_date_range(
    posts: list[dict],
    date_start: str | None = None,
    date_end: str | None = None,
) -> list[dict]:
    if not date_start and not date_end:
        return posts

    start_date = datetime.strptime(date_start, "%Y-%m-%d").date() if date_start else None
    end_date = datetime.strptime(date_end, "%Y-%m-%d").date() if date_end else None

    filtered_posts = []
    for post in posts:
        post_date = datetime.fromisoformat(post["created_at"]).date()
        if start_date and post_date < start_date:
            continue
        if end_date and post_date > end_date:
            continue
        filtered_posts.append(post)
    return filtered_posts


def normalize_posts(raw_posts: list[dict], max_comments: int) -> list[dict]:
    normalized = []
    comment_limit = _normalize_limit(max_comments, 10**6)
    for post in raw_posts:
        trimmed_comments = []
        comments = post.get("comments", [])
        selected_comments = comments[:comment_limit] if comment_limit < len(comments) else comments
        for comment in selected_comments:
            trimmed_comments.append(
                {
                    "id": comment["id"],
                    "post_id": post["id"],
                    "author": comment["author"],
                    "content": comment["content"].strip(),
                    "created_at": comment["created_at"],
                }
            )

        normalized.append(
            {
                "id": post["id"],
                "keyword": post["keyword"],
                "author": post["author"],
                "content": post["content"].strip(),
                "created_at": post["created_at"],
                "likes": int(post["likes"]),
                "reposts": int(post["reposts"]),
                "public_comment_count": int(post["comments_count"]),
                "sample_comment_count": len(trimmed_comments),
                "engagement": int(post["likes"]) + int(post["reposts"]) + int(post["comments_count"]),
                "comments": trimmed_comments,
            }
        )
    return annotate_sentiment_labels(normalized)


def build_keyword_boost_terms(keywords: list[str]) -> list[str]:
    terms: set[str] = set()
    for keyword in keywords:
        if not keyword:
            continue
        normalized = keyword.strip()
        if normalized:
            terms.add(normalized)

        cleaned = re.sub(r"[#\s]+", "", normalized)
        if cleaned and cleaned != normalized:
            terms.add(cleaned)

        for run in re.findall(r"[\u4e00-\u9fff]{2,}", normalized):
            terms.add(run)
            max_len = min(4, len(run))
            for size in range(2, max_len + 1):
                for start in range(0, len(run) - size + 1):
                    terms.add(run[start : start + size])

    return [term for term in terms if len(term) >= 2]


def _build_tokenizer(extra_terms: list[str] | None = None) -> jieba.Tokenizer:
    tokenizer = jieba.Tokenizer()
    for term in extra_terms or []:
        tokenizer.add_word(term, freq=2000000)
    return tokenizer


def extract_keywords_from_texts(
    texts: list[str],
    limit: int = 12,
    boost_terms: list[str] | None = None,
) -> list[dict]:
    counter: Counter[str] = Counter()
    if not texts:
        return []

    tokenizer = _build_tokenizer(boost_terms)
    for token in tokenizer.cut(" ".join(texts)):
        word = re.sub(r"\s+", "", token).strip("，。、“”‘’【】（）()[]{}《》:：;；,.!?！？·-_")
        if len(word) <= 1 or word in STOPWORDS:
            continue
        counter[word] += 1

    return [{"word": word, "count": count} for word, count in counter.most_common(limit)]


def extract_keywords(
    posts: list[dict],
    limit: int = 12,
    boost_terms: list[str] | None = None,
    include_comments: bool = True,
) -> list[dict]:
    texts: list[str] = []
    for post in posts:
        texts.append(post["content"])
        if include_comments:
            texts.extend(comment["content"] for comment in post["comments"])
    return extract_keywords_from_texts(texts, limit=limit, boost_terms=boost_terms)


def build_trends(posts: list[dict]) -> list[dict]:
    buckets: dict[str, dict[str, float]] = defaultdict(
        lambda: {"posts": 0, "engagement": 0, "sentiment_total": 0}
    )
    for post in posts:
        day = post["created_at"][:10]
        score = sentiment_score(post["content"])
        buckets[day]["posts"] += 1
        buckets[day]["engagement"] += post["engagement"]
        buckets[day]["sentiment_total"] += score

    trends = []
    for day in sorted(buckets):
        posts_count = buckets[day]["posts"]
        trends.append(
            {
                "date": day,
                "posts": int(posts_count),
                "engagement": int(buckets[day]["engagement"]),
                "avg_sentiment_score": round(buckets[day]["sentiment_total"] / posts_count, 2),
            }
        )
    return trends


def build_sentiment_breakdown_from_labels(labels: list[str]) -> list[dict]:
    counter = Counter(labels)
    ordered_labels = ("positive", "neutral", "negative")
    total = sum(counter.values()) or 1
    return [
        {
            "label": label,
            "count": counter.get(label, 0),
            "share": round(counter.get(label, 0) / total, 4),
        }
        for label in ordered_labels
    ]


def build_sentiment_breakdown(posts: list[dict]) -> list[dict]:
    labels = [post["sentiment_label"] for post in posts]
    for post in posts:
        labels.extend(comment["sentiment_label"] for comment in post["comments"])
    return build_sentiment_breakdown_from_labels(labels)


def build_author_distribution(posts: list[dict]) -> dict:
    author_counts = Counter(
        (post.get("author") or "").strip() or "未知作者"
        for post in posts
    )
    buckets = []
    for label, matcher in AUTHOR_DISTRIBUTION_BUCKETS:
        buckets.append(
            {
                "label": label,
                "author_count": sum(1 for count in author_counts.values() if matcher(count)),
            }
        )

    return {
        "total_authors": len(author_counts),
        "max_posts_per_author": max(author_counts.values(), default=0),
        "buckets": buckets,
    }


def build_comment_insights(
    posts: list[dict],
    boost_terms: list[str] | None = None,
    keyword_limit: int = COMMENT_CLOUD_KEYWORD_LIMIT,
) -> dict:
    comments = [comment for post in posts for comment in post["comments"]]
    if not comments:
        return {
            "total": 0,
            "sentiment_breakdown": build_sentiment_breakdown_from_labels([]),
            "keyword_stats": [],
        }

    labels = [comment["sentiment_label"] for comment in comments]
    keyword_stats = extract_keywords_from_texts(
        [comment["content"] for comment in comments],
        limit=keyword_limit,
        boost_terms=boost_terms,
    )
    return {
        "total": len(comments),
        "sentiment_breakdown": build_sentiment_breakdown_from_labels(labels),
        "keyword_stats": keyword_stats,
    }


def build_summary(posts: list[dict], keywords: list[str], source: str) -> dict:
    created_at_values = sorted(post["created_at"] for post in posts)
    comment_count = sum(post["sample_comment_count"] for post in posts)
    sampled_comment_posts = sum(1 for post in posts if post["sample_comment_count"] > 0)
    total_engagement = sum(post["engagement"] for post in posts)
    return {
        "keywords": keywords,
        "post_count": len(posts),
        "sample_comment_count": comment_count,
        "sampled_comment_post_count": sampled_comment_posts,
        "source_mode": source,
        "total_engagement": total_engagement,
        "avg_engagement": round(total_engagement / len(posts)) if posts else 0,
        "database_backend": database_backend_name(),
        "database_location": database_location_label(),
        "date_range": {
            "start": created_at_values[0][:10] if created_at_values else "",
            "end": created_at_values[-1][:10] if created_at_values else "",
        },
    }


def build_highlights(posts: list[dict], trends: list[dict], keyword_stats: list[dict]) -> list[str]:
    if not posts:
        return []

    hottest_post = max(posts, key=lambda item: item["engagement"])
    strongest_day = max(trends, key=lambda item: item["engagement"])
    top_keyword = keyword_stats[0]["word"] if keyword_stats else "暂无"
    return [
        f"最高互动内容来自“{hottest_post['keyword']}”主题，作者 {hottest_post['author']}，总互动量 {hottest_post['engagement']}。",
        f"热度最高日期为 {strongest_day['date']}，当日累计互动量 {strongest_day['engagement']}。",
        f"高频讨论词以“{top_keyword}”为代表，说明讨论更聚焦内容表现和状态评价。",
    ]


def build_topic_breakdown(posts: list[dict]) -> list[dict]:
    grouped: dict[str, dict[str, float]] = defaultdict(
        lambda: {"posts": 0, "sample_comments": 0, "engagement": 0, "sentiment_score": 0}
    )
    for post in posts:
        score = sentiment_score(post["content"])
        grouped[post["keyword"]]["posts"] += 1
        grouped[post["keyword"]]["sample_comments"] += post["sample_comment_count"]
        grouped[post["keyword"]]["engagement"] += post["engagement"]
        grouped[post["keyword"]]["sentiment_score"] += score

    breakdown = []
    for keyword in sorted(grouped):
        post_count = grouped[keyword]["posts"]
        breakdown.append(
            {
                "keyword": keyword,
                "posts": int(post_count),
                "sample_comments": int(grouped[keyword]["sample_comments"]),
                "engagement": int(grouped[keyword]["engagement"]),
                "avg_sentiment_score": round(grouped[keyword]["sentiment_score"] / post_count, 2),
            }
        )
    return breakdown


def build_engagement_breakdown(posts: list[dict]) -> dict:
    likes_total = sum(post["likes"] for post in posts)
    repost_total = sum(post["reposts"] for post in posts)
    comment_total = sum(post["public_comment_count"] for post in posts)
    total = likes_total + repost_total + comment_total
    denom = total or 1
    return {
        "likes": int(likes_total),
        "reposts": int(repost_total),
        "comments": int(comment_total),
        "total": int(total),
        "like_share": round(likes_total / denom, 4),
        "repost_share": round(repost_total / denom, 4),
        "comment_share": round(comment_total / denom, 4),
    }


def build_insight_cards(
    posts: list[dict],
    sentiment_breakdown: list[dict],
    keyword_stats: list[dict],
) -> list[dict]:
    if not posts:
        return []

    total_engagement = sum(post["engagement"] for post in posts)
    avg_engagement = round(total_engagement / len(posts))
    dominant_sentiment = max(sentiment_breakdown, key=lambda item: item["count"])
    dominant_mapping = {
        "positive": ("支持声量偏多", "positive"),
        "neutral": ("围观讨论为主", "neutral"),
        "negative": ("质疑表达偏多", "warning"),
    }
    dominant_value, dominant_tone = dominant_mapping.get(
        dominant_sentiment["label"],
        ("情绪分布待观察", "neutral"),
    )
    negative_share = next(
        (item["share"] for item in sentiment_breakdown if item["label"] == "negative"),
        0,
    )
    repost_total = sum(post["reposts"] for post in posts)
    focus_word = keyword_stats[0]["word"] if keyword_stats else "暂无"

    if total_engagement >= 12000 or len(posts) >= 18:
        heat_value = "高热度"
    elif total_engagement >= 5000 or len(posts) >= 10:
        heat_value = "中高热度"
    else:
        heat_value = "持续讨论"

    if repost_total >= total_engagement * 0.2:
        spread_value = "持续扩散"
        spread_detail = f"转发信号 {repost_total}，说明讨论正在向更广人群扩散。"
    elif repost_total >= total_engagement * 0.1:
        spread_value = "局部扩散"
        spread_detail = f"转发信号 {repost_total}，扩散主要集中在事件相关关注人群。"
    else:
        spread_value = "原地围观"
        spread_detail = f"转发信号 {repost_total}，当前更偏评论围观而非大规模扩散。"

    if negative_share >= 0.35:
        risk_value = "争议升温"
        risk_detail = "负向表达占比偏高，后续若有新节点容易继续发酵。"
        risk_tone = "warning"
    elif negative_share >= 0.2:
        risk_value = "存在分歧"
        risk_detail = "讨论中已有明显质疑声，建议继续观察后续回应和二次传播。"
        risk_tone = "accent"
    else:
        risk_value = "整体可控"
        risk_detail = "当前负向表达占比不高，更多仍是围观和信息转述。"
        risk_tone = "positive"

    return [
        {
            "title": "热度状态",
            "value": heat_value,
            "detail": f"共纳入 {len(posts)} 条帖子，平均互动量 {avg_engagement}。",
            "tone": "accent",
        },
        {
            "title": "舆论风向",
            "value": dominant_value,
            "detail": f"{dominant_sentiment['count']} 条表达集中在当前主导情绪。",
            "tone": dominant_tone,
        },
        {
            "title": "扩散程度",
            "value": spread_value,
            "detail": spread_detail,
            "tone": "neutral",
        },
        {
            "title": "风险判断",
            "value": risk_value,
            "detail": f"{risk_detail} 当前高频焦点词为“{focus_word}”。",
            "tone": risk_tone,
        },
    ]


def build_user_takeaways(
    posts: list[dict],
    sentiment_breakdown: list[dict],
    topic_breakdown: list[dict],
    keyword_stats: list[dict],
) -> list[dict]:
    if not posts:
        return []

    hottest_post = max(posts, key=lambda item: item["engagement"])
    hottest_topic = max(topic_breakdown, key=lambda item: item["engagement"]) if topic_breakdown else None
    dominant_sentiment = max(sentiment_breakdown, key=lambda item: item["count"])
    dominant_text = {
        "positive": "支持和认可的声音更多",
        "neutral": "围观、转述和吃瓜讨论更多",
        "negative": "质疑和负向表达更明显",
    }.get(dominant_sentiment["label"], "情绪仍需继续观察")
    top_keyword = keyword_stats[0]["word"] if keyword_stats else "暂无"
    return [
        {
            "title": "大家最在意什么",
            "detail": (
                f"目前最能带动讨论的是“{hottest_post['keyword']}”相关内容，"
                f"高频词集中在“{top_keyword}”，说明讨论焦点已经比较集中。"
            ),
        },
        {
            "title": "整体态度如何",
            "detail": f"从当前样本看，{dominant_text}，暂时还没有出现单边压倒性的结论。",
        },
        {
            "title": "是否还要继续关注",
            "detail": (
                f"当前最强讨论点来自作者 {hottest_post['author']} 的高互动内容。"
                f"{'建议继续观察后续回应。' if hottest_topic and hottest_topic['avg_sentiment_score'] < 0 else '当前更适合持续跟踪热度变化。'}"
            ),
        },
    ]


def _stable_rotation(seed: str, value: str, size: int) -> int:
    if size <= 0:
        return 0
    digest = hashlib.sha256(f"{seed}:{value}".encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % size


def build_sample_comments(posts: list[dict], sample_seed: str, limit: int = 8) -> list[dict]:
    if limit <= 0:
        return []

    posts_with_comments = [post for post in posts if post["comments"]]
    if not posts_with_comments:
        return []

    ordered_posts = sorted(
        posts_with_comments,
        key=lambda item: (item["engagement"], item["public_comment_count"], item["created_at"], item["id"]),
        reverse=True,
    )
    post_rotation = _stable_rotation(sample_seed, "posts", len(ordered_posts))
    rotated_posts = ordered_posts[post_rotation:] + ordered_posts[:post_rotation]

    comment_queues: list[list[dict]] = []
    for post in rotated_posts:
        ordered_comments = sorted(
            post["comments"],
            key=lambda item: (item["created_at"], item["id"]),
            reverse=True,
        )
        comment_rotation = _stable_rotation(sample_seed, post["id"], len(ordered_comments))
        rotated_comments = ordered_comments[comment_rotation:] + ordered_comments[:comment_rotation]
        comment_queues.append(
            [
                {
                    "id": comment["id"],
                    "post_id": comment["post_id"],
                    "author": comment["author"],
                    "content": comment["content"],
                    "created_at": comment["created_at"],
                    "sentiment_label": comment["sentiment_label"],
                }
                for comment in rotated_comments
            ]
        )

    sample_comments: list[dict] = []
    while len(sample_comments) < limit:
        progressed = False
        for queue in comment_queues:
            if not queue:
                continue
            sample_comments.append(queue.pop(0))
            progressed = True
            if len(sample_comments) >= limit:
                break
        if not progressed:
            break
    return sample_comments


def build_dashboard(posts: list[dict], keywords: list[str], sample_seed: str) -> dict:
    trends = build_trends(posts)
    sentiment_breakdown = build_sentiment_breakdown(posts)
    boost_terms = build_keyword_boost_terms(keywords)
    keyword_stats = extract_keywords(
        posts,
        limit=FULL_CLOUD_KEYWORD_LIMIT,
        boost_terms=boost_terms,
        include_comments=True,
    )
    post_keyword_stats = extract_keywords(
        posts,
        limit=POST_CLOUD_KEYWORD_LIMIT,
        boost_terms=boost_terms,
        include_comments=False,
    )
    topic_breakdown = build_topic_breakdown(posts)
    author_distribution = build_author_distribution(posts)
    comment_insights = build_comment_insights(
        posts,
        boost_terms=boost_terms,
        keyword_limit=COMMENT_CLOUD_KEYWORD_LIMIT,
    )
    engagement_breakdown = build_engagement_breakdown(posts)
    top_posts = sorted(posts, key=lambda item: item["engagement"], reverse=True)[:5]
    sample_comments = build_sample_comments(posts, sample_seed=sample_seed, limit=8)

    return {
        "trends": trends,
        "sentiment_breakdown": sentiment_breakdown,
        "keyword_stats": keyword_stats,
        "post_keyword_stats": post_keyword_stats,
        "author_distribution": author_distribution,
        "topic_breakdown": topic_breakdown,
        "comment_insights": comment_insights,
        "engagement_breakdown": engagement_breakdown,
        "top_posts": [
            {
                "id": item["id"],
                "keyword": item["keyword"],
                "author": item["author"],
                "content": item["content"],
                "created_at": item["created_at"],
                "likes": item["likes"],
                "reposts": item["reposts"],
                "public_comment_count": item["public_comment_count"],
                "engagement": item["engagement"],
                "sentiment_label": item["sentiment_label"],
            }
            for item in top_posts
        ],
        "sample_comments": sample_comments,
        "insight_cards": build_insight_cards(posts, sentiment_breakdown, keyword_stats),
        "user_takeaways": build_user_takeaways(posts, sentiment_breakdown, topic_breakdown, keyword_stats),
        "highlights": build_highlights(posts, trends, keyword_stats),
    }


def build_artifact_paths(run_id: str) -> dict:
    return {
        "raw_posts_path": str(RAW_DIR / f"{run_id}_posts.json"),
        "processed_posts_path": str(PROCESSED_DIR / f"{run_id}_processed_posts.json"),
        "report_path": str(REPORTS_DIR / f"{run_id}_platform_report.json"),
        "latest_report_path": str(LATEST_REPORT_PATH),
    }


def build_run_id(profile_slug: str) -> str:
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    return f"{profile_slug}-{timestamp}-{uuid4().hex[:6]}"


def build_platform_report(
    profile: dict,
    summary: dict,
    dashboard: dict,
    artifacts: dict,
    recent_runs: list[dict],
    request_options: dict,
) -> dict:
    search_page_limit = SafeWeiboCrawler.SEARCH_MAX_PAGES
    requested_post_limit = request_options["max_posts"]
    if requested_post_limit < 0:
        post_limit_note = "不限"
    else:
        post_limit_note = str(requested_post_limit)

    requested_comment_limit = request_options["max_comments"]
    if requested_comment_limit == 0:
        comment_limit_note = "本次未开启评论采样。"
    else:
        per_post_comment_limit = (
            SafeWeiboCrawler.COMMENT_SAMPLE_SIZE
            if requested_comment_limit < 0
            else min(requested_comment_limit, SafeWeiboCrawler.COMMENT_SAMPLE_SIZE)
        )
        comment_limit_note = (
            f"评论采样已覆盖 {summary['sampled_comment_post_count']} 条帖子，每条最多 {per_post_comment_limit} 条；"
            f"本次实际采到 {summary['sample_comment_count']} 条评论。"
        )

    if requested_post_limit < 0:
        post_limit_warning = (
            "本次帖子数量为不限，但当前安全抓取策略 "
            f"最多扫描 {search_page_limit} 页搜索结果，因此最终获得 {summary['post_count']} 条帖子样本。"
        )
    elif summary["post_count"] < requested_post_limit:
        post_limit_warning = (
            f"本次请求帖子上限为 {post_limit_note}，但当前安全抓取策略 "
            f"最多扫描 {search_page_limit} 页搜索结果，因此最终获得 {summary['post_count']} 条帖子样本。"
        )
    else:
        post_limit_warning = f"本次按帖子上限 {post_limit_note} 执行，最终获得 {summary['post_count']} 条帖子样本。"
    return {
        "platform": {
            "name": PLATFORM_NAME,
            "tagline": PLATFORM_TAGLINE,
            "version": PLATFORM_VERSION,
            "storage_backend": summary["database_backend"],
            "storage_location": summary["database_location"],
            "default_profile_slug": DEFAULT_PROFILE.slug,
            "pages": PLATFORM_PAGES,
        },
        "active_profile": profile,
        "summary": summary,
        "dashboard": dashboard,
        "datasets": {
            "topic_breakdown": dashboard["topic_breakdown"],
            "recent_runs": recent_runs,
            "artifacts": artifacts,
        },
        "operations": {
            "default_request": request_options,
            "risk_controls": [
                "抓取始终采用单线程顺序请求，不启用多线程或并发采集。",
                "每次请求都保留随机休眠；遇到 429 / 5xx 仅做有限重试和额外冷却，不会连续猛冲。",
                post_limit_warning,
                comment_limit_note,
                "远程抓取仅采样微博公开搜索页与热评接口；认证失效会立即中止，不做暴力重试。",
            ],
            "platform_notes": [
                "当前是泛用舆论分析平台，不再内置任何打包样本数据。",
                "#沈月向王鹤棣道歉# 仅作为默认关键词配置，不代表平台唯一业务主题。",
                "运行结果保存在 MySQL 与 data 目录报告文件中，便于历史回看与后续打包导出。",
            ],
        },
    }


def run_pipeline(
    profile_slug: str | None = None,
    profile_title: str | None = None,
    description: str | None = None,
    keywords: list[str] | None = None,
    source: str = DEFAULT_SOURCE,
    max_posts: int = 8,
    max_comments: int = 3,
    sleep_min: float = DEFAULT_SLEEP_MIN,
    sleep_max: float = DEFAULT_SLEEP_MAX,
    date_start: str | None = None,
    date_end: str | None = None,
) -> dict:
    ensure_data_dirs()
    selected_keywords = keywords or list(DEFAULT_KEYWORDS)
    resolved_profile = {
        "slug": profile_slug or DEFAULT_PROFILE.slug,
        "title": profile_title or DEFAULT_PROFILE.title,
        "description": description or DEFAULT_PROFILE.description,
        "domain": DEFAULT_PROFILE.domain,
        "keywords": selected_keywords,
        "is_default": (profile_slug or DEFAULT_PROFILE.slug) == DEFAULT_PROFILE.slug,
    }
    settings = CrawlSettings(
        source=source,
        max_posts=max_posts,
        max_comments=max_comments,
        sleep_min=sleep_min,
        sleep_max=sleep_max,
        date_start=date_start,
        date_end=date_end,
    )
    run_id = build_run_id(resolved_profile["slug"])
    artifacts = build_artifact_paths(run_id)
    raw_posts = SafeWeiboCrawler().crawl(selected_keywords, settings)
    raw_posts = _filter_posts_by_date_range(raw_posts, date_start=date_start, date_end=date_end)
    processed_posts = normalize_posts(raw_posts, max_comments=max_comments)
    summary = build_summary(processed_posts, selected_keywords, source=source)
    summary.update(
        {
            "run_id": run_id,
            "profile_slug": resolved_profile["slug"],
            "profile_title": resolved_profile["title"],
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "sentiment_method": CURRENT_SENTIMENT_METHOD,
            "sentiment_engine": sentiment_engine_name(),
        }
    )
    dashboard = build_dashboard(processed_posts, keywords=selected_keywords, sample_seed=run_id)

    raw_posts_path = Path(artifacts["raw_posts_path"])
    processed_posts_path = Path(artifacts["processed_posts_path"])
    report_path = Path(artifacts["report_path"])

    _write_json(raw_posts_path, raw_posts)
    _write_json(processed_posts_path, processed_posts)

    run_meta = {
        "id": run_id,
        "profile_slug": resolved_profile["slug"],
        "profile_title": resolved_profile["title"],
        "platform_name": PLATFORM_NAME,
        "keywords": selected_keywords,
        "source_mode": source,
        "created_at": summary["generated_at"],
        "post_count": summary["post_count"],
        "sample_comment_count": summary["sample_comment_count"],
        "database_backend": summary["database_backend"],
        "raw_posts_path": artifacts["raw_posts_path"],
        "processed_posts_path": artifacts["processed_posts_path"],
        "report_path": artifacts["report_path"],
    }
    save_analysis_run(run_meta, processed_posts)
    recent_runs = list_recent_runs(limit=8)

    request_options = {
        "profile_slug": resolved_profile["slug"],
        "profile_title": resolved_profile["title"],
        "description": resolved_profile["description"],
        "keywords": selected_keywords,
        "source": source,
        "max_posts": max_posts,
        "max_comments": max_comments,
        "sleep_min": sleep_min,
        "sleep_max": sleep_max,
        "date_start": date_start,
        "date_end": date_end,
    }
    report = build_platform_report(
        profile=resolved_profile,
        summary=summary,
        dashboard=dashboard,
        artifacts=artifacts,
        recent_runs=recent_runs,
        request_options=request_options,
    )

    _write_json(report_path, report)
    _write_json(LATEST_REPORT_PATH, report)
    return report


def _hydrate_legacy_report(report: dict) -> dict:
    summary = report.setdefault("summary", {})
    dashboard = report.setdefault("dashboard", {})
    report.setdefault("datasets", {})

    keyword_stats = dashboard.get("keyword_stats") or []
    dashboard.setdefault("post_keyword_stats", keyword_stats)
    dashboard.setdefault(
        "author_distribution",
        {
            "total_authors": 0,
            "max_posts_per_author": 0,
            "buckets": [
                {"label": label, "author_count": 0}
                for label, _matcher in AUTHOR_DISTRIBUTION_BUCKETS
            ],
        },
    )

    comment_insights = dashboard.get("comment_insights")
    if comment_insights is None:
        dashboard["comment_insights"] = {
            "total": int(summary.get("sample_comment_count", 0) or 0),
            "sentiment_breakdown": build_sentiment_breakdown_from_labels([]),
            "keyword_stats": [],
        }
    else:
        comment_insights.setdefault("keyword_stats", [])
        comment_insights.setdefault("total", int(summary.get("sample_comment_count", 0) or 0))
        comment_insights.setdefault("sentiment_breakdown", build_sentiment_breakdown_from_labels([]))

    datasets = report.setdefault("datasets", {})
    datasets.setdefault("topic_breakdown", dashboard.get("topic_breakdown") or [])
    return report


def load_platform_report(path: Path | None = None) -> dict:
    target = path or LATEST_REPORT_PATH
    if not target.exists():
        raise FileNotFoundError("请先运行数据管线，生成平台报告文件。")
    return _hydrate_legacy_report(_read_json(target))


def load_platform_report_by_run_id(run_id: str) -> dict:
    report_path = get_run_report_path(run_id)
    if not report_path:
        raise FileNotFoundError("未找到指定历史分析结果。")
    target = Path(report_path)
    if not target.exists():
        raise FileNotFoundError("历史分析结果存在记录，但报告文件已缺失。")
    return _hydrate_legacy_report(_read_json(target))


def _delete_artifact(path_value: str | None) -> None:
    if not path_value:
        return
    Path(path_value).unlink(missing_ok=True)


def _refresh_alias_report(alias_path: Path, deleted_run_id: str, fallback_report: dict | None) -> None:
    if not alias_path.exists():
        return

    try:
        aliased_report = _read_json(alias_path)
    except (OSError, json.JSONDecodeError):
        aliased_report = None

    if aliased_report and aliased_report.get("summary", {}).get("run_id") != deleted_run_id:
        return

    if fallback_report is None:
        alias_path.unlink(missing_ok=True)
        return

    _write_json(alias_path, fallback_report)


def delete_platform_run(run_id: str) -> dict:
    deleted = delete_analysis_run(run_id)
    if deleted is None:
        raise FileNotFoundError("未找到指定历史分析结果。")

    _delete_artifact(deleted.get("raw_posts_path"))
    _delete_artifact(deleted.get("processed_posts_path"))
    _delete_artifact(deleted.get("report_path"))

    candidates = list_recent_runs(limit=200)
    internal_prefixes = ("filter-check", "delete-history-")
    internal_slugs = {DEFAULT_PROFILE.slug}
    recent_runs = [
        item
        for item in candidates
        if (item.get("profile_slug") not in internal_slugs)
        and not any(str(item.get("profile_slug") or "").startswith(prefix) for prefix in internal_prefixes)
    ][:12]

    fallback_run_id = recent_runs[0]["id"] if recent_runs else None
    fallback_report = load_platform_report_by_run_id(fallback_run_id) if fallback_run_id else None

    _refresh_alias_report(LATEST_REPORT_PATH, run_id, fallback_report)

    return {
        "message": "历史分析已删除。",
        "deleted_run_id": run_id,
        "fallback_run_id": fallback_run_id,
        "recent_runs": recent_runs,
    }
