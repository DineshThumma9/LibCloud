from unittest.mock import AsyncMock, MagicMock
import httpx
import pytest

from app.imaging import ImageProcessor
from app.services.icons import ImageResolver
from app.sources.iconlib import IconLib
from app.storage.catalog import CatalogStore


SVG_SAMPLE = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="40"/></svg>'


class MockResponse:
    def __init__(self, content=b"", status_code=200, url="https://example.com/icon.svg"):
        self.content = content
        self.status_code = status_code
        self.url = httpx.URL(url)
        self.headers = {"content-type": "image/svg+xml"}


class TestCatalogStoreIconLibIntegration:
    @pytest.mark.anyio
    async def test_iconlib_uses_catalog_store_verified_urls(self, monkeypatch):
        mock_catalog = MagicMock(spec=CatalogStore)
        mock_catalog.find_by_alias = AsyncMock(return_value={
            "_id": "react",
            "canonical_name": "React",
            "aliases": ["react", "reactjs"],
            "sources": [
                {"provider": "devicon", "url": "https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/react/react-original.svg"},
                {"provider": "simpleicons", "url": "https://cdn.simpleicons.org/react"},
            ],
            "variants": {
                "light": {"sources": ["https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/react/react-original.svg"]},
                "dark": {"sources": ["https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/react/react-original.svg"]},
            },
        })

        requested_urls = []

        async def mock_get(client, url, *args, **kwargs):
            requested_urls.append(str(url))
            return MockResponse(content=SVG_SAMPLE, status_code=200, url=str(url))

        async with httpx.AsyncClient() as client:
            monkeypatch.setattr(client, "get", lambda *a, **kw: mock_get(client, *a, **kw))
            proc = ImageProcessor()
            iconlib = IconLib(client, proc, catalog_store=mock_catalog)

            res = await iconlib.resolve("react")
            assert res is not None
            icon_uri, method, source_url = res
            assert method == "cdn_catalog"
            assert source_url == "https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/react/react-original.svg"
            assert icon_uri.startswith("data:image/svg+xml;base64,")
            mock_catalog.find_by_alias.assert_awaited_once_with("react")
            # Only 1 verified URL was fetched, 0 speculative URLs!
            assert len(requested_urls) == 1
            assert requested_urls[0] == "https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/react/react-original.svg"

    @pytest.mark.anyio
    async def test_unseeded_catalog_falls_through_to_cdn_candidates(self, monkeypatch):
        mock_catalog = MagicMock(spec=CatalogStore)
        mock_catalog.find_by_alias = AsyncMock(return_value=None)

        requested_urls = []

        async def mock_get(client, url, *args, **kwargs):
            url_str = str(url)
            requested_urls.append(url_str)
            if "simpleicons.org/redis" in url_str:
                return MockResponse(content=SVG_SAMPLE, status_code=200, url=url_str)
            return MockResponse(status_code=404)

        async with httpx.AsyncClient() as client:
            monkeypatch.setattr(client, "get", lambda *a, **kw: mock_get(client, *a, **kw))
            proc = ImageProcessor()
            iconlib = IconLib(client, proc, catalog_store=mock_catalog)

            res = await iconlib.resolve("redis")
            assert res is not None
            icon_uri, method, source_url = res
            assert method == "cdn_catalog"
            assert "redis" in source_url
            mock_catalog.find_by_alias.assert_awaited_once_with("redis")
            assert len(requested_urls) > 0


    @pytest.mark.anyio
    async def test_unknown_slug_falls_through_to_candidates_and_returns_none_if_unfound(self, monkeypatch):
        mock_catalog = MagicMock(spec=CatalogStore)
        mock_catalog.find_by_alias = AsyncMock(return_value=None)

        requested_urls = []

        async def mock_get(client, url, *args, **kwargs):
            requested_urls.append(str(url))
            return MockResponse(status_code=404)

        async with httpx.AsyncClient() as client:
            monkeypatch.setattr(client, "get", lambda *a, **kw: mock_get(client, *a, **kw))
            proc = ImageProcessor()
            iconlib = IconLib(client, proc, catalog_store=mock_catalog)

            res = await iconlib.resolve("tailwindcss")
            assert res is None
            mock_catalog.find_by_alias.assert_awaited_once_with("tailwindcss")
            # Probes verified CDN candidate URLs on catalog miss
            assert len(requested_urls) > 0

    @pytest.mark.anyio
    async def test_theme_variant_priority(self, monkeypatch):
        mock_catalog = MagicMock(spec=CatalogStore)
        mock_catalog.find_by_alias = AsyncMock(return_value={
            "_id": "github",
            "canonical_name": "GitHub",
            "aliases": ["github"],
            "sources": [
                {"provider": "simpleicons", "url": "https://cdn.simpleicons.org/github/181717"},
            ],
            "variants": {
                "light": {"sources": ["https://cdn.simpleicons.org/github/181717"]},
                "dark": {"sources": ["https://cdn.simpleicons.org/github/white"]},
            },
        })

        requested_urls = []

        async def mock_get(client, url, *args, **kwargs):
            requested_urls.append(str(url))
            return MockResponse(content=SVG_SAMPLE, status_code=200, url=str(url))

        async with httpx.AsyncClient() as client:
            monkeypatch.setattr(client, "get", lambda *a, **kw: mock_get(client, *a, **kw))
            proc = ImageProcessor()
            iconlib = IconLib(client, proc, catalog_store=mock_catalog)

            # Query with theme="dark"
            res = await iconlib.resolve("github", theme="dark")
            assert res is not None
            _, _, source_url = res
            assert source_url == "https://cdn.simpleicons.org/github/white"
            assert requested_urls == ["https://cdn.simpleicons.org/github/white"]

    @pytest.mark.anyio
    async def test_legacy_fallback_when_catalog_store_is_none(self, monkeypatch):
        requested_urls = []

        async def mock_get(client, url, *args, **kwargs):
            url_str = str(url)
            requested_urls.append(url_str)
            if "simpleicons.org/redis" in url_str:
                return MockResponse(content=SVG_SAMPLE, status_code=200, url=url_str)
            return MockResponse(status_code=404)

        async with httpx.AsyncClient() as client:
            monkeypatch.setattr(client, "get", lambda *a, **kw: mock_get(client, *a, **kw))
            proc = ImageProcessor()
            # No catalog store passed
            iconlib = IconLib(client, proc, catalog_store=None)

            res = await iconlib.resolve("redis")
            assert res is not None
            icon_uri, method, source_url = res
            assert method == "cdn_catalog"
            assert "redis" in source_url
            # Probed candidate URLs until match
            assert len(requested_urls) > 0


