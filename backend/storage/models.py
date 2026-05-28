from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.storage.database import Base


class AnalysisRunRecord(Base):
    __tablename__ = "analysis_runs"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    profile_slug: Mapped[str] = mapped_column(String(120), index=True)
    profile_title: Mapped[str] = mapped_column(String(200))
    platform_name: Mapped[str] = mapped_column(String(120))
    keywords_json: Mapped[str] = mapped_column(Text)
    source_mode: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[str] = mapped_column(String(40), index=True)
    post_count: Mapped[int] = mapped_column(Integer)
    sample_comment_count: Mapped[int] = mapped_column(Integer)
    database_backend: Mapped[str] = mapped_column(String(40))
    raw_posts_path: Mapped[str] = mapped_column(String(255))
    processed_posts_path: Mapped[str] = mapped_column(String(255))
    report_path: Mapped[str] = mapped_column(String(255))

    posts: Mapped[list["PostRecord"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class PostRecord(Base):
    __tablename__ = "posts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), index=True
    )
    source_post_id: Mapped[str] = mapped_column(String(64), index=True)
    keyword: Mapped[str] = mapped_column(String(50), index=True)
    author: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[str] = mapped_column(String(40), index=True)
    content: Mapped[str] = mapped_column(Text)
    likes: Mapped[int] = mapped_column(Integer)
    reposts: Mapped[int] = mapped_column(Integer)
    public_comment_count: Mapped[int] = mapped_column(Integer)
    sample_comment_count: Mapped[int] = mapped_column(Integer)
    engagement: Mapped[int] = mapped_column(Integer)
    sentiment_label: Mapped[str] = mapped_column(String(20))

    run: Mapped[AnalysisRunRecord] = relationship(back_populates="posts")
    comments: Mapped[list["CommentRecord"]] = relationship(
        back_populates="post", cascade="all, delete-orphan"
    )


class CommentRecord(Base):
    __tablename__ = "comments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_comment_id: Mapped[str] = mapped_column(String(64), index=True)
    post_id: Mapped[str] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    author: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[str] = mapped_column(String(40), index=True)
    content: Mapped[str] = mapped_column(Text)
    sentiment_label: Mapped[str] = mapped_column(String(20))

    post: Mapped[PostRecord] = relationship(back_populates="comments")
