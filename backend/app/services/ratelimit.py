import asyncio
from contextlib import asynccontextmanager, nullcontext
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
from app.services.github_quota import (
    GitHubAccount, get_github_request_semaphore, get_github_search_bucket,
    personal_github_token, resolve_github_account,
)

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
        github_token: Optional[str] = None,
        **client_kwargs,
    ):
        self._client = httpx.AsyncClient(**client_kwargs)
        self._buckets = buckets if buckets is not None else {}
        self._personal_token = personal_github_token(github_token)
        self._github_account: GitHubAccount | None = None
        self._github_account_checked = False
        self._github_identity_lock = asyncio.Lock()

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
            limit_host = "api.github.com" if key == "api.github.com:identity" else key
            rate, burst = self._limits.get(limit_host, self._default_limit)
            bucket = TokenBucket(capacity=burst, fill_rate=rate)
        self._buckets[key] = bucket
        while len(self._buckets) > self.MAX_BUCKETS:
            self._buckets.pop(next(iter(self._buckets)), None)
        return bucket

    async def _github_context(self, url, kwargs) -> tuple[GitHubAccount | None, str]:
        parsed = urlparse(str(url))
        if parsed.hostname != "api.github.com":
            return None, ""
        path = parsed.path
        resource = "graphql" if path == "/graphql" else "search" if path.startswith("/search/") else "core"

        if not self._personal_token:
            return None, resource
        headers = httpx.Headers(self._client.headers)
        headers.update(kwargs.get("headers") or {})
        scheme, _, token = headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or token != self._personal_token:
            return None, resource

        async with self._github_identity_lock:
            if not self._github_account_checked:
                # Verification traffic has its own small shared budget.
                self._github_account = await resolve_github_account(
                    self._client, self._personal_token, self._bucket("api.github.com:identity")
                )
                self._github_account_checked = True
        return self._github_account, resource

    async def _acquire_request(
        self, bucket: TokenBucket, account: GitHubAccount | None, resource: str, method: str, url,
    ) -> httpx.Response | None:
        if account is not None:
            blocked = account.blocked_response(resource, method, str(url))
            if blocked is not None:
                return blocked
            await account.acquire(resource)
            return account.blocked_response(resource, method, str(url))

        if resource == "search":
            await get_github_search_bucket().acquire()
        await bucket.acquire()
        return None

    def _observe_github_response(
        self, account: GitHubAccount | None, resource: str, response: httpx.Response,
    ) -> None:
        if account is None:
            if resource == "search" and self._is_rate_limited(response):
                retry_after = parse_retry_after(response.headers.get("Retry-After"))
                if retry_after:
                    get_github_search_bucket().block(min(retry_after, 60))
            return

        account.observe(resource, response.headers)
        limited = self._is_rate_limited(response)
        if response.is_stream_consumed and response.status_code == 403:
            limited = limited or "rate limit" in response.text.lower()
        if resource == "graphql" and response.status_code == 200 and response.is_stream_consumed:
            try:
                errors = response.json().get("errors") or []
                limited = any(
                    isinstance(error, dict) and (
                        error.get("type") == "RATE_LIMITED"
                        or "rate limit" in str(error.get("message", "")).lower()
                    )
                    for error in errors
                )
            except (ValueError, AttributeError):
                pass

        if limited and response.headers.get("X-RateLimit-Remaining") != "0":
            retry_after = parse_retry_after(response.headers.get("Retry-After"))
            # A short, explicit Retry-After can use the normal retry path.
            # Otherwise stop subsequent calls until the secondary cooldown.
            if retry_after is None or retry_after > self._backoff_max:
                account.cooldown_until = max(account.cooldown_until, time.time() + (retry_after or 60))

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
        account, resource = await self._github_context(url, kwargs)
        bucket = account.api if account is not None else self._bucket(host)
        response: Optional[httpx.Response] = None

        for attempt in range(self._max_retries + 1):
            blocked = await self._acquire_request(bucket, account, resource, method, url)
            if blocked is not None:
                return blocked

            try:
                async with get_github_request_semaphore() if resource else nullcontext():
                    response = await self._client.request(method, url, **kwargs)
            except httpx.TransportError:
                if attempt >= self._max_retries:
                    raise
                await asyncio.sleep(self._backoff(attempt))
                continue

            self._observe_github_response(account, resource, response)
            if self._is_rate_limited(response):
                if account is not None and account.blocked_response(resource, method, str(url)) is not None:
                    return response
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
        account, resource = await self._github_context(url, kwargs)
        bucket = account.api if account is not None else self._bucket(host)
        attempt = 0
        while True:
            blocked = await self._acquire_request(bucket, account, resource, method, url)
            if blocked is not None:
                yield blocked
                return
            try:
                async with get_github_request_semaphore() if resource else nullcontext():
                    async with self._client.stream(method, url, **kwargs) as response:
                        self._observe_github_response(account, resource, response)
                        if account is not None and account.blocked_response(resource, method, str(url)) is not None:
                            yield response
                            return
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
