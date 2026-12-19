from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from app.client import GraphGithubClient
from app.imaging import ImageProcessor
from app.models import ProjectLinks
from app.services.icons import ImageResolver
from app.services.ratelimit import RateLimitedClient
from app.sources.github import HeuristicStrategy, _topic_name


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


class TestGithubRepoRedirects:
    @pytest.mark.anyio
    async def test_fetch_logo_candidates_follows_301_repository_id_redirect(self):
        svg_bytes = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="24"/></svg>'
        seen_urls = []

        def handler(request):
            url = str(request.url)
            seen_urls.append(url)
            if url == "https://api.github.com/repos/Kerollmops/heed/git/trees/HEAD?recursive=1":
                return httpx.Response(
                    301,
                    headers={"Location": "https://api.github.com/repositories/212857695/git/trees/HEAD?recursive=1"},
                )
            if url == "https://api.github.com/repositories/212857695/git/trees/HEAD?recursive=1":
                return httpx.Response(
                    200,
                    json={"tree": [{"type": "blob", "path": "assets/heed-logo.svg"}]},
                )
            if url == "https://api.github.com/repositories/212857695":
                return httpx.Response(200, json={"full_name": "meilisearch/heed"})
            if url == "https://raw.githubusercontent.com/meilisearch/heed/HEAD/assets/heed-logo.svg":
                return httpx.Response(200, content=svg_bytes, headers={"content-type": "image/svg+xml"})
            return httpx.Response(404)

        client = make_client(handler)
        strategy = HeuristicStrategy(client, ImageProcessor(), github_token=None)
        try:
            res = await strategy.fetch_logo_candidates("Kerollmops", "heed")
        finally:
            await client.aclose()

        assert res is not None
        icon_uri, raw_url = res
        assert icon_uri.startswith("data:image/svg+xml;base64,")
        assert raw_url == "https://raw.githubusercontent.com/meilisearch/heed/HEAD/assets/heed-logo.svg"
        assert strategy.canonical_owner("Kerollmops", "heed") == "meilisearch"
        assert "https://api.github.com/repositories/212857695/git/trees/HEAD?recursive=1" in seen_urls

    @pytest.mark.anyio
    async def test_redirected_repo_uses_new_owner_for_avatar_fallback(self):
        def handler(request):
            url = str(request.url)
            if url == "https://api.github.com/repos/pvh/automerge-repo/git/trees/HEAD?recursive=1":
                return httpx.Response(
                    301,
                    headers={"Location": "https://api.github.com/repositories/999/git/trees/HEAD?recursive=1"},
                )
            if url == "https://api.github.com/repositories/999/git/trees/HEAD?recursive=1":
                return httpx.Response(200, json={"tree": []})
            if url == "https://api.github.com/repositories/999":
                return httpx.Response(200, json={"full_name": "automerge/automerge-repo"})
            return httpx.Response(404)

        client = make_client(handler)
        resolver = ImageResolver(github_token=None, client=client)
        resolver.db_cache.resolve = AsyncMock(return_value=None)
        resolver.registry.get_links = AsyncMock(
            return_value=ProjectLinks(github_owner="pvh", github_repo="automerge-repo")
        )
        resolver.github.resolve_topics = AsyncMock(return_value=None)
        resolver.github.resolve_graphql = AsyncMock(return_value=None)
        avatar = ("data:image/png;base64,AUTOMERGE", "github_org_avatar", "https://github.com/automerge.png")
        resolver.github.resolve_avatar = AsyncMock(return_value=avatar)
        try:
            res = await resolver.resolve_package("automerge-repo", "ts", "automerge-repo")
        finally:
            await resolver.aclose()
            await client.aclose()

        assert res == avatar
        resolver.github.resolve_avatar.assert_awaited_once_with("automerge", "automerge-repo")

    @pytest.mark.anyio
    async def test_graphql_name_with_owner_updates_canonical_repo(self):
        client = make_client(lambda request: httpx.Response(404))
        strategy = HeuristicStrategy(client, ImageProcessor(), github_token=None)
        strategy.ghc.execute = AsyncMock(
            return_value={"repository": {"nameWithOwner": "meilisearch/heed", "homepageUrl": None}}
        )
        try:
            res = await strategy.resolve_graphql("Kerollmops", "heed", "heed")
        finally:
            await client.aclose()

        assert res is None
        assert strategy.canonical_repo("Kerollmops", "heed") == ("meilisearch", "heed")


class TestGraphGithubClientErrors:
    @pytest.mark.anyio
    async def test_execute_raises_on_http_401_403_502_and_transport_error(self):
        from app.client import GitHubAPIError

        for status, expected_msg in (
            (401, "Invalid or expired GitHub token."),
            (403, "GitHub API access forbidden."),
            (429, "GitHub API rate limit exceeded."),
            (502, "GitHub API error (HTTP 502)."),
        ):
            client = make_client(lambda req, s=status: httpx.Response(s, json={"message": "err"}))
            ghc = GraphGithubClient(token="tok", client=client)
            try:
                with pytest.raises(GitHubAPIError) as exc_info:
                    await ghc.execute({"query": "{viewer{login}}"})
                assert exc_info.value.status_code == status
                assert expected_msg in str(exc_info.value)
            finally:
                await client.aclose()

        def raise_transport(req):
            raise httpx.ConnectError("network down", request=req)

        client = make_client(raise_transport)
        ghc = GraphGithubClient(token="tok", client=client)
        try:
            with pytest.raises(GitHubAPIError, match="GitHub API request failed"):
                await ghc.execute({"query": "{viewer{login}}"})
        finally:
            await client.aclose()

    @pytest.mark.anyio
    async def test_execute_keeps_not_found_null_user_as_dict(self):
        client = make_client(
            lambda req: httpx.Response(
                200,
                json={"data": {"user": None}, "errors": [{"type": "NOT_FOUND", "message": "Could not resolve"}]},
            )
        )
        ghc = GraphGithubClient(token="tok", client=client)
        try:
            data = await ghc.execute({"query": "{user(login:\"nope\"){login}}"})
        finally:
            await client.aclose()

        assert data == {"user": None}


@pytest.mark.anyio
@pytest.mark.parametrize("response", [
    httpx.Response(403, headers={"X-RateLimit-Remaining": "0"}),
    httpx.Response(403, json={"message": "You have exceeded a secondary rate limit."}),
    httpx.Response(429),
    httpx.Response(200, json={"data": {"user": None}, "errors": [{"type": "RATE_LIMITED", "message": "API quota exhausted"}]}),
])
async def test_github_rate_limit_error_including_graphql_partial_data(response):
    from app.client import GitHubRateLimitError

    async with make_client(lambda req: response) as client:
        github = GraphGithubClient(token="token", client=client)
        with pytest.raises(GitHubRateLimitError):
            await github.execute({"query": "{viewer{login}}"})
        assert github.rate_limited


@pytest.mark.anyio
async def test_insufficient_scopes_are_detected_in_partial_graphql_response():
    from app.client import GitHubInsufficientScopesError

    async with make_client(lambda req: httpx.Response(200, json={
        "data": {"repository": {"dependencyGraphManifests": None}},
        "errors": [
            {"type": "INSUFFICIENT_SCOPES", "message": "The filename field requires public_repo"}
        ],
    })) as client:
        github = GraphGithubClient(token="token", client=client)
        with pytest.raises(GitHubInsufficientScopesError):
            await github.execute({"query": "{repository{dependencyGraphManifests{nodes{filename}}}}"})
