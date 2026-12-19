import asyncio
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.events import stream_events
from app.jobs import JobManager
from app.routes.auth import unseal_token
from app.services.abuse import (
    acquire_scan_slot,
    enforce_scan_rate_limit,
    release_scan_slot,
)
from app.services.pipeline import run_pipeline
from app.config import settings


router = APIRouter()


@router.api_route("/libcloud", methods=["GET", "POST"])
async def libcloud(
    username: str,
    request: Request,
    token: Optional[str] = None,
):
    enforce_scan_rate_limit(request)

    clean_username = (username or "").strip()
    auth = request.headers.get("authorization", "")
    if not token and auth.lower().startswith("bearer "):
        token = auth.split(" ", 1)[1].strip()

    if not token and settings.oauth_session_secret:
        token = unseal_token(request.cookies.get("libcloud_gh_token",""),settings.oauth_session_secret)

    if not await acquire_scan_slot():
        raise HTTPException(
            status_code=429,
            detail="Too many concurrent scans. Try again shortly.",
            headers={"Retry-After": "5"},
        )

    job_manager = JobManager()
    try:
        job_task = asyncio.create_task(run_pipeline(job_manager, clean_username, token))
    except Exception:
        release_scan_slot()
        raise

    async def event_stream():
        try:
            async for chunk in stream_events(job_manager.queue, job_task, request):
                yield chunk
        finally:
            release_scan_slot()

    return StreamingResponse(
        event_stream(),
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
        media_type="text/event-stream",
    )
