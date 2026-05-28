from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from backend.auth.session_store import (
    build_auth_status,
    clear_manual_cookie,
    save_manual_cookie,
    verify_manual_cookie,
)
from backend.analysis.pipeline import (
    delete_platform_run,
    load_platform_report,
    load_platform_report_by_run_id,
    run_pipeline,
)
from backend.storage.repositories import list_recent_runs
from backend.config import DEFAULT_PROFILE, PLATFORM_NAME
from backend.crawler.client import ManualAuthRequiredError
from backend.schemas.dashboard import (
    AuthSessionUpdateRequest,
    AuthStatusResponse,
    DeleteRunResponse,
    PlatformReportResponse,
    PipelineRunRequest,
    PipelineRunResponse,
    RecentRun,
)

app = FastAPI(
    title=f"{PLATFORM_NAME} API",
    version="0.2.0",
    summary="Platform backend for local public-opinion analysis experiments.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check() -> dict:
    return {"status": "ok", "mode": "local-platform", "platform": PLATFORM_NAME}


@app.get("/api/platform/report", response_model=PlatformReportResponse)
def get_platform_report() -> PlatformReportResponse:
    try:
        return PlatformReportResponse.model_validate(load_platform_report())
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/platform/history", response_model=list[RecentRun])
def get_platform_history(
    limit: int = Query(12, ge=1, le=50, description="Maximum number of recent runs to return."),
    include_internal: bool = Query(False, description="Include internal/test runs (debug)."),
) -> list[RecentRun]:
    candidates = list_recent_runs(limit=200)
    if not include_internal:
        internal_prefixes = ("filter-check", "delete-history-")
        internal_slugs = {DEFAULT_PROFILE.slug}

        def is_internal(item: dict) -> bool:
            slug = str(item.get("profile_slug") or "")
            return slug in internal_slugs or any(slug.startswith(prefix) for prefix in internal_prefixes)

        candidates = [item for item in candidates if not is_internal(item)]

    return [RecentRun.model_validate(item) for item in candidates[:limit]]


@app.get("/api/platform/report/{run_id}", response_model=PlatformReportResponse)
def get_platform_report_by_run_id(run_id: str) -> PlatformReportResponse:
    try:
        return PlatformReportResponse.model_validate(load_platform_report_by_run_id(run_id))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.delete("/api/platform/history/{run_id}", response_model=DeleteRunResponse)
def delete_platform_history_run(run_id: str) -> DeleteRunResponse:
    try:
        result = delete_platform_run(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return DeleteRunResponse.model_validate(result)


@app.get("/api/platform/auth/status", response_model=AuthStatusResponse)
def get_platform_auth_status() -> AuthStatusResponse:
    return AuthStatusResponse.model_validate(build_auth_status())


@app.post("/api/platform/auth/session", response_model=AuthStatusResponse)
def save_platform_auth_session(request: AuthSessionUpdateRequest) -> AuthStatusResponse:
    status = save_manual_cookie(request.cookie_string)
    status = verify_manual_cookie()
    return AuthStatusResponse.model_validate(status)


@app.post("/api/platform/auth/verify", response_model=AuthStatusResponse)
def verify_platform_auth_session() -> AuthStatusResponse:
    return AuthStatusResponse.model_validate(verify_manual_cookie())


@app.delete("/api/platform/auth/session", response_model=AuthStatusResponse)
def clear_platform_auth_session() -> AuthStatusResponse:
    return AuthStatusResponse.model_validate(clear_manual_cookie())


@app.post("/api/platform/run", response_model=PipelineRunResponse)
def execute_platform_run(request: PipelineRunRequest) -> PipelineRunResponse:
    try:
        report = run_pipeline(
            profile_slug=request.profile_slug,
            profile_title=request.profile_title,
            description=request.description,
            keywords=request.keywords,
            source=request.source,
            max_posts=request.max_posts,
            max_comments=request.max_comments,
            sleep_min=request.sleep_min,
            sleep_max=request.sleep_max,
            date_start=request.date_start,
            date_end=request.date_end,
        )
    except ManualAuthRequiredError as exc:
        raise HTTPException(status_code=409, detail=exc.detail) from exc

    summary = report["summary"]
    message = (
        f"平台分析已完成：{summary['post_count']} 条帖子、"
        f"{summary['sampled_comment_post_count']} 条帖子带评论样本、"
        f"{summary['sample_comment_count']} 条评论样本。"
    )
    return PipelineRunResponse(
        message=message,
        summary=summary,
        report_path=report["datasets"]["artifacts"]["report_path"],
    )
