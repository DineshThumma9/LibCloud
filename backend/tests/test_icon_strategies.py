from unittest.mock import AsyncMock

import httpx
import pytest

from app.imaging import ImageProcessor
from app.sources.favicon import FaviconStrategy
from app.sources.github import HeuristicStrategy
from tests.helpers import make_png


class TestFaviconStrategy:
    @pytest.mark.anyio
    async def test_bs4_favicon_strategy_extracts_brand_svg(self, monkeypatch):
        html_sample = """
        <html>
            <head>
                <link rel="icon" type="image/svg+xml" href="/brand-icon.svg">
            </head>
            <body>
                <a class="navbar-brand" href="/"><img src="/static/img/brand-logo.svg" alt="Brand Logo"></a>
            </body>
        </html>
        """
        svg_bytes = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="40"/></svg>'

        class MockResponse:
            def __init__(self, text="", content=b"", status_code=200, url="https://example.com/"):
                self.text = text
                self.content = content
                self.status_code = status_code
                self.url = httpx.URL(url)
                self.headers = {"content-type": "image/svg+xml" if content else "text/html"}

        async def mock_get(client, url, *args, **kwargs):
            url_str = str(url)
            if url_str in ("https://example.com/", "https://example.com"):
                return MockResponse(text=html_sample, status_code=200, url="https://example.com/")
            if "brand-logo.svg" in url_str:
                return MockResponse(content=svg_bytes, status_code=200, url=url_str)
            return MockResponse(status_code=404)

        async with httpx.AsyncClient() as client:
            monkeypatch.setattr(client, "get", lambda *a, **kw: mock_get(client, *a, **kw))
            proc = ImageProcessor()
            fav = FaviconStrategy(client, proc)
            res = await fav.resolve_domain("example.com", "example-pkg")
            assert res is not None
            icon_uri, method, source_url = res
            assert method == "homepage_favicon"
            assert "brand-logo.svg" in source_url
            assert icon_uri.startswith("data:image/svg+xml;base64,")

    @pytest.mark.anyio
    async def test_favicon_strategy_rejects_ip_addresses(self):
        recorded = []

        class RecordingClient:
            async def get(self, url, *args, **kwargs):
                recorded.append(str(url))
                return httpx.Response(200, text="<html></html>")

        fav = FaviconStrategy(RecordingClient(), ImageProcessor())
        for ip in (
            "127.0.0.1", "169.254.169.254", "0.0.0.0", "192.168.1.1", "10.0.0.1",
            "::1", "[::1]", "fe80::1", "[fe80::1]:8080", "2001:db8::1", "[::1]:8000",
            "2130706433", "0x7f000001"
        ):
            assert await fav.resolve_domain(ip) is None
        assert recorded == []

    @pytest.mark.anyio
    async def test_favicon_strategy_rejects_internal_hostnames(self):
        recorded = []

        class RecordingClient:
            async def get(self, url, *args, **kwargs):
                recorded.append(str(url))
                return httpx.Response(200, text="<html></html>")

        fav = FaviconStrategy(RecordingClient(), ImageProcessor())
        for host in ("localhost", "foo.localhost", "app.local", "service.internal", "db.lan", "metadata.google.internal"):
            assert await fav.resolve_domain(host) is None
        assert recorded == []

    @pytest.mark.anyio
    async def test_favicon_strategy_blocks_redirect_to_internal_ip(self, monkeypatch):
        class MockResponse:
            def __init__(self, status_code=302, location=""):
                self.status_code = status_code
                self.headers = {"location": location} if location else {}
                self.text = ""
                self.content = b""
                self.url = httpx.URL("https://example.com/")

        calls = []
        async def mock_get(client, url, *args, **kwargs):
            calls.append(str(url))
            if "example.com" in str(url):
                return MockResponse(status_code=302, location="http://169.254.169.254/latest/meta-data/")
            raise AssertionError(f"Redirect to internal IP was followed: {url}")

        async with httpx.AsyncClient() as client:
            monkeypatch.setattr(client, "get", lambda *a, **kw: mock_get(client, *a, **kw))
            fav = FaviconStrategy(client, ImageProcessor())
            res = await fav.resolve_domain("example.com")
            assert res is None
            assert len(calls) == 1

    @pytest.mark.anyio
    async def test_favicon_strategy_candidate_image_redirect_to_internal_ip_is_blocked(self, monkeypatch):
        html_sample = """
        <html>
            <body>
                <a class="navbar-brand" href="/"><img src="https://example.com/logo.png" alt="Logo"></a>
            </body>
        </html>
        """
        calls = []

        class MockResponse:
            def __init__(self, status_code=200, location="", text="", content=b"", url="https://example.com/"):
                self.status_code = status_code
                self.headers = {"location": location} if location else {"content-type": "text/html"}
                self.text = text
                self.content = content
                self.url = httpx.URL(url)

        async def mock_get(client, url, *args, **kwargs):
            url_str = str(url)
            calls.append(url_str)
            if url_str in ("https://example.com/", "https://example.com"):
                return MockResponse(status_code=200, text=html_sample, url="https://example.com/")
            if "logo.png" in url_str:
                return MockResponse(status_code=302, location="http://169.254.169.254/secret.png")
            raise AssertionError(f"Redirect to internal IP was followed: {url_str}")

        async with httpx.AsyncClient() as client:
            monkeypatch.setattr(client, "get", lambda *a, **kw: mock_get(client, *a, **kw))
            fav = FaviconStrategy(client, ImageProcessor())
            res = await fav.resolve_domain("example.com")
            # Candidate image redirect was blocked, and google proxy returned 404 or None
            assert res is None

    @pytest.mark.anyio
    async def test_ssrf_blocks_cgnat_zoned_ipv6_and_unparseable_dns_and_allows_global(self, monkeypatch):
        fav = FaviconStrategy(httpx.AsyncClient(), ImageProcessor())
        try:
            assert await fav._is_safe_host("fe80::1%eth0") is False
            assert await fav._is_safe_host("[fe80::1%eth0]:8080") is False

            # 100.64.0.1 (CGNAT) is non-global and must be blocked
            monkeypatch.setattr(
                "app.sources.favicon.socket.getaddrinfo",
                lambda host, port: [(2, 1, 6, "", ("100.64.0.1", 0))],
            )
            assert await fav._is_safe_host("cgnat.example.com") is False

            # Zoned IPv6 returned by DNS must be blocked (fe80::1%eth0)
            monkeypatch.setattr(
                "app.sources.favicon.socket.getaddrinfo",
                lambda host, port: [(10, 1, 6, "", ("fe80::1%eth0", 0, 0, 2))],
            )
            assert await fav._is_safe_host("zoned.example.com") is False

            # Malformed IP string from DNS must fail closed
            monkeypatch.setattr(
                "app.sources.favicon.socket.getaddrinfo",
                lambda host, port: [(2, 1, 6, "", ("not-an-ip", 0))],
            )
            assert await fav._is_safe_host("badip.example.com") is False

            # Public global IP passes
            monkeypatch.setattr(
                "app.sources.favicon.socket.getaddrinfo",
                lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
            )
            assert await fav._is_safe_host("public.example.com") is True
        finally:
            await fav.client.aclose()



