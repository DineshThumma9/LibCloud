from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from app.client import GraphGithubClient
from app.services.icons import ImageResolver
from app.services.ratelimit import RateLimitedClient
from app.sources.github import _topic_name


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


class TestTopicName:
    def test_go_module_uses_repository_name(self):
        assert _topic_name("github.com/gorilla/csrf", "csrf") == "csrf"
        assert _topic_name("github.com/aws/aws-sdk-go-v2/config", "aws-sdk-go-v2") == "aws-sdk-go-v2"

    def test_version_suffix_is_stripped(self):
        assert _topic_name("github.com/example/repo/v2", "repo") == "repo"
        assert _topic_name("", "repo/v3") == "repo"

    def test_actions_and_scopes_use_bare_name(self):
        assert _topic_name("actions/checkout@v4", "checkout") == "checkout"
        assert _topic_name("@testing-library/react", "react-testing-library") == "react-testing-library"

    def test_bare_package_stays_a_topic(self):
        assert _topic_name("react-dom", "react") == "react-dom"

    @pytest.mark.anyio
    async def test_resolve_topics_gets_bare_go_name(self):
        resolver = ImageResolver(github_token=None)
        resolver.github.resolve_topics = AsyncMock(return_value=("icon", "github_topic", "url"))
        try:
            result = await resolver.github.resolve(
                "gorilla", "csrf", "github.com/gorilla/csrf"
            )
        finally:
            await resolver.aclose()

        assert result == ("icon", "github_topic", "url")
        resolver.github.resolve_topics.assert_awaited_once_with("csrf")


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
