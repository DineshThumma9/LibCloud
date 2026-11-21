from unittest.mock import AsyncMock, MagicMock
import httpx
import pytest

from app.config import settings
from app.processor import ImageProcessor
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
