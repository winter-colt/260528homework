from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.storage.database import Base, database_backend_name, init_database, session_scope
from backend.storage.models import AnalysisRunRecord, CommentRecord, PostRecord

SQLITE_PATH = Path(__file__).resolve().with_name("back.db")


def _copy_runs(sqlite_session) -> int:
    with session_scope() as source_session:
        rows = source_session.execute(
            select(AnalysisRunRecord).order_by(AnalysisRunRecord.created_at, AnalysisRunRecord.id)
        ).scalars()
        copied = 0
        for row in rows:
            sqlite_session.add(
                AnalysisRunRecord(
                    id=row.id,
                    profile_slug=row.profile_slug,
                    profile_title=row.profile_title,
                    platform_name=row.platform_name,
                    keywords_json=row.keywords_json,
                    source_mode=row.source_mode,
                    created_at=row.created_at,
                    post_count=row.post_count,
                    sample_comment_count=row.sample_comment_count,
                    database_backend=row.database_backend,
                    raw_posts_path=row.raw_posts_path,
                    processed_posts_path=row.processed_posts_path,
                    report_path=row.report_path,
                )
            )
            copied += 1
        return copied


def _copy_posts(sqlite_session) -> int:
    with session_scope() as source_session:
        rows = source_session.execute(
            select(PostRecord).order_by(PostRecord.run_id, PostRecord.created_at, PostRecord.id)
        ).scalars()
        copied = 0
        for row in rows:
            sqlite_session.add(
                PostRecord(
                    id=row.id,
                    run_id=row.run_id,
                    source_post_id=row.source_post_id,
                    keyword=row.keyword,
                    author=row.author,
                    created_at=row.created_at,
                    content=row.content,
                    likes=row.likes,
                    reposts=row.reposts,
                    public_comment_count=row.public_comment_count,
                    sample_comment_count=row.sample_comment_count,
                    engagement=row.engagement,
                    sentiment_label=row.sentiment_label,
                )
            )
            copied += 1
        return copied


def _copy_comments(sqlite_session) -> int:
    with session_scope() as source_session:
        rows = source_session.execute(
            select(CommentRecord).order_by(CommentRecord.post_id, CommentRecord.created_at, CommentRecord.id)
        ).scalars()
        copied = 0
        for row in rows:
            sqlite_session.add(
                CommentRecord(
                    id=row.id,
                    source_comment_id=row.source_comment_id,
                    post_id=row.post_id,
                    author=row.author,
                    created_at=row.created_at,
                    content=row.content,
                    sentiment_label=row.sentiment_label,
                )
            )
            copied += 1
        return copied


def export_mysql_to_sqlite() -> Path:
    init_database()
    if database_backend_name() != "mysql":
        raise RuntimeError("当前源数据库不是 MySQL，已停止导出。")

    SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
    if SQLITE_PATH.exists():
        SQLITE_PATH.unlink()

    sqlite_url = f"sqlite:///{SQLITE_PATH.resolve().as_posix()}"
    sqlite_engine = create_engine(sqlite_url, future=True)
    Base.metadata.create_all(bind=sqlite_engine)
    SqliteSession = sessionmaker(bind=sqlite_engine, autoflush=False, autocommit=False, future=True)

    with SqliteSession() as sqlite_session:
        run_count = _copy_runs(sqlite_session)
        post_count = _copy_posts(sqlite_session)
        comment_count = _copy_comments(sqlite_session)
        sqlite_session.commit()

    print(
        f"已导出到 {SQLITE_PATH}："
        f"{run_count} 条分析批次，{post_count} 条帖子，{comment_count} 条评论。"
    )
    return SQLITE_PATH


if __name__ == "__main__":
    export_mysql_to_sqlite()
