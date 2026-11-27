from unittest.mock import AsyncMock, MagicMock
import httpx
import pytest

from app.config import settings
from app.imaging import ImageProcessor
from app.services.icons import ImageResolver
from app.sources.registry import RegistryStrategy


class TestActionsFallback:
    @pytest.mark.anyio
    async def test_action_owner_avatar_fallback(self):
        resolver = ImageResolver(github_token=None)
        resolver.db_cache.resolve = AsyncMock(return_value=None)
        resolver.github.resolve = AsyncMock(return_value=None)
        avatar = ("data:image/png;base64,AAA", "github_org_avatar", "https://github.com/foundry-rs.png")
        resolver.github.resolve_avatar = AsyncMock(return_value=avatar)
        try:
            res = await resolver.resolve_package(
                "foundry-rs/foundry-toolchain@v1", "actions", "foundry-rs/foundry-toolchain"
            )
        finally:
            await resolver.aclose()

        assert res == avatar
        resolver.github.resolve.assert_awaited_once_with(
            "foundry-rs", "foundry-toolchain", "foundry-rs/foundry-toolchain@v1"
        )
        resolver.github.resolve_avatar.assert_awaited_once_with(
            "foundry-rs", "foundry-rs/foundry-toolchain@v1"
        )


class TestGoFallback:
    @pytest.mark.anyio
    async def test_go_module_owner_avatar_fallback(self):
        resolver = ImageResolver(github_token=None)
        resolver.db_cache.resolve = AsyncMock(return_value=None)
        resolver.github.resolve = AsyncMock(return_value=None)
        avatar = ("data:image/png;base64,GORILLA", "github_org_avatar", "https://github.com/gorilla.png")
        resolver.github.resolve_avatar = AsyncMock(return_value=avatar)
        try:
            res = await resolver.resolve_package(
                "github.com/gorilla/csrf", "go", "Gorilla"
            )
        finally:
            await resolver.aclose()

        assert res == avatar
        resolver.github.resolve.assert_awaited_once_with(
            "gorilla", "csrf", "github.com/gorilla/csrf"
        )
        resolver.github.resolve_avatar.assert_awaited_once_with(
            "gorilla", "github.com/gorilla/csrf"
        )


class TestRegistryHeaders:
    @pytest.mark.anyio
    async def test_crates_io_contact_user_agent_passed(self):
        seen_headers = {}

        class DummyClient:
            async def get(self, url, headers=None, follow_redirects=True):
                nonlocal seen_headers
                seen_headers = headers or {}
                return httpx.Response(404)

        strategy = RegistryStrategy(DummyClient(), ImageProcessor())
        await strategy.get_links("tiny_http", "rust")

        assert "User-Agent" in seen_headers
        assert "dineshthumma15@gmail.com" in seen_headers["User-Agent"]
        assert "DineshThumma9/LibCloud" in seen_headers["User-Agent"]
        assert seen_headers.get("Accept") == "application/json"

    @pytest.mark.anyio
    async def test_image_resolver_default_user_agent(self):
        resolver = ImageResolver(github_token=None)
        try:
            raw_ua = resolver.client._client.headers.get("user-agent", "")
            assert "dineshthumma15@gmail.com" in raw_ua
            assert "DineshThumma9/LibCloud" in raw_ua
        finally:
            await resolver.aclose()



def test_icon_resolve_semaphore_is_shared():
    from app.services.icons import get_icon_resolve_semaphore
    sem1 = get_icon_resolve_semaphore()
    sem2 = get_icon_resolve_semaphore()
    assert sem1 is sem2


@pytest.mark.anyio
async def test_resolve_skips_cross_language_all_norm_remap_when_origin_set():
    from app.models import PKGInfo

    resolver = ImageResolver(github_token=None)
    resolver.db_cache.resolve = AsyncMock(return_value=None)
    seen_slugs = []

    async def fake_iconlib(slug, theme=None):
        seen_slugs.append(slug)
        return ("data:image/svg+xml;base64,MCP", "cdn_catalog", "https://cdn.simpleicons.org/modelcontextprotocol")

    resolver.iconlib.resolve = fake_iconlib
    try:
        items = await resolver.resolve(
            {"MCP": PKGInfo(count=2, dep_origin="ts", raw_names={"@modelcontextprotocol/sdk"})},
            export_csv=False,
        )
    finally:
        await resolver.aclose()

    assert seen_slugs == ["modelcontextprotocol"]
    assert len(items) == 1
    assert items[0][0] == "MCP"


@pytest.mark.anyio
async def test_resolve_groups_by_canonical_name_and_miss_cache_by_slug():
    from app.models import PKGInfo
    from tests.helpers import RecordingJobManager

    jm = RecordingJobManager()
    resolver = ImageResolver(github_token=None, job_manager=jm)
    resolver.db_cache.resolve = AsyncMock(return_value=None)
    resolver.resolve_package = AsyncMock(return_value=None)

    async def fake_iconlib(slug, theme=None):
        if slug == "python":
            return ("data:image/svg+xml;base64,PY", "cdn_catalog", "https://cdn.simpleicons.org/python")
        return None

    resolver.iconlib.resolve = fake_iconlib
    try:
        await resolver.resolve(
            {
                "Black": PKGInfo(count=2, dep_origin="py", raw_names={"black"}),
                "Beautiful Soup": PKGInfo(count=3, dep_origin="py", raw_names={"beautifulsoup4"}),
                "MissingA": PKGInfo(count=1, dep_origin="py", raw_names={"shared-raw"}),
                "MissingB": PKGInfo(count=1, dep_origin="py", raw_names={"shared-raw"}),
            },
            export_csv=False,
        )
    finally:
        await resolver.aclose()

    resolved_names = {d["name"] for t, d in jm.events if t == "icon.resolved"}
    failed_names = {d["name"] for t, d in jm.events if t == "icon.failed"}
    assert resolved_names == {"Black", "Beautiful Soup"}
    assert failed_names == {"MissingA", "MissingB"}
    assert {f["norm_name"] for f in resolver.failed_icons} == {"MissingA", "MissingB"}
    assert "shared-raw" not in resolver._miss_cache
    assert resolver._miss_cache == {"missinga", "missingb"}
