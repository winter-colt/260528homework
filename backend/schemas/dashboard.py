from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from backend.config import (
    DEFAULT_KEYWORDS,
    DEFAULT_PROFILE,
    DEFAULT_SLEEP_MAX,
    DEFAULT_SLEEP_MIN,
)


class DateRange(BaseModel):
    start: str
    end: str


class PlatformPage(BaseModel):
    path: str
    title: str
    description: str


class PlatformInfo(BaseModel):
    name: str
    tagline: str
    version: str
    storage_backend: str
    storage_location: str
    default_profile_slug: str
    pages: list[PlatformPage]


class ActiveProfile(BaseModel):
    slug: str
    title: str
    description: str
    domain: str
    keywords: list[str]
    is_default: bool


class Summary(BaseModel):
    run_id: str
    profile_slug: str
    profile_title: str
    generated_at: str
    keywords: list[str]
    post_count: int
    sample_comment_count: int
    sampled_comment_post_count: int = 0
    source_mode: str
    total_engagement: int
    avg_engagement: int
    database_backend: str
    database_location: str
    date_range: DateRange


class TrendPoint(BaseModel):
    date: str
    posts: int
    engagement: int
    avg_sentiment_score: float


class SentimentStat(BaseModel):
    label: str
    count: int
    share: float


class KeywordStat(BaseModel):
    word: str
    count: int


class AuthorDistributionBucket(BaseModel):
    label: str
    author_count: int


class AuthorDistribution(BaseModel):
    total_authors: int
    max_posts_per_author: int
    buckets: list[AuthorDistributionBucket]


class EngagementBreakdown(BaseModel):
    likes: int
    reposts: int
    comments: int
    total: int
    like_share: float
    repost_share: float
    comment_share: float


class TopicStat(BaseModel):
    keyword: str
    posts: int
    sample_comments: int
    engagement: int
    avg_sentiment_score: float


class TopPost(BaseModel):
    id: str
    keyword: str
    author: str
    content: str
    created_at: str
    likes: int
    reposts: int
    public_comment_count: int
    engagement: int
    sentiment_label: str


class SampleComment(BaseModel):
    id: str
    post_id: str
    author: str
    content: str
    created_at: str
    sentiment_label: str


class CommentInsights(BaseModel):
    total: int
    sentiment_breakdown: list[SentimentStat]
    keyword_stats: list[KeywordStat]


class ArtifactPaths(BaseModel):
    raw_posts_path: str
    processed_posts_path: str
    report_path: str
    latest_report_path: str


class RecentRun(BaseModel):
    id: str
    profile_slug: str
    profile_title: str
    created_at: str
    keywords: list[str]
    source_mode: str
    post_count: int
    sample_comment_count: int
    database_backend: str
    report_path: str


class DashboardSection(BaseModel):
    class InsightCard(BaseModel):
        title: str
        value: str
        detail: str
        tone: str

    class UserTakeaway(BaseModel):
        title: str
        detail: str

    trends: list[TrendPoint]
    sentiment_breakdown: list[SentimentStat]
    keyword_stats: list[KeywordStat]
    post_keyword_stats: list[KeywordStat] = Field(default_factory=list)
    author_distribution: AuthorDistribution | None = None
    topic_breakdown: list[TopicStat]
    comment_insights: CommentInsights | None = None
    engagement_breakdown: EngagementBreakdown | None = None
    top_posts: list[TopPost]
    sample_comments: list[SampleComment]
    insight_cards: list[InsightCard]
    user_takeaways: list[UserTakeaway]
    highlights: list[str]


class DatasetSection(BaseModel):
    topic_breakdown: list[TopicStat]
    recent_runs: list[RecentRun]
    artifacts: ArtifactPaths


class RequestPreview(BaseModel):
    profile_slug: str
    profile_title: str
    description: str
    keywords: list[str]
    source: Literal["remote"]
    max_posts: int
    max_comments: int
    sleep_min: float
    sleep_max: float
    date_start: str | None = None
    date_end: str | None = None


class OperationsSection(BaseModel):
    default_request: RequestPreview
    risk_controls: list[str]
    platform_notes: list[str]


class PlatformReportResponse(BaseModel):
    platform: PlatformInfo
    active_profile: ActiveProfile
    summary: Summary
    dashboard: DashboardSection
    datasets: DatasetSection
    operations: OperationsSection


class PipelineRunRequest(BaseModel):
    profile_slug: str = DEFAULT_PROFILE.slug
    profile_title: str = DEFAULT_PROFILE.title
    description: str = DEFAULT_PROFILE.description
    keywords: list[str] = Field(default_factory=lambda: list(DEFAULT_KEYWORDS))
    source: Literal["remote"] = "remote"
    max_posts: int = 8
    max_comments: int = 3
    sleep_min: float = DEFAULT_SLEEP_MIN
    sleep_max: float = DEFAULT_SLEEP_MAX
    date_start: str | None = None
    date_end: str | None = None


class PipelineRunResponse(BaseModel):
    message: str
    summary: Summary
    report_path: str


class DeleteRunResponse(BaseModel):
    message: str
    deleted_run_id: str
    fallback_run_id: str | None = None
    recent_runs: list[RecentRun]


class AuthStatusResponse(BaseModel):
    configured: bool
    verified: bool | None = None
    last_saved_at: str | None = None
    last_verified_at: str | None = None
    message: str
    login_url: str
    visitor_url: str
    search_url_template: str
    guide: list[str]
    risk_plan: list[str]


class AuthSessionUpdateRequest(BaseModel):
    cookie_string: str