class TestGithubDefaultAvatar:
    @pytest.mark.anyio
    async def test_default_org_avatar_is_skipped(self, monkeypatch):
        rows = [[255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 255]] * 4
        avatar = make_png(4, 4, rows, 0)
        identicon = make_png(4, 4, rows, 2)

        class MockResponse:
            def __init__(self, content):
                self.content = content
                self.status_code = 200
                self.headers = {"content-type": "image/png"}

        async def mock_get(client, url, *args, **kwargs):
            return MockResponse(identicon if "identicons" in str(url) else avatar)

        async with httpx.AsyncClient() as client:
            monkeypatch.setattr(client, "get", lambda *a, **kw: mock_get(client, *a, **kw))
            strategy = HeuristicStrategy(client, ImageProcessor())
            strategy._is_github_org = AsyncMock(return_value=True)
            assert await strategy.resolve_avatar("example-org", "example-pkg") is None


@pytest.mark.anyio
async def test_iconlib_skips_http_probes_for_unknown_cdn_slug():
    from app.sources.iconlib import IconLib

    async with httpx.AsyncClient() as client:
        client.get = AsyncMock(side_effect=AssertionError("should not probe CDN for unknown slug"))
        iconlib = IconLib(client, ImageProcessor())
        res = await iconlib.resolve("definitely-not-in-simpleicons-or-devicon-xyz123")

    assert res is None
    client.get.assert_not_awaited()


    @pytest.mark.anyio
    async def test_custom_org_avatar_is_kept(self, monkeypatch):
        avatar_rows = [[255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 255]] * 4
        identicon_rows = [[0, 0, 255, 255, 255, 0, 0, 255, 0, 255, 0, 255]] * 4
        avatar = make_png(4, 4, avatar_rows, 0)
        identicon = make_png(4, 4, identicon_rows, 0)

        class MockResponse:
            def __init__(self, content):
                self.content = content
                self.status_code = 200
                self.headers = {"content-type": "image/png"}

        async def mock_get(client, url, *args, **kwargs):
            return MockResponse(identicon if "identicons" in str(url) else avatar)

        async with httpx.AsyncClient() as client:
            monkeypatch.setattr(client, "get", lambda *a, **kw: mock_get(client, *a, **kw))
            strategy = HeuristicStrategy(client, ImageProcessor())
            strategy._is_github_org = AsyncMock(return_value=True)
            res = await strategy.resolve_avatar("example-org", "example-pkg")

        assert res is not None
        assert res[1] == "github_org_avatar"

    @pytest.mark.anyio
    async def test_unverifiable_org_avatar_is_skipped(self, monkeypatch):
        avatar = make_png(4, 4, [[255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 255]] * 4, 0)

        class MockResponse:
            def __init__(self, content=b"", status_code=200):
                self.content = content
                self.status_code = status_code
                self.headers = {"content-type": "image/png"}

        async def mock_get(client, url, *args, **kwargs):
            if "identicons" in str(url):
                return MockResponse(status_code=404)
            return MockResponse(content=avatar)

        async with httpx.AsyncClient() as client:
            monkeypatch.setattr(client, "get", lambda *a, **kw: mock_get(client, *a, **kw))
            strategy = HeuristicStrategy(client, ImageProcessor())
            strategy._is_github_org = AsyncMock(return_value=True)
            assert await strategy.resolve_avatar("example-org", "example-pkg") is None


@pytest.mark.anyio
async def test_iconlib_skips_http_probes_for_unknown_cdn_slug():
    from app.sources.iconlib import IconLib

    async with httpx.AsyncClient() as client:
        client.get = AsyncMock(side_effect=AssertionError("should not probe CDN for unknown slug"))
        iconlib = IconLib(client, ImageProcessor())
        res = await iconlib.resolve("definitely-not-in-simpleicons-or-devicon-xyz123")

    assert res is None
    client.get.assert_not_awaited()

