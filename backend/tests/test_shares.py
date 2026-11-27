import base64
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.deps import get_db
from app.main import app
from app.routes.shares import CreateShareRequest
from tests.helpers import make_png


def _valid_png_b64() -> str:
    png_bytes = make_png(1, 1, [[255, 0, 0]])
    return "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")


def test_create_share_valid_payload():
    req = CreateShareRequest(
        username="octocat",
        svg_data="<svg></svg>",
        png_base64=_valid_png_b64(),
        title="My Cloud",
    )
    assert req.username == "octocat"
    assert req.svg_data == "<svg></svg>"


def test_create_share_rejects_invalid_svg_and_png():
    with pytest.raises(ValidationError):
        CreateShareRequest(svg_data="<div>not svg</div>", png_base64="")

    with pytest.raises(ValidationError):
        CreateShareRequest(svg_data="<svg></svg>", png_base64="not-valid-base64!!!")

    non_png_b64 = base64.b64encode(b"not-a-png-header").decode("ascii")
    with pytest.raises(ValidationError):
        CreateShareRequest(svg_data="<svg></svg>", png_base64=non_png_b64)

    with pytest.raises(ValidationError):
        CreateShareRequest(
            svg_data="<svg></svg>",
            png_base64="data:image/jpeg;base64," + base64.b64encode(b"jpg").decode("ascii"),
        )


def test_share_cloud_png_returns_422_on_corrupt_stored_data():
    class CorruptDB:
        async def fetch_png(self, share_id: str):
            return "not-valid-base64!!!"

    app.dependency_overrides[get_db] = lambda: CorruptDB()
    try:
        client = TestClient(app)
        resp = client.get("/s/s_bad123/cloud.png")
        assert resp.status_code == 422
    finally:
        app.dependency_overrides.clear()


class TestShareRoutes:
    def _memory_db(self):
        saved = {}

        class MemoryShareDB:
            async def create_share(self, username: str, base64: str, svg_data: str, share_id: str):
                saved[share_id] = {
                    "username": username,
                    "png_base64": base64,
                    "svg_data": svg_data,
                }
                return share_id

            async def fetch_svg(self, share_id: str):
                doc = saved.get(share_id)
                return doc["svg_data"] if doc else None

            async def fetch_png(self, share_id: str):
                doc = saved.get(share_id)
                return doc["png_base64"] if doc else None

        return MemoryShareDB()

    def test_post_and_get_share_routes_end_to_end(self):
        db = self._memory_db()
        app.dependency_overrides[get_db] = lambda: db
        try:
            client = TestClient(app)
            png_b64 = _valid_png_b64()
            create_resp = client.post(
                "/api/shares",
                json={
                    "username": "octocat",
                    "svg_data": '<svg xmlns="http://www.w3.org/2000/svg"></svg>',
                    "png_base64": png_b64,
                    "title": "Octocat Stack",
                },
            )
            assert create_resp.status_code == 200
            payload = create_resp.json()
            share_id = payload["share_id"]
            assert share_id.startswith("s_")
            assert payload["svg_url"].endswith(f"/s/{share_id}/cloud.svg")
            assert payload["png_url"].endswith(f"/s/{share_id}/cloud.png")

            svg_resp = client.get(f"/s/{share_id}/cloud.svg")
            assert svg_resp.status_code == 200
            assert svg_resp.headers["content-type"].startswith("image/svg+xml")
            assert (
                svg_resp.headers["content-security-policy"]
                == "default-src 'none'; style-src 'unsafe-inline'"
            )
            assert svg_resp.headers["content-disposition"] == "inline"
            assert "<svg" in svg_resp.text

            png_resp = client.get(f"/s/{share_id}/cloud.png")
            assert png_resp.status_code == 200
            assert png_resp.headers["content-type"].startswith("image/png")
            assert png_resp.content.startswith(b"\x89PNG\r\n\x1a\n")

            page_resp = client.get(f"/s/{share_id}")
            assert page_resp.status_code == 200
            assert f"/s/{share_id}/cloud.svg" in page_resp.text
            assert 'property="og:image"' in page_resp.text
        finally:
            app.dependency_overrides.clear()

    def test_post_shares_rejects_invalid_payloads_with_422(self):
        app.dependency_overrides[get_db] = self._memory_db
        try:
            client = TestClient(app)
            bad_svg = client.post("/api/shares", json={"svg_data": "<div>nope</div>"})
            assert bad_svg.status_code == 422

            bad_png = client.post(
                "/api/shares",
                json={"svg_data": "<svg></svg>", "png_base64": "not-base64!!!"},
            )
            assert bad_png.status_code == 422
        finally:
            app.dependency_overrides.clear()

    def test_missing_share_returns_404(self):
        app.dependency_overrides[get_db] = self._memory_db
        try:
            client = TestClient(app)
            assert client.get("/s/s_missing").status_code == 404
            assert client.get("/s/s_missing/cloud.svg").status_code == 404
            assert client.get("/s/s_missing/cloud.png").status_code == 404
        finally:
            app.dependency_overrides.clear()


def test_create_share_svg_data_too_large():
    too_large_svg = "x" * 2_000_001
    with pytest.raises(ValidationError) as exc_info:
        CreateShareRequest(svg_data=too_large_svg)
    errors = exc_info.value.errors()
    assert any("svg_data" in err["loc"] for err in errors)


def test_create_share_png_base64_too_large():
    too_large_png = "x" * 5_000_001
    with pytest.raises(ValidationError) as exc_info:
        CreateShareRequest(svg_data="<svg></svg>", png_base64=too_large_png)
    errors = exc_info.value.errors()
    assert any("png_base64" in err["loc"] for err in errors)
