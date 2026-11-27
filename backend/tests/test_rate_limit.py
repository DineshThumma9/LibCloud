import time
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pytest

from app.config import _coerce_rate_limits
from app.services.bucket import TokenBucket
from app.services.ratelimit import RateLimitedClient, parse_retry_after


def make_client(handler, **overrides):
    options = dict(
        transport=httpx.MockTransport(handler),
        limits={"example.com": (1000.0, 1000)},
        default_limit=(1000.0, 1000),
        max_retries=2,
        backoff_base=0.0,
        backoff_max=0.0,
    )
    options.update(overrides)
    return RateLimitedClient(**options)


class TestRetryAfterParsing:
    def test_seconds(self):
        assert parse_retry_after("2") == 2.0
        assert parse_retry_after(" 1.5 ") == 1.5

    def test_http_date(self):
        retry_at = datetime.now(timezone.utc) + timedelta(seconds=60)
        delay = parse_retry_after(format_datetime(retry_at, usegmt=True))
        assert delay is not None
        assert 55 <= delay <= 60

    def test_invalid_and_missing(self):
        assert parse_retry_after(None) is None
        assert parse_retry_after("") is None
        assert parse_retry_after("not-a-date") is None


class TestRateLimitedRequest:
    @pytest.mark.anyio
    async def test_retries_429_then_returns_success(self):
        calls = []

        def handler(request):
            calls.append(request.method)
            if len(calls) == 1:
                return httpx.Response(429, headers={"Retry-After": "0"})
            return httpx.Response(200, text="ok")

        client = make_client(handler)
        try:
            response = await client.get("https://example.com/data")
        finally:
            await client.aclose()

        assert response.status_code == 200
        assert response.text == "ok"
        assert calls == ["GET", "GET"]

    @pytest.mark.anyio
    async def test_returns_last_response_after_retry_exhaustion(self):
        calls = []

        def handler(request):
            calls.append(request.method)
            return httpx.Response(429, headers={"Retry-After": "0"})

        client = make_client(handler, max_retries=2)
        try:
            response = await client.get("https://example.com/data")
        finally:
            await client.aclose()

        assert response.status_code == 429
        assert len(calls) == 3

    @pytest.mark.anyio
    async def test_post_method_and_body_are_preserved(self):
        seen = []

        def handler(request):
            seen.append((request.method, request.content))
            return httpx.Response(200)

        client = make_client(handler)
        try:
            await client.post("https://example.com/graphql", json={"query": "{ viewer { login } }"})
        finally:
            await client.aclose()

        assert seen[0][0] == "POST"
        assert b"query" in seen[0][1]

    @pytest.mark.anyio
    async def test_404_is_not_retried(self):
        calls = []

        def handler(request):
            calls.append(request.method)
            return httpx.Response(404)

        client = make_client(handler)
        try:
            response = await client.get("https://example.com/missing")
        finally:
            await client.aclose()

        assert response.status_code == 404
        assert len(calls) == 1

    @pytest.mark.anyio
    async def test_5xx_is_retried(self):
        calls = []

        def handler(request):
            calls.append(request.method)
            return httpx.Response(503) if len(calls) == 1 else httpx.Response(200)

        client = make_client(handler)
        try:
            response = await client.get("https://example.com/flaky")
        finally:
            await client.aclose()

        assert response.status_code == 200
        assert len(calls) == 2

    @pytest.mark.anyio
    async def test_far_github_quota_reset_is_not_retried(self):
        calls = []

        def handler(request):
            calls.append(request.method)
            return httpx.Response(
                403,
                headers={
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(time.time() + 3600),
                },
            )

        client = make_client(handler, max_retries=2)
        try:
            response = await client.get("https://api.github.com/users/example")
        finally:
            await client.aclose()

        assert response.status_code == 403
        assert len(calls) == 1

    @pytest.mark.anyio
    async def test_far_retry_after_is_not_retried(self):
        calls = []

        def handler(request):
            calls.append(request.method)
            return httpx.Response(429, headers={"Retry-After": "262"})

        client = make_client(handler, max_retries=2, backoff_max=30.0)
        try:
            response = await client.get("https://api.iconify.design/logos/example")
        finally:
            await client.aclose()

        assert response.status_code == 429
        assert len(calls) == 1

    @pytest.mark.anyio
    async def test_each_host_gets_its_own_bucket(self):
        def handler(request):
            return httpx.Response(200)

        client = make_client(handler)
        try:
            await client.get("https://example.com/a")
            await client.get("https://other.test/b")
        finally:
            await client.aclose()

        assert set(client.buckets) == {"example.com", "other.test"}


class TestTokenBucket:
    def test_rejects_invalid_limits(self):
        with pytest.raises(ValueError):
            TokenBucket(capacity=0, fill_rate=1)
        with pytest.raises(ValueError):
            TokenBucket(capacity=1, fill_rate=0)

    @pytest.mark.anyio
    async def test_block_delays_next_acquire(self):
        bucket = TokenBucket(capacity=1, fill_rate=1000)
        bucket.block(0.1)

        started = time.monotonic()
        await bucket.acquire()
        elapsed = time.monotonic() - started

        assert elapsed >= 0.08


class TestRateLimitSettings:
    def test_json_pair_format(self):
        parsed = _coerce_rate_limits('{"Example.com": [2, 3]}')
        assert parsed == {"example.com": [2.0, 3]}

    def test_json_dict_format(self):
        parsed = _coerce_rate_limits('{"example.com": {"rate": 2, "burst": 3}}')
        assert parsed == {"example.com": [2.0, 3]}

    def test_invalid_values_raise(self):
        with pytest.raises(ValueError):
            _coerce_rate_limits("not json")
        with pytest.raises(ValueError):
            _coerce_rate_limits('{"example.com": [0, 1]}')


class TestSharedRateLimitBuckets:
    @pytest.mark.anyio
    async def test_bucket_map_is_bounded_lru(self, monkeypatch):
        client = make_client(lambda req: httpx.Response(200))
        monkeypatch.setattr(client, "MAX_BUCKETS", 2)
        try:
            await client.get("https://a.example.com/")
            await client.get("https://b.example.com/")
            await client.get("https://a.example.com/")  # touch a
            await client.get("https://c.example.com/")
            assert list(client.buckets.keys()) == ["a.example.com", "c.example.com"]
        finally:
            await client.aclose()

    @pytest.mark.anyio
    async def test_image_resolvers_share_rate_limit_buckets(self):
        from app.services.icons import ImageResolver

        r1 = ImageResolver(github_token=None)
        r2 = ImageResolver(github_token=None)
        try:
            assert r1.client.buckets is r2.client.buckets
        finally:
            await r1.aclose()
            await r2.aclose()
