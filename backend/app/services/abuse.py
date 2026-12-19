"""Lightweight abuse protection for public scan and share endpoints."""

from __future__ import annotations

import asyncio
import math
import time
from collections import deque
from typing import Optional

from fastapi import HTTPException, Request


RATE_LIMIT_WINDOW_SECONDS = 60.0
LIBCLOUD_SCAN_RATE_LIMIT = 15
SHARE_CREATE_RATE_LIMIT = 30
MAX_CONCURRENT_SCANS = 5


class SlidingWindowLimiter:
    """In-memory per-key sliding-window rate limiter."""

    MAX_KEYS = 10_000

    def __init__(self, limit: int, window_seconds: float):
        if limit < 1:
            raise ValueError("limit must be >= 1")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be > 0")
        self.limit = int(limit)
        self.window_seconds = float(window_seconds)
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        hits = self._hits.get(key)
        if hits is None:
            hits = deque()
            self._hits[key] = hits
        else:
            while hits and hits[0] <= cutoff:
                hits.popleft()

        if len(hits) >= self.limit:
            retry_after = max(1, int(math.ceil(self.window_seconds - (now - hits[0]))))
            return False, retry_after

        hits.append(now)
        if len(self._hits) > self.MAX_KEYS:
            self._prune(cutoff)
        return True, 0

    def _prune(self, cutoff: float) -> None:
        stale = [
            key
            for key, hits in self._hits.items()
            if not hits or hits[-1] <= cutoff
        ]
        for key in stale:
            self._hits.pop(key, None)

    def reset(self) -> None:
        self._hits.clear()


_scan_limiter = SlidingWindowLimiter(
    LIBCLOUD_SCAN_RATE_LIMIT, RATE_LIMIT_WINDOW_SECONDS
)
_share_limiter = SlidingWindowLimiter(
    SHARE_CREATE_RATE_LIMIT, RATE_LIMIT_WINDOW_SECONDS
)
_ACTIVE_SCANS: Optional[asyncio.Semaphore] = None


def client_ip(request: Request) -> str:
    """Best-effort client IP behind a reverse proxy."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first = forwarded.split(",", 1)[0].strip()
        if first:
            return first
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip
    return request.client.host if request.client else "unknown"


def _enforce(limiter: SlidingWindowLimiter, request: Request, detail: str) -> None:
    allowed, retry_after = limiter.allow(client_ip(request))
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=detail,
            headers={"Retry-After": str(retry_after)},
        )


def enforce_scan_rate_limit(request: Request) -> None:
    _enforce(
        _scan_limiter,
        request,
        "Too many scan requests from this address. Try again later.",
    )


def enforce_share_rate_limit(request: Request) -> None:
    _enforce(
        _share_limiter,
        request,
        "Too many share requests from this address. Try again later.",
    )


def get_active_scan_semaphore() -> asyncio.Semaphore:
    global _ACTIVE_SCANS
    if _ACTIVE_SCANS is None:
        _ACTIVE_SCANS = asyncio.Semaphore(MAX_CONCURRENT_SCANS)
    return _ACTIVE_SCANS


async def acquire_scan_slot() -> bool:
    """Take a global scan slot immediately, or return False when all are busy."""
    semaphore = get_active_scan_semaphore()
    if semaphore.locked():
        return False
    await semaphore.acquire()
    return True


def release_scan_slot() -> None:
    get_active_scan_semaphore().release()


def reset_abuse_limits() -> None:
    """Clear in-memory counters (used by tests)."""
    _scan_limiter.reset()
    _share_limiter.reset()
