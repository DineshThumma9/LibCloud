import asyncio
from contextlib import asynccontextmanager
import logging
import random
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Optional
from urllib.parse import urlparse

import httpx

from app.config import settings
from app.services.bucket import TokenBucket

log = logging.getLogger(__name__)

# 429 is handled separately because it carries Retry-After semantics.
RETRY_STATUSES = {500, 502, 503, 504}

_SHARED_BUCKETS: Optional[dict[str, TokenBucket]] = None


def get_shared_rate_limit_buckets() -> dict[str, TokenBucket]:
    """One shared per-host TokenBucket map across outbound resolvers in this process."""
    global _SHARED_BUCKETS
    if _SHARED_BUCKETS is None:
        _SHARED_BUCKETS = {}
    return _SHARED_BUCKETS


def parse_retry_after(value: Optional[str]) -> Optional[float]:
    """Parse Retry-After as seconds or an HTTP date. Returns None if invalid."""
    if not value:
        return None

    value = value.strip()
    if not value:
        return None

    try:
        return max(0.0, float(value))
    except ValueError:
        pass

    try:
        retry_at = parsedate_to_datetime(value)
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None


class RateLimitedClient:
    """An httpx-compatible client with per-host token buckets and 429 retries.

    All outbound HTTP should go through this wrapper. The host is derived from
    the URL, so callers do not need to pass a domain.
    """

    MAX_BUCKETS = 512

    def __init__(
        self,
        *,
        buckets: Optional[dict[str, TokenBucket]] = None,
        limits: Optional[dict[str, tuple[float, int]]] = None,
        default_limit: Optional[tuple[float, int]] = None,
        max_retries: Optional[int] = None,
        backoff_base: Optional[float] = None,
        backoff_max: Optional[float] = None,
        **client_kwargs,
    ):
        self._client = httpx.AsyncClient(**client_kwargs)
        self._buckets = buckets if buckets is not None else {}

        effective_limits = limits if limits is not None else settings.effective_rate_limits()
        self._limits = {
            host.lower(): (float(rate), int(burst))
            for host, (rate, burst) in effective_limits.items()
        }
        self._default_limit = default_limit or (
            float(settings.rate_limit_default_rps),
            int(settings.rate_limit_default_burst),
        )

        self._max_retries = max(
            0,
            int(settings.rate_limit_max_retries if max_retries is None else max_retries),
        )
        self._backoff_base = max(
            0.0,
            float(
                settings.rate_limit_backoff_base_seconds
                if backoff_base is None
                else backoff_base
            ),
        )
        self._backoff_max = max(
            self._backoff_base,
            float(
                settings.rate_limit_backoff_max_seconds
                if backoff_max is None
                else backoff_max
            ),
        )

    @property
    def buckets(self) -> dict[str, TokenBucket]:
        """Exposed for diagnostics and tests; not required by callers."""
        return self._buckets

    def _bucket(self, host: str) -> TokenBucket:
        key = (host or "").lower()
        bucket = self._buckets.pop(key, None)
        if bucket is None:
            rate, burst = self._limits.get(key, self._default_limit)
            bucket = TokenBucket(capacity=burst, fill_rate=rate)
        self._buckets[key] = bucket
        while len(self._buckets) > self.MAX_BUCKETS:
            self._buckets.pop(next(iter(self._buckets)), None)
        return bucket

    def _backoff(self, attempt: int) -> float:
        """Exponential backoff with full jitter, capped at backoff_max."""
        ceiling = min(self._backoff_max, self._backoff_base * (2**attempt))
        return random.uniform(0, ceiling) if ceiling > 0 else 0.0

    @staticmethod
    def _is_rate_limited(response: httpx.Response) -> bool:
        if response.status_code == 429:
            return True
        if response.status_code == 403:
            # GitHub uses 403 for primary/secondary rate limits.
            return (
                response.headers.get("Retry-After") is not None
                or response.headers.get("X-RateLimit-Remaining") == "0"
            )
        return False

    def _retry_delay(self, response: httpx.Response, attempt: int) -> Optional[float]:
        retry_after = parse_retry_after(response.headers.get("Retry-After"))
        if retry_after is not None:
            return retry_after if retry_after <= self._backoff_max else None

        reset = response.headers.get("X-RateLimit-Reset")
        if reset:
            try:
                delay = max(0.0, float(reset) - time.time())
            except ValueError:
                delay = None
            if delay is not None:
                # A quota reset far beyond the backoff cap cannot be waited out
                # inside a live scan; return the 403 instead of hammering GitHub.
                return delay if delay <= self._backoff_max else None

        return self._backoff(attempt)

    async def request(self, method: str, url, **kwargs) -> httpx.Response:
        host = urlparse(str(url)).hostname or ""
        bucket = self._bucket(host)
        response: Optional[httpx.Response] = None

        for attempt in range(self._max_retries + 1):
            await bucket.acquire()

            try:
                response = await self._client.request(method, url, **kwargs)
            except httpx.TransportError:
                if attempt >= self._max_retries:
                    raise
                await asyncio.sleep(self._backoff(attempt))
                continue

            if self._is_rate_limited(response):
                wait = self._retry_delay(response, attempt)
                if wait is None:
                    log.warning(
                        "Rate limited by %s (HTTP %d); quota reset is too far away, not retrying",
                        host or "unknown",
                        response.status_code,
                    )
                    return response
                log.warning(
                    "Rate limited by %s (HTTP %d); pausing %.2fs",
                    host or "unknown",
                    response.status_code,
                    wait,
                )
                bucket.block(wait)
                if attempt < self._max_retries:
                    continue
                return response

            if response.status_code in RETRY_STATUSES and attempt < self._max_retries:
                wait = self._backoff(attempt)
                log.warning(
                    "HTTP %d from %s; retrying in %.2fs",
                    response.status_code,
                    host or "unknown",
                    wait,
                )
                await asyncio.sleep(wait)
                continue

            return response

        assert response is not None
        return response

    async def get(self, url, **kwargs) -> httpx.Response:
        return await self.request("GET", url, **kwargs)

    async def post(self, url, **kwargs) -> httpx.Response:
        return await self.request("POST", url, **kwargs)

    @asynccontextmanager
    async def stream(self, method: str, url, **kwargs):
        """Rate-limited streaming request yielding a live httpx.Response.

        Mirrors ``request`` retry semantics for rate limits and transport errors
        while letting callers abort oversized downloads without buffering them.
        """
        host = urlparse(str(url)).hostname or ""
        bucket = self._bucket(host)
        attempt = 0
        while True:
            await bucket.acquire()
            try:
                async with self._client.stream(method, url, **kwargs) as response:
                    if self._is_rate_limited(response) and attempt < self._max_retries:
                        wait = self._retry_delay(response, attempt)
                        if wait is not None:
                            log.warning(
                                "Rate limited by %s (HTTP %d); pausing %.2fs",
                                host or "unknown",
                                response.status_code,
                                wait,
                            )
                            bucket.block(wait)
                            attempt += 1
                            continue
                    yield response
                    return
            except httpx.TransportError:
                if attempt >= self._max_retries:
                    raise
                await asyncio.sleep(self._backoff(attempt))
                attempt += 1
                continue

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.aclose()
