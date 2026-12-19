import copy
import shutil

import pytest
from fastapi.testclient import TestClient

from app.deps import get_db
from app.export.themes import THEMES
from app.main import app

_ICON = "data:image/svg+xml;base64,PHN2Zy8+"


def _payload(**overrides) -> dict:
    payload = {
        "username": "octocat",
        "title": "Octo Stack",
        "defaults": {
            "theme": "paper",
            "size": "readme",
            "sort_by": "most-used",
            "max_logos": 100,
        },
        "scene": {
            "canvas": {"width": 1400, "height": 900},
            "seed": "octocat",
            "nodes": [
                {
                    "slug": "react",
                    "name": "React",
                    "count": 10,
                    "x": 0.4,
                    "y": 0.5,
                    "r": 0.03,
                    "chip": "auto",
                    "letter": "R",
                    "icon": _ICON,
                    "icon_light": "",
                    "icon_dark": "",
                },
                {
                    "slug": "python",
                    "name": "Python",
                    "count": 5,
                    "x": 0.6,
                    "y": 0.4,
                    "r": 0.025,
                    "chip": "dark",
                    "letter": "P",
                    "icon": "",
                    "icon_light": _ICON,
                    "icon_dark": _ICON,
                },
            ],
        },
    }
    payload.update(copy.deepcopy(overrides))
    return payload


class MemoryShareDB:
    def __init__(self):
        self.saved: dict[str, dict] = {}

    async def upsert_share(self, doc: dict) -> str:
        self.saved[doc["share_id"]] = doc
        return doc["share_id"]

    async def get_share(self, share_id: str):
        return self.saved.get(share_id)


@pytest.fixture()
def client_and_db():
    db = MemoryShareDB()
    app.dependency_overrides[get_db] = lambda: db
    try:
        yield TestClient(app), db
    finally:
        app.dependency_overrides.clear()


