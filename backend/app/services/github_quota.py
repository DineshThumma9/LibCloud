"""Account-local GitHub API pacing and quota tracking."""

import asyncio
import hashlib
import math
import os
import time
from collections import OrderedDict
from dataclasses import dataclass, field

import httpx

from app.config import settings
from app.services.bucket import TokenBucket


def personal_github_token(token: str | None) -> str | None:
    """Only credentials supplied by the scan qualify for personal access."""
    if token and token != os.environ.get("GITHUB_TOKEN"):
        return token
    return None


@dataclass
class ResourceQuota:
    remaining: int
    limit: int
    reset_at: float
    pace: TokenBucket = field(default_factory=lambda: TokenBucket(1, 1))


@dataclass
class GitHubAccount:
    api: TokenBucket
    search: TokenBucket
    quotas: dict[str, ResourceQuota] = field(default_factory=dict)
    cooldown_until: float = 0.0

    def observe(self, resource: str, headers: httpx.Headers) -> None:
        """Use GitHub's separate REST, GraphQL and search quota snapshots."""
        try:
            remaining = int(headers["x-ratelimit-remaining"])
            limit = int(headers.get("x-ratelimit-limit", "30" if resource == "search" else "5000"))
            reset_at = float(headers["x-ratelimit-reset"])
        except (KeyError, ValueError):
            return
        if limit <= 0 or remaining < 0 or not math.isfinite(reset_at) or reset_at <= time.time():
            return

        current = self.quotas.get(resource)
        if current and current.reset_at > reset_at:
            return
        if current and current.reset_at == reset_at:
            # Concurrent responses may finish out of order within one window.
            current.remaining = min(current.remaining, remaining)
            return
        self.quotas[resource] = ResourceQuota(remaining, limit, reset_at)

    def blocked_response(self, resource: str, method: str, url: str) -> httpx.Response | None:
        now = time.time()
        quota = self.quotas.get(resource)
        if quota and quota.reset_at <= now:
            self.quotas.pop(resource)
            quota = None

        if quota and quota.remaining == 0:
            return httpx.Response(
                429,
                headers={
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Limit": str(quota.limit),
                    "X-RateLimit-Reset": str(int(quota.reset_at)),
                    "X-RateLimit-Resource": resource,
                },
                json={"message": "GitHub API rate limit exceeded."},
                request=httpx.Request(method, url),
            )
        if self.cooldown_until > now:
            return httpx.Response(
                429,
                headers={"Retry-After": str(math.ceil(self.cooldown_until - now))},
                json={"message": "GitHub secondary rate limit exceeded."},
                request=httpx.Request(method, url),
            )
        return None

    async def acquire(self, resource: str) -> None:
        quota = self.quotas.get(resource)
        if quota and quota.reset_at > time.time() and 0 < quota.remaining <= quota.limit * 0.2:
            # Preserve short scan bursts while the quota is healthy. Near the
            # limit, spread the remaining budget over the rest of its window.
            ceiling = self.search.fill_rate if resource == "search" else self.api.fill_rate
            quota.pace.fill_rate = min(
                ceiling, max(0.2, quota.remaining / max(1, quota.reset_at - time.time()))
            )
            await quota.pace.acquire()
        if resource == "search":
            await self.search.acquire()
        await self.api.acquire()


_MAX_ACCOUNTS = 512
_IDENTITY_TTL_SECONDS = 3600
_FAILED_IDENTITY_TTL_SECONDS = 30
_TOKEN_ACCOUNTS: OrderedDict[str, tuple[int | None, float]] = OrderedDict()
_ACCOUNTS: OrderedDict[int, GitHubAccount] = OrderedDict()
_SHARED_SEARCH_BUCKET: TokenBucket | None = None
_SHARED_SEARCH_CONFIG: tuple[float, int] | None = None
_GITHUB_REQUEST_SEMAPHORE: asyncio.Semaphore | None = None


def get_github_request_semaphore() -> asyncio.Semaphore:
    global _GITHUB_REQUEST_SEMAPHORE
    if _GITHUB_REQUEST_SEMAPHORE is None:
        _GITHUB_REQUEST_SEMAPHORE = asyncio.Semaphore(settings.github_max_concurrent_requests)
    return _GITHUB_REQUEST_SEMAPHORE


def _remember(mapping: OrderedDict, key, value) -> None:
    mapping[key] = value
    mapping.move_to_end(key)
    while len(mapping) > _MAX_ACCOUNTS:
        mapping.popitem(last=False)


async def resolve_github_account(
    client: httpx.AsyncClient,
    token: str,
    identity_bucket: TokenBucket,
) -> GitHubAccount | None:
    """Verify a token's owner using GitHub, and cache only a hash and account ID."""
    fingerprint = hashlib.sha256(token.encode()).hexdigest()
    cached = _TOKEN_ACCOUNTS.get(fingerprint)
    quota_headers = None
    if cached and cached[1] > time.monotonic():
        account_id = cached[0]
        _TOKEN_ACCOUNTS.move_to_end(fingerprint)
    else:
        account_id = None
        try:
            await identity_bucket.acquire()
            async with get_github_request_semaphore():
                response = await client.get(
                    "https://api.github.com/user",
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
                    timeout=10.0,
                )
            if response.status_code == 200:
                value = response.json().get("id")
                if type(value) is int and value > 0:
                    account_id = value
                    quota_headers = response.headers
        except (httpx.HTTPError, ValueError, AttributeError):
            # Account verification is an optimization. Let GitHub return the
            # real error for the scan request if verification is unavailable.
            pass
        ttl = _IDENTITY_TTL_SECONDS if account_id is not None else _FAILED_IDENTITY_TTL_SECONDS
        _remember(_TOKEN_ACCOUNTS, fingerprint, (account_id, time.monotonic() + ttl))

    if account_id is None:
        return None
    account = _ACCOUNTS.get(account_id)
    if account is None:
        account = GitHubAccount(
            api=TokenBucket(settings.personal_github_burst, settings.personal_github_rps),
            search=TokenBucket(max(1, settings.github_search_burst), max(0.001, settings.github_search_rps)),
        )
    if quota_headers is not None:
        account.observe("core", quota_headers)
    _remember(_ACCOUNTS, account_id, account)
    return account


def get_github_search_bucket() -> TokenBucket:
    """Shared GitHub Search quota for the server token and plain HTTP clients."""
    global _SHARED_SEARCH_BUCKET, _SHARED_SEARCH_CONFIG
    config = (max(0.001, settings.github_search_rps), max(1, settings.github_search_burst))
    if _SHARED_SEARCH_BUCKET is None or _SHARED_SEARCH_CONFIG != config:
        _SHARED_SEARCH_BUCKET = TokenBucket(config[1], config[0])
        _SHARED_SEARCH_CONFIG = config
    return _SHARED_SEARCH_BUCKET
