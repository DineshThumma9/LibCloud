import asyncio

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.abuse import (
    LIBCLOUD_SCAN_RATE_LIMIT,
    MAX_CONCURRENT_SCANS,
    SlidingWindowLimiter,
    acquire_scan_slot,
    release_scan_slot,
)


def test_sliding_window_limiter_blocks_and_recovers(monkeypatch):
    now = [100.0]
    monkeypatch.setattr("app.services.abuse.time.monotonic", lambda: now[0])

    limiter = SlidingWindowLimiter(2, 10.0)
    assert limiter.allow("ip") == (True, 0)
    assert limiter.allow("ip") == (True, 0)
    allowed, retry_after = limiter.allow("ip")
    assert allowed is False
    assert retry_after == 10

    now[0] += 10.0
    assert limiter.allow("ip") == (True, 0)


@pytest.mark.anyio
async def test_global_concurrent_scan_cap():
    acquired = 0
    try:
        for _ in range(MAX_CONCURRENT_SCANS):
            assert await acquire_scan_slot() is True
            acquired += 1
        assert await acquire_scan_slot() is False
    finally:
        for _ in range(acquired):
            release_scan_slot()

    assert await acquire_scan_slot() is True
    release_scan_slot()


def test_libcloud_rate_limit_per_ip(monkeypatch):
    async def fake_run_pipeline(job_manager, username, token=None, scan_all=False):
        await job_manager.emit("done", {})

    monkeypatch.setattr("app.routes.scan.run_pipeline", fake_run_pipeline)
    client = TestClient(app)
    headers = {"X-Forwarded-For": "203.0.113.77"}

    for _ in range(LIBCLOUD_SCAN_RATE_LIMIT):
        response = client.get("/libcloud?username=octocat", headers=headers)
        assert response.status_code == 200

    limited = client.get("/libcloud?username=octocat", headers=headers)
    assert limited.status_code == 429
    assert limited.headers.get("retry-after")

    other_ip = client.get(
        "/libcloud?username=octocat",
        headers={"X-Forwarded-For": "203.0.113.78"},
    )
    assert other_ip.status_code == 200