class TestImageResolverCatalogWiring:
    @pytest.mark.anyio
    async def test_resolver_wires_catalog_store_and_falls_through_on_miss(self, monkeypatch):
        mock_catalog = MagicMock(spec=CatalogStore)
        mock_catalog.find_by_alias = AsyncMock(side_effect=lambda alias: {
            "_id": alias,
            "canonical_name": alias.title(),
            "aliases": [alias],
            "sources": [{"provider": "devicon", "url": f"https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/{alias}/{alias}-original.svg"}],
            "variants": {"light": {"sources": []}, "dark": {"sources": []}},
        } if alias == "docker" else None)

        mock_cache = MagicMock()
        mock_cache.catalog_store = mock_catalog
        mock_cache.get_icon_entry = AsyncMock(return_value=None)
        mock_cache.get_icon = AsyncMock(return_value=None)
        mock_cache.save_icon = AsyncMock()

        cdn_requests = []

        async def mock_get(client, url, *args, **kwargs):
            url_str = str(url)
            cdn_requests.append(url_str)
            if "docker" in url_str:
                return MockResponse(content=SVG_SAMPLE, status_code=200, url=url_str)
            return MockResponse(status_code=404)

        resolver = ImageResolver(github_token=None, cache=mock_cache)
        resolver.db_cache.resolve = AsyncMock(return_value=None)
        resolver.resolve_package = AsyncMock(return_value=None)

        monkeypatch.setattr(resolver.client, "get", lambda *a, **kw: mock_get(resolver.client, *a, **kw))

        try:
            packages = {
                "docker": 5,
                "tailwindcss": 1,
                "prisma": 1,
            }
            results = await resolver.resolve(packages, export_csv=False)
            resolved_names = [r[0] for r in results]

            assert "Docker" in resolved_names or "docker" in resolved_names
            # docker made 1 verified CDN request
            assert len([u for u in cdn_requests if "docker" in u]) == 1
            # tailwindcss and prisma were not in catalog, so they fall through to CDN candidates
            assert len([u for u in cdn_requests if "tailwindcss" in u or "prisma" in u]) > 0
        finally:
            await resolver.aclose()
