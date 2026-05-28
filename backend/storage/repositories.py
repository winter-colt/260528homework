from __future__ import annotations

import json

from sqlalchemy import desc, select

from backend.storage.database import init_database, session_scope
from backend.storage.models import AnalysisRunRecord, CommentRecord, PostRecord


def _serialize_run(row: AnalysisRunRecord) -> dict:
    return {
        "id": row.id,
        "profile_slug": row.profile_slug,
        "profile_title": row.profile_title,
        "created_at": row.created_at,
        "keywords": json.loads(row.keywords_json),
        "source_mode": row.source_mode,
        "post_count": row.post_count,
        "sample_comment_count": row.sample_comment_count,
        "database_backend": row.database_backend,
        "raw_posts_path": row.raw_posts_path,
        "processed_posts_path": row.processed_posts_path,
        "report_path": row.report_path,
    }


def save_analysis_run(run_meta: dict, posts: list[dict]) -> None:
    init_database()
    with session_scope() as session:
        existing = session.get(AnalysisRunRecord, run_meta["id"])
        if existing is not None:
            session.delete(existing)
            session.flush()

        session.add(
            AnalysisRunRecord(
                id=run_meta["id"],
                profile_slug=run_meta["profile_slug"],
                profile_title=run_meta["profile_title"],
                platform_name=run_meta["platform_name"],
                keywords_json=json.dumps(run_meta["keywords"], ensure_ascii=False),
                source_mode=run_meta["source_mode"],
                created_at=run_meta["created_at"],
                post_count=run_meta["post_count"],
                sample_comment_count=run_meta["sample_comment_count"],
                database_backend=run_meta["database_backend"],
                raw_posts_path=run_meta["raw_posts_path"],
                processed_posts_path=run_meta["processed_posts_path"],
                report_path=run_meta["report_path"],
            )
        )

        for post in posts:
            stored_post_id = f"{run_meta['id']}::{post['id']}"[:64]
            session.add(
                PostRecord(
                    id=stored_post_id,
                    run_id=run_meta["id"],
                    source_post_id=post["id"],
                    keyword=post["keyword"],
                    author=post["author"],
                    created_at=post["created_at"],
                    content=post["content"],
                    likes=post["likes"],
                    reposts=post["reposts"],
                    public_comment_count=post["public_comment_count"],
                    sample_comment_count=post["sample_comment_count"],
                    engagement=post["engagement"],
                    sentiment_label=post["sentiment_label"],
                )
            )

            for comment in post["comments"]:
                stored_comment_id = f"{run_meta['id']}::{comment['id']}"[:64]
                session.add(
                    CommentRecord(
                        id=stored_comment_id,
                        source_comment_id=comment["id"],
                        post_id=stored_post_id,
                        author=comment["author"],
                        created_at=comment["created_at"],
                        content=comment["content"],
                        sentiment_label=comment["sentiment_label"],
                    )
                )


def list_recent_runs(limit: int = 8) -> list[dict]:
    init_database()
    with session_scope() as session:
        rows = session.execute(
            select(AnalysisRunRecord)
            .order_by(desc(AnalysisRunRecord.created_at))
            .limit(limit)
        ).scalars()

        return [_serialize_run(row) for row in rows]


def get_run_report_path(run_id: str) -> str | None:
    init_database()
    with session_scope() as session:
        row = session.get(AnalysisRunRecord, run_id)
        if row is None:
            return None
        return row.report_path


def delete_analysis_run(run_id: str) -> dict | None:
    init_database()
    with session_scope() as session:
        row = session.get(AnalysisRunRecord, run_id)
        if row is None:
            return None

        deleted = _serialize_run(row)
        session.delete(row)
        session.flush()
        return deleted
