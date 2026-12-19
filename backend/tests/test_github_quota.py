from collections import OrderedDict
import time

import httpx
import pytest

from app.config import settings
from app.services import github_quota
from app.services.bucket import TokenBucket
from app.services.ratelimit import RateLimitedClient


@pytest.fixture(autouse=True)
def isolated_accounts(monkeypatch):
    monkeypatch.setattr(github_quota, "_TOKEN_ACCOUNTS", OrderedDict())
    monkeypatch.setattr(github_quota, "_ACCOUNTS", OrderedDict())
    monkeypatch.setattr(github_quota, "_GITHUB_REQUEST_SEMAPHORE", None)
    monkeypatch.setenv("GITHUB_TOKEN", "shared-token")


def client_for(token, handler, buckets):
    return RateLimitedClient(
        github_token=token,
        transport=httpx.MockTransport(handler),
        buckets=buckets,
        limits={"api.github.com": (2, 5)},
        max_retries=0,
    )


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def quota_headers(remaining, resource="core"):
    return {
        "X-RateLimit-Remaining": str(remaining),
        "X-RateLimit-Limit": "30" if resource == "search" else "5000",
        "X-RateLimit-Reset": str(int(time.time()) + 3600),
    }


@pytest.mark.anyio
async def test_same_account_shares_quota_and_other_accounts_are_independent():
    owners = {"pat-a": 1, "oauth-a": 1, "pat-b": 2}
    calls = []

    def handler(request):
        token = request.headers["Authorization"].split()[1]
        calls.append((token, request.url.path))
        if request.url.path == "/user":
            return httpx.Response(200, json={"id": owners[token]})
        if token == "pat-a" and request.url.path == "/repos/a/b":
            return httpx.Response(200, headers=quota_headers(0), json={})
        return httpx.Response(200, json={})

    buckets = {}
    async with (
        client_for("pat-a", handler, buckets) as first,
        client_for("oauth-a", handler, buckets) as second,
        client_for("pat-b", handler, buckets) as other,
    ):
        assert (await first.get("https://api.github.com/repos/a/b", headers=auth("pat-a"))).status_code == 200
        blocked = await second.get("https://api.github.com/repos/a/b", headers=auth("oauth-a"))
        assert blocked.status_code == 429
        assert ("oauth-a", "/repos/a/b") not in calls
        assert (await other.get("https://api.github.com/repos/a/b", headers=auth("pat-b"))).status_code == 200

        # Core REST exhaustion must not consume the GraphQL or search quota.
        assert (await second.post("https://api.github.com/graphql", headers=auth("oauth-a"))).status_code == 200
        assert (await second.get("https://api.github.com/search/repositories", headers=auth("oauth-a"))).status_code == 200
        assert first._github_account is second._github_account
        assert first._github_account is not other._github_account
        assert first._github_account.api.fill_rate == settings.personal_github_rps
        assert first._github_account.search.fill_rate == settings.github_search_rps

    assert "pat-a" not in github_quota._TOKEN_ACCOUNTS
    assert "oauth-a" not in github_quota._TOKEN_ACCOUNTS


@pytest.mark.anyio
async def test_shared_token_and_unverified_personal_token_use_shared_bucket():
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/user":
            return httpx.Response(401)
        return httpx.Response(200)

    buckets = {}
    async with (
        client_for("shared-token", handler, buckets) as shared,
        client_for("invalid-token", handler, buckets) as invalid,
    ):
        await shared.get("https://api.github.com/repos/a/b", headers=auth("shared-token"))
        assert calls == ["/repos/a/b"]
        await invalid.get("https://api.github.com/repos/a/b", headers=auth("invalid-token"))
        assert invalid._github_account is None
        assert buckets["api.github.com"].fill_rate == 2
        assert calls.count("/user") == 1


@pytest.mark.anyio
async def test_low_quota_paces_and_resets_without_affecting_search():
    account = github_quota.GitHubAccount(TokenBucket(10, 4), TokenBucket(3, 0.4))
    account.observe("core", httpx.Headers(quota_headers(50)))
    await account.acquire("core")
    assert account.quotas["core"].pace.fill_rate < account.api.fill_rate
    assert account.search.fill_rate == 0.4
    # A stale response cannot restore a spent budget within the same window.
    account.observe("core", httpx.Headers(quota_headers(0)))
    account.observe("core", httpx.Headers(quota_headers(50)))
    assert account.blocked_response("core", "GET", "https://api.github.com/repos/a/b") is not None
    account.quotas["core"].reset_at = time.time() - 1
    assert account.blocked_response("core", "GET", "https://api.github.com/repos/a/b") is None


@pytest.mark.anyio
async def test_secondary_cooldown_is_account_local_and_applies_to_streams():
    calls = []

    def handler(request):
        token = request.headers["Authorization"].split()[1]
        calls.append((token, request.url.path))
        if request.url.path == "/user":
            return httpx.Response(200, json={"id": 1 if token == "pat-a" else 2})
        if token == "pat-a":
            return httpx.Response(403, headers={"Retry-After": "120"}, json={"message": "secondary rate limit"})
        return httpx.Response(200, content=b"archive")

    buckets = {}
    async with (
        client_for("pat-a", handler, buckets) as first,
        client_for("pat-b", handler, buckets) as other,
    ):
        assert (await first.get("https://api.github.com/repos/a/b", headers=auth("pat-a"))).status_code == 403
        async with first.stream("GET", "https://api.github.com/repos/a/b/tarball", headers=auth("pat-a")) as blocked:
            assert blocked.status_code == 429
        async with other.stream("GET", "https://api.github.com/repos/a/b/tarball", headers=auth("pat-b")) as ok:
            assert ok.status_code == 200
        assert ("pat-a", "/repos/a/b/tarball") not in calls


def test_personal_worker_pools_are_separate_and_bounded(monkeypatch):
    from app.services import icons, scanning

    monkeypatch.setattr(scanning, "_SCAN_SEMAPHORE", None)
    monkeypatch.setattr(scanning, "_PERSONAL_SCAN_SEMAPHORE", None)
    monkeypatch.setattr(icons, "_ICON_RESOLVE_SEMAPHORE", None)
    monkeypatch.setattr(icons, "_PERSONAL_ICON_RESOLVE_SEMAPHORE", None)
    assert scanning.get_scan_semaphore(True) is scanning.get_scan_semaphore(True)
    assert scanning.get_scan_semaphore(True) is not scanning.get_scan_semaphore()
    assert scanning.get_scan_semaphore(True)._value == settings.personal_max_concurrent_repo_scans
    assert icons.get_icon_resolve_semaphore(True) is not icons.get_icon_resolve_semaphore()
    assert icons.get_icon_resolve_semaphore(True)._value == settings.personal_max_concurrent_icon_resolves
