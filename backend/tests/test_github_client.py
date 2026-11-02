from unittest.mock import MagicMock

import httpx
import pytest

from app.client import GraphGithubClient
from app.services.icons import ImageResolver
from app.services.ratelimit import RateLimitedClient


def make_client(handler):
    return RateLimitedClient(
        transport=httpx.MockTransport(handler),
        limits={"api.github.com": (1000.0, 1000)},
        default_limit=(1000.0, 1000),
        max_retries=0,
        backoff_base=0.0,
        backoff_max=0.0,
    )


class TestGraphGithubClientAuth:
    @pytest.mark.anyio
    async def test_falls_back_to_env_token(self, monkeypatch):
        monkeypatch.setenv("GITHUB_TOKEN", "env-token")
        seen = {}

        def handler(request):
            seen["authorization"] = request.headers.get("authorization")
            return httpx.Response(200, json={"data": {"ok": True}})

        client = make_client(handler)
        ghc = GraphGithubClient(token=None, client=client)
        try:
            assert ghc.token == "env-token"
            data = await ghc.execute({"query": "{viewer{login}}"})
        finally:
            await client.aclose()

        assert data == {"ok": True}
        assert seen["authorization"] == "Bearer env-token"

    @pytest.mark.anyio
    async def test_shared_client_is_not_closed(self, monkeypatch):
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
        calls = []

        def handler(request):
            calls.append(request.url.path)
            return httpx.Response(200, json={"data": {}})

        client = make_client(handler)
        ghc = GraphGithubClient(token="explicit-token", client=client)
        await ghc.close()
        try:
            response = await client.get("https://api.github.com/rate_limit")
        finally:
            await client.aclose()

        assert response.status_code == 200
        assert calls == ["/rate_limit"]


class TestImageResolverGithubSharing:
    def test_resolver_shares_one_client_and_token(self, monkeypatch):
        monkeypatch.setenv("GITHUB_TOKEN", "env-token")
        cache = MagicMock()
        cache.catalog_store = None

        resolver = ImageResolver(github_token=None, cache=cache)
        try:
            assert resolver.github_token == "env-token"
            assert resolver.ghc.token == "env-token"
            assert resolver.ghc.client is resolver.client
            assert resolver.github.ghc is resolver.ghc
            assert resolver.github.github_token == "env-token"
        finally:
            import asyncio

            asyncio.run(resolver.aclose())

    @pytest.mark.anyio
    async def test_resolver_shares_client_when_token_is_explicit(self):
        cache = MagicMock()
        cache.catalog_store = None

        resolver = ImageResolver(github_token="explicit-token", cache=cache)
        try:
            assert resolver.ghc.client is resolver.client
            assert resolver.ghc.token == "explicit-token"
        finally:
            await resolver.aclose()