def _create(client: TestClient, payload: dict) -> dict:
    response = client.post("/api/shares", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_create_share_response_shape(client_and_db):
    client, _ = client_and_db
    body = _create(client, _payload())

    share_id = body["share_id"]
    assert share_id.startswith("s_")
    assert body["svg_url"].startswith(f"https://") or "/s/" in body["svg_url"]
    assert "/s/" in body["svg_url"] and "/cloud.svg?" in body["svg_url"]
    assert "/s/" in body["page_url"]
    assert body["og_url"].endswith("/og.png")
    assert len(body["variants"]) == len(THEMES)
    assert body["svg_url"] in body["markdown"]


def test_layout_id_is_deterministic(client_and_db):
    client, _ = client_and_db
    first = _create(client, _payload())
    second = _create(client, _payload())
    assert first["share_id"] == second["share_id"]


def test_layout_changes_create_a_new_id(client_and_db):
    client, _ = client_and_db
    first = _create(client, _payload())

    changed = _payload()
    changed["scene"]["nodes"][0]["count"] = 99
    second = _create(client, changed)

    assert first["share_id"] != second["share_id"]


def test_display_defaults_do_not_change_the_id(client_and_db):
    client, _ = client_and_db
    first = _create(client, _payload())

    restyled = _payload()
    restyled["defaults"]["theme"] = "ink"
    restyled["defaults"]["size"] = "web"
    restyled["defaults"]["sort_by"] = "least-used"
    second = _create(client, restyled)

    assert first["share_id"] == second["share_id"]


def test_svg_route_headers(client_and_db):
    client, _ = client_and_db
    share_id = _create(client, _payload())["share_id"]

    response = client.get(f"/s/{share_id}/cloud.svg")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/svg+xml")
    assert (
        response.headers["content-security-policy"]
        == "default-src 'none'; style-src 'unsafe-inline'"
    )
    assert response.headers["content-disposition"] == "inline"
    assert response.headers["cache-control"].startswith("public")
    assert "<svg" in response.text


def test_query_params_change_the_rendering(client_and_db):
    client, _ = client_and_db
    share_id = _create(client, _payload())["share_id"]

    paper = client.get(f"/s/{share_id}/cloud.svg?theme=paper&size=web").text
    ink = client.get(f"/s/{share_id}/cloud.svg?theme=ink&size=web").text
    assert paper != ink
    assert "#f7f3ea" in paper
    assert "#0c0d0f" in ink

    readme = client.get(f"/s/{share_id}/cloud.svg?size=readme").text
    assert 'width="920"' in readme
    assert 'height="540"' in readme

    most = client.get(f"/s/{share_id}/cloud.svg?sort_by=most-used").text
    least = client.get(f"/s/{share_id}/cloud.svg?sort_by=least-used").text
    assert most != least

    limited = client.get(f"/s/{share_id}/cloud.svg?max=1").text
    assert limited.count('class="logo-item"') == 1


def test_etag_returns_304(client_and_db):
    client, _ = client_and_db
    share_id = _create(client, _payload())["share_id"]

    first = client.get(f"/s/{share_id}/cloud.svg")
    etag = first.headers["etag"]
    second = client.get(f"/s/{share_id}/cloud.svg", headers={"If-None-Match": etag})
    assert second.status_code == 304


def test_invalid_query_params_are_rejected(client_and_db):
    client, _ = client_and_db
    share_id = _create(client, _payload())["share_id"]

    assert client.get(f"/s/{share_id}/cloud.svg?theme=nope").status_code == 422
    assert client.get(f"/s/{share_id}/cloud.svg?size=huge").status_code == 422
    assert client.get(f"/s/{share_id}/cloud.svg?max=0").status_code == 422


def test_missing_share_returns_404(client_and_db):
    client, _ = client_and_db
    assert client.get("/s/s_missing").status_code == 404
    assert client.get("/s/s_missing/cloud.svg").status_code == 404
    assert client.get("/s/s_missing/cloud.png").status_code == 404
    assert client.get("/s/s_missing/og.png").status_code == 404


def test_share_page_contains_switcher(client_and_db):
    client, _ = client_and_db
    share_id = _create(client, _payload())["share_id"]

    response = client.get(f"/s/{share_id}")
    assert response.status_code == 200
    assert 'id="cloud"' in response.text
    assert f"/s/{share_id}/cloud.svg" in response.text
    assert 'property="og:image"' in response.text
    assert 'data-theme="ink"' in response.text


def test_invalid_scene_payload_is_rejected(client_and_db):
    client, _ = client_and_db
    bad = _payload()
    bad["scene"]["nodes"][0]["icon"] = "https://example.com/logo.svg"
    assert client.post("/api/shares", json=bad).status_code == 422

    too_many = _payload()
    too_many["scene"]["nodes"] = too_many["scene"]["nodes"] * 251  # 502 nodes
    assert client.post("/api/shares", json=too_many).status_code == 422


@pytest.mark.skipif(shutil.which("rsvg-convert") is None, reason="rsvg-convert missing")
def test_png_and_og_routes(client_and_db):
    client, _ = client_and_db
    share_id = _create(client, _payload())["share_id"]

    png = client.get(f"/s/{share_id}/cloud.png?theme=ink&size=social")
    assert png.status_code == 200
    assert png.headers["content-type"].startswith("image/png")
    assert png.content.startswith(b"\x89PNG\r\n\x1a\n")

    og = client.get(f"/s/{share_id}/og.png")
    assert og.status_code == 200
    assert og.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_png_and_og_routes_work_without_rsvg_convert(client_and_db, monkeypatch):
    """Managed platforms don't ship librsvg2-bin; the embedded resvg wheel renders."""
    monkeypatch.setattr(shutil, "which", lambda _: None)
    client, _ = client_and_db
    share_id = _create(client, _payload())["share_id"]

    png = client.get(f"/s/{share_id}/cloud.png?theme=ink&size=social")
    assert png.status_code == 200
    assert png.content.startswith(b"\x89PNG\r\n\x1a\n")

    og = client.get(f"/s/{share_id}/og.png")
    assert og.status_code == 200
    assert og.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_rasterize_falls_back_to_rsvg_when_resvg_fails(monkeypatch):
    from app.routes import shares as shares_mod

    monkeypatch.setattr(
        shares_mod,
        "_rasterize_with_resvg",
        lambda svg: (_ for _ in ()).throw(RuntimeError("resvg render failed: boom")),
    )
    monkeypatch.setattr(shares_mod.shutil, "which", lambda _: "/usr/bin/rsvg-convert")
    monkeypatch.setattr(
        shares_mod.subprocess,
        "run",
        lambda *a, **kw: type("P", (), {"returncode": 0, "stdout": b"\x89PNG-fallback", "stderr": b""})(),
    )
    assert shares_mod._rasterize(b"<svg/>") == b"\x89PNG-fallback"


def test_rasterize_raises_without_any_renderer(monkeypatch):
    from app.routes import shares as shares_mod

    monkeypatch.setattr(
        shares_mod,
        "_rasterize_with_resvg",
        lambda svg: (_ for _ in ()).throw(RuntimeError("resvg render failed: boom")),
    )
    monkeypatch.setattr(shares_mod.shutil, "which", lambda _: None)
    with pytest.raises(RuntimeError, match="resvg render failed"):
        shares_mod._rasterize(b"<svg/>")


@pytest.mark.anyio
async def test_png_rasterization_is_concurrency_capped(monkeypatch):
    import asyncio
    import threading
    import time
    from app.routes import shares as shares_mod

    active = 0
    peak = 0
    lock = threading.Lock()

    def fake_rasterize(svg):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.05)
        with lock:
            active -= 1
        return b"png"

    async def fake_render_svg(doc, theme, size, sort_by, max_logos, shape):
        return b"<svg/>"

    monkeypatch.setattr(shares_mod, "_rasterize", fake_rasterize)
    monkeypatch.setattr(shares_mod, "_render_svg", fake_render_svg)

    docs = [{"share_id": f"s_test_{i}", "render_version": 1} for i in range(5)]
    pngs = await asyncio.gather(
        *(shares_mod._render_png(doc, "png", "paper", "web", "most-used", 100, "circle") for doc in docs)
    )
    assert pngs == [b"png"] * 5
    assert peak <= 2


def test_share_page_escapes_script_breakout_in_base_url():
    from app.routes.shares import _page_html

    doc = {"title": "Test", "share_id": "s_abc"}
    html_out = _page_html(
        doc,
        base="https://evil.example/</script><script>alert(1)</script><!--",
        share_id="s_abc",
        theme="ink",
        size="social",
        sort_by="most-used",
        shape="squircle",
    )
    script_block = html_out.split("<script>", 1)[1].split("</script>", 1)[0]
    assert "</script>" not in script_block
    assert r"<\/script><script>alert(1)<\/script>\u003c!--" in script_block
