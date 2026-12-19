"""Public share endpoints.

A share is an immutable layout snapshot produced by the browser. Theme, size,
sort and logo count are applied at render time from query parameters, so one
stored scene can serve every variant without re-uploading icons.
"""

from __future__ import annotations

import asyncio
import hashlib
import html as html_lib
import json
import logging
import re
import shutil
import subprocess
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlencode

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
)
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, model_validator

from app.config import settings
from app.deps import get_db
from app.export.scene_render import render_scene
from app.export.themes import (
    CHIP_SHAPES,
    SIZES,
    THEMES,
    resolve_shape,
    resolve_size,
    resolve_sort,
    resolve_theme,
)
from app.storage import DepsDB
from app.storage.render_cache import render_cache
from app.services.abuse import enforce_share_rate_limit

log = logging.getLogger(__name__)

router = APIRouter()

RENDER_VERSION = 1
MAX_SCENE_BYTES = 8_000_000
_RASTERIZE_SEMAPHORE = asyncio.Semaphore(2)

ThemeId = Literal["paper", "ink", "graph", "techy", "space"]
SizeId = Literal["web", "readme", "social"]
SortId = Literal["most-used", "least-used", "balanced"]
ShapeId = Literal["circle", "square", "hexagon", "cookie"]
ChipId = Literal["auto", "dark", "transparent"]

_SAFE_NAME = re.compile(r"[^A-Za-z0-9_.-]+")


# ---------------------------------------------------------------------------
# Request / response models
# ---------------------------------------------------------------------------


class Canvas(BaseModel):
    width: int = Field(ge=100, le=4000)
    height: int = Field(ge=100, le=4000)


class Node(BaseModel):
    slug: str = Field(max_length=120)
    name: str = Field(max_length=160)
    count: int = Field(ge=0)
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    r: float = Field(gt=0, le=0.5)
    chip: ChipId = "auto"
    letter: str = Field(default="?", max_length=4)
    icon: str = Field(default="", max_length=300_000)
    icon_light: str = Field(default="", max_length=300_000)
    icon_dark: str = Field(default="", max_length=300_000)


class Scene(BaseModel):
    canvas: Canvas
    seed: str = Field(default="", max_length=200)
    nodes: list[Node] = Field(default_factory=list, max_length=500)


class SceneDefaults(BaseModel):
    theme: ThemeId = "paper"
    size: SizeId = "web"
    sort_by: SortId = "most-used"
    max_logos: int = Field(default=100, ge=1, le=500)
    shape: ShapeId = "circle"


class CreateShareRequest(BaseModel):
    username: str = Field(default="user", max_length=100)
    title: str = Field(default="", max_length=200)
    defaults: SceneDefaults = Field(default_factory=SceneDefaults)
    scene: Scene

    @model_validator(mode="after")
    def _validate_scene(self) -> "CreateShareRequest":
        total = 0
        for node in self.scene.nodes:
            for icon in (node.icon, node.icon_light, node.icon_dark):
                if not icon:
                    continue
                if not icon.startswith("data:image/"):
                    raise ValueError("icons must be data:image URIs")
                total += len(icon)
        if total > MAX_SCENE_BYTES:
            raise ValueError("scene payload is too large")
        return self


class ShareResponse(BaseModel):
    share_id: str
    page_url: str
    svg_url: str
    png_url: str
    og_url: str
    markdown: str
    variants: dict[str, str]


# ---------------------------------------------------------------------------
# Canonical layout id
# ---------------------------------------------------------------------------


def _icon_digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:12] if value else ""


def _layout_id(req: CreateShareRequest) -> str:
    """Hash the layout only.

    Display options (theme/size/sort/max) are deliberately excluded so that
    switching theme reuses the same stored scene and the same set of cached
    renditions.
    """
    nodes = []
    for node in req.scene.nodes:
        nodes.append(
            {
                "slug": node.slug,
                "name": node.name,
                "count": node.count,
                "x": round(node.x, 4),
                "y": round(node.y, 4),
                "r": round(node.r, 4),
                "chip": node.chip,
                "letter": node.letter,
                "icon": _icon_digest(node.icon),
                "light": _icon_digest(node.icon_light),
                "dark": _icon_digest(node.icon_dark),
            }
        )
    payload = {
        "canvas": req.scene.canvas.model_dump(),
        "seed": req.scene.seed,
        "nodes": nodes,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return "s_" + hashlib.sha256(raw.encode()).hexdigest()[:12]


def _display_name(username: str) -> str:
    cleaned = _SAFE_NAME.sub("", username or "")
    return cleaned[:60] or "user"


def _build_doc(req: CreateShareRequest, share_id: str) -> dict:
    display = _display_name(req.username)
    return {
        "share_id": share_id,
        "username": display,
        "title": req.title or f"{display}'s Tech Stack",
        "render_version": RENDER_VERSION,
        "created_at": datetime.now(timezone.utc),
        "defaults": req.defaults.model_dump(),
        "scene": req.scene.model_dump(),
    }


# ---------------------------------------------------------------------------
# Rendering + caching
# ---------------------------------------------------------------------------


def _cache_key(
    doc: dict,
    kind: str,
    theme: str,
    size: str,
    sort_by: str,
    max_logos: int,
    shape: str,
) -> str:
    version = doc.get("render_version", RENDER_VERSION)
    return f'{doc["share_id"]}:{version}:{kind}:{theme}:{size}:{sort_by}:{max_logos}:{shape}'


async def _render_svg(
    doc: dict, theme: str, size: str, sort_by: str, max_logos: int, shape: str
) -> bytes:
    key = _cache_key(doc, "svg", theme, size, sort_by, max_logos, shape)
    cached = render_cache.get(key)
    if cached is not None:
        return cached
    svg_text = await asyncio.to_thread(
        render_scene, doc["scene"], theme, size, sort_by, max_logos, shape
    )
    svg = svg_text.encode("utf-8")
    render_cache.set(key, svg)
    return svg


def _rasterize_with_resvg(svg: bytes) -> bytes:
    """Render PNG with the vendored resvg wheel (no system libraries)."""
    import resvg_py

    try:
        png = resvg_py.svg_to_bytes(svg_string=svg.decode("utf-8"))
    except Exception as exc:
        raise RuntimeError(f"resvg render failed: {exc}") from exc
    if not png or not png.startswith(b"\x89PNG"):
        raise RuntimeError("resvg produced no PNG output")
    return png


def _rasterize_with_rsvg(svg: bytes) -> bytes:
    try:
        proc = subprocess.run(
            ["rsvg-convert", "--format=png"],
            input=svg,
            capture_output=True,
            timeout=20,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("rsvg-convert is not installed") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("PNG render timed out") from exc
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "ignore").strip()
        raise RuntimeError(detail[:300] or "PNG render failed")
    return proc.stdout


def _rasterize(svg: bytes) -> bytes:
    """PNG-encode an SVG, preferring the embedded resvg wheel.

    Managed platforms usually do not ship librsvg2-bin, so the pure-wheel
    resvg renderer runs first; rsvg-convert stays as a local fallback for
    hosts that bundle fonts/librsvg and want identical output to rsvg.
    """
    try:
        return _rasterize_with_resvg(svg)
    except RuntimeError as exc:
        if shutil.which("rsvg-convert") is None:
            raise
        log.info("resvg render failed (%s); falling back to rsvg-convert", exc)
        return _rasterize_with_rsvg(svg)


async def _render_png(
    doc: dict, kind: str, theme: str, size: str, sort_by: str, max_logos: int, shape: str
) -> bytes:
    key = _cache_key(doc, kind, theme, size, sort_by, max_logos, shape)
    cached = render_cache.get(key)
    if cached is not None:
        return cached
    svg = await _render_svg(doc, theme, size, sort_by, max_logos, shape)
    async with _RASTERIZE_SEMAPHORE:
        png = await asyncio.to_thread(_rasterize, svg)
    render_cache.set(key, png)
    return png


def _etag(
    doc: dict, kind: str, theme: str, size: str, sort_by: str, max_logos: int, shape: str
) -> str:
    version = doc.get("render_version", RENDER_VERSION)
    raw = f"{kind}:{theme}:{size}:{sort_by}:{max_logos}:{shape}"
    digest = hashlib.sha256(raw.encode()).hexdigest()[:16]
    return f'"{version}-{digest}-{doc["share_id"]}"'


def _image_response(
    request: Request, data: bytes, media_type: str, etag: str
) -> Response:
    headers = {
        "Cache-Control": "public, max-age=86400, s-maxage=2592000",
        "ETag": etag,
        "X-Content-Type-Options": "nosniff",
    }
    if media_type == "image/svg+xml":
        headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
        headers["Content-Disposition"] = "inline"
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(content=data, media_type=media_type, headers=headers)


async def _warm(doc: dict) -> None:
    """Warm every theme for the default size, plus the OG image."""
    defaults = doc["defaults"]
    shape = defaults.get("shape", "circle")
    for theme in THEMES:
        try:
            await _render_svg(
                doc,
                theme,
                defaults["size"],
                defaults["sort_by"],
                defaults["max_logos"],
                shape,
            )
        except Exception:  # pragma: no cover - defensive
            log.exception("Failed to warm SVG for %s", doc["share_id"])
    try:
        await _render_png(
            doc,
            "og",
            defaults["theme"],
            "social",
            defaults["sort_by"],
            defaults["max_logos"],
            shape,
        )
    except Exception:  # pragma: no cover - rsvg may be unavailable
        log.warning("OG warm skipped for %s (rsvg-convert unavailable?)", doc["share_id"])


# ---------------------------------------------------------------------------
# URL helpers
# ---------------------------------------------------------------------------


def _base_url(request: Request) -> str:
    if settings.app_public_url:
        return settings.app_public_url.rstrip("/")
    return str(request.base_url).rstrip("/")


def _urls(
    base: str,
    share_id: str,
    theme: str,
    size: str,
    sort_by: str,
    max_logos: int,
    shape: str,
) -> dict[str, str]:
    query = urlencode(
        {
            "theme": theme,
            "size": size,
            "sort_by": sort_by,
            "max": max_logos,
            "shape": shape,
        }
    )
    return {
        "page_url": f"{base}/s/{share_id}",
        "svg_url": f"{base}/s/{share_id}/cloud.svg?{query}",
        "png_url": f"{base}/s/{share_id}/cloud.png?{query}",
        "og_url": f"{base}/s/{share_id}/og.png",
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post("/api/shares", response_model=ShareResponse)
async def create_share_endpoint(
    req: CreateShareRequest,
    request: Request,
    background: BackgroundTasks,
    db: DepsDB = Depends(get_db),
):
    enforce_share_rate_limit(request)

    share_id = _layout_id(req)
    doc = _build_doc(req, share_id)

    # Persist and remember the share before responding so an immediate
    # redirect or another worker can always resolve it.
    await db.upsert_share(doc)
    background.add_task(_warm, doc)

    base = _base_url(request)
    defaults = req.defaults
    urls = _urls(
        base,
        share_id,
        defaults.theme,
        defaults.size,
        defaults.sort_by,
        defaults.max_logos,
        defaults.shape,
    )
    variants = {
        theme: _urls(
            base,
            share_id,
            theme,
            defaults.size,
            defaults.sort_by,
            defaults.max_logos,
            defaults.shape,
        )["svg_url"]
        for theme in THEMES
    }
    markdown = f'[![{doc["title"]}]({urls["svg_url"]})]({urls["page_url"]})'

    return ShareResponse(
        share_id=share_id,
        markdown=markdown,
        variants=variants,
        **urls,
    )


async def _load_share_options(
    share_id: str,
    db: DepsDB,
    *,
    theme: ThemeId | None = None,
    size: SizeId | None = None,
    sort_by: SortId | None = None,
    max_logos: int | None = None,
    shape: ShapeId | None = None,
) -> tuple[dict, str, str, str, int, str]:
    doc = await db.get_share(share_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Share not found")

    defaults = doc.get("defaults", {})
    return (
        doc,
        resolve_theme(theme or defaults.get("theme")),
        resolve_size(size or defaults.get("size")),
        resolve_sort(sort_by or defaults.get("sort_by")),
        max_logos or int(defaults.get("max_logos", 100)),
        resolve_shape(shape or defaults.get("shape")),
    )


@router.get("/s/{share_id}/cloud.svg")
async def share_cloud_svg(
    share_id: str,
    request: Request,
    theme: ThemeId | None = None,
    size: SizeId | None = None,
    sort_by: SortId | None = None,
    max: int | None = Query(default=None, ge=1, le=500),
    shape: ShapeId | None = None,
    db: DepsDB = Depends(get_db),
):
    doc, resolved_theme, resolved_size, resolved_sort, resolved_max, resolved_shape = (
        await _load_share_options(
            share_id, db, theme=theme, size=size, sort_by=sort_by, max_logos=max, shape=shape
        )
    )

    data = await _render_svg(
        doc, resolved_theme, resolved_size, resolved_sort, resolved_max, resolved_shape
    )
    return _image_response(
        request,
        data,
        "image/svg+xml",
        _etag(
            doc,
            "svg",
            resolved_theme,
            resolved_size,
            resolved_sort,
            resolved_max,
            resolved_shape,
        ),
    )


@router.get("/s/{share_id}/cloud.png")
async def share_cloud_png(
    share_id: str,
    request: Request,
    theme: ThemeId | None = None,
    size: SizeId | None = None,
    sort_by: SortId | None = None,
    max: int | None = Query(default=None, ge=1, le=500),
    shape: ShapeId | None = None,
    db: DepsDB = Depends(get_db),
):
    doc, resolved_theme, resolved_size, resolved_sort, resolved_max, resolved_shape = (
        await _load_share_options(
            share_id, db, theme=theme, size=size, sort_by=sort_by, max_logos=max, shape=shape
        )
    )

    try:
        data = await _render_png(
            doc,
            "png",
            resolved_theme,
            resolved_size,
            resolved_sort,
            resolved_max,
            resolved_shape,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return _image_response(
        request,
        data,
        "image/png",
        _etag(
            doc,
            "png",
            resolved_theme,
            resolved_size,
            resolved_sort,
            resolved_max,
            resolved_shape,
        ),
    )


@router.get("/s/{share_id}/og.png")
async def share_og_png(
    share_id: str,
    request: Request,
    db: DepsDB = Depends(get_db),
):
    doc, resolved_theme, _, resolved_sort, resolved_max, resolved_shape = (
        await _load_share_options(share_id, db, size="social")
    )

    try:
        data = await _render_png(
            doc,
            "og",
            resolved_theme,
            "social",
            resolved_sort,
            resolved_max,
            resolved_shape,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return _image_response(
        request,
        data,
        "image/png",
        _etag(
            doc,
            "og",
            resolved_theme,
            "social",
            resolved_sort,
            resolved_max,
            resolved_shape,
        ),
    )


@router.get("/s/{share_id}", response_class=HTMLResponse)
async def public_share_page(
    share_id: str,
    request: Request,
    theme: ThemeId | None = None,
    size: SizeId | None = None,
    sort_by: SortId | None = None,
    shape: ShapeId | None = None,
    db: DepsDB = Depends(get_db),
):
    doc, resolved_theme, resolved_size, resolved_sort, _, resolved_shape = (
        await _load_share_options(
            share_id, db, theme=theme, size=size, sort_by=sort_by, shape=shape
        )
    )

    return HTMLResponse(
        _page_html(
            doc,
            _base_url(request),
            share_id,
            resolved_theme,
            resolved_size,
            resolved_sort,
            resolved_shape,
        )
    )


# ---------------------------------------------------------------------------
# Share page
# ---------------------------------------------------------------------------

_PAGE_CSS = """
    :root { color-scheme: dark; }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: #090d16;
      color: #e2e8f0;
      font-family: system-ui, -apple-system, sans-serif;
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      padding: 24px;
    }
    .container { max-width: 1040px; width: 100%; text-align: center; }
    h1 { font-size: 18px; font-weight: 600; margin: 0 0 4px; }
    p.sub { margin: 0 0 18px; color: #8b93a7; font-size: 13px; }
    .cloud-box {
      background: #0f172a;
      border: 1px solid #1e293b;
      border-radius: 16px;
      padding: 18px;
      box-shadow: 0 10px 40px rgba(0,0,0,0.5);
    }
    .cloud-box img { max-width: 100%; height: auto; display: block; margin: 0 auto; }
    .controls {
      display: flex; flex-wrap: wrap; gap: 8px;
      align-items: center; justify-content: center; margin-top: 16px;
    }
    button, select {
      background: #111827; color: #e2e8f0;
      border: 1px solid #273244; border-radius: 8px;
      padding: 7px 12px; font: inherit; font-size: 13px; cursor: pointer;
    }
    button:hover, select:hover { border-color: #38bdf8; }
    button.active { background: #38bdf8; color: #0f172a; border-color: #38bdf8; font-weight: 600; }
    a.btn {
      display: inline-block; margin-top: 18px; background: #38bdf8; color: #0f172a;
      font-weight: 600; padding: 10px 20px; border-radius: 8px; text-decoration: none;
    }
"""

_PAGE_SCRIPT = """
const BASE = __BASE__;
const img = document.getElementById('cloud');
const size = document.getElementById('size');
const sort = document.getElementById('sort');
const shape = document.getElementById('shape');

function currentTheme() {
  const active = document.querySelector('[data-theme].active');
  return active ? active.dataset.theme : __THEME__;
}

function refresh() {
  const params = new URLSearchParams({
    theme: currentTheme(),
    size: size.value,
    sort_by: sort.value,
    shape: shape.value,
  });
  img.src = `${BASE}?${params.toString()}`;
  history.replaceState(null, '', `?${params.toString()}`);
}

document.querySelectorAll('[data-theme]').forEach((button) => {
  button.addEventListener('click', () => {
    document.querySelectorAll('[data-theme]').forEach((other) => {
      other.classList.toggle('active', other === button);
    });
    refresh();
  });
});
size.addEventListener('change', refresh);
sort.addEventListener('change', refresh);
shape.addEventListener('change', refresh);
"""


def _js_literal(value: str) -> str:
    """Serialize a string for safe embedding inside an HTML <script> block."""
    return json.dumps(value).replace("</", r"<\/").replace("<!--", r"\u003c!--")


def _page_html(
    doc: dict,
    base: str,
    share_id: str,
    theme: str,
    size: str,
    sort_by: str,
    shape: str,
) -> str:
    title = html_lib.escape(str(doc.get("title") or "Tech Stack Cloud"))
    svg_url = f"{base}/s/{share_id}/cloud.svg"
    og_url = f"{base}/s/{share_id}/og.png"

    initial_query = urlencode(
        {"theme": theme, "size": size, "sort_by": sort_by, "shape": shape}
    )
    initial_img = f"{svg_url}?{initial_query}"

    theme_buttons = "".join(
        f'<button type="button" data-theme="{name}" '
        f'class="{("active" if name == theme else "")}">{name.title()}</button>'
        for name in THEMES
    )
    size_options = "".join(
        f'<option value="{name}"{" selected" if name == size else ""}>{name.title()}</option>'
        for name in SIZES
    )
    sort_options = "".join(
        f'<option value="{name}"{" selected" if name == sort_by else ""}>{name.title()}</option>'
        for name in ("most-used", "least-used", "balanced")
    )
    shape_options = "".join(
        f'<option value="{name}"{" selected" if name == shape else ""}>{name.title()}</option>'
        for name in CHIP_SHAPES
    )
    prefetch = "".join(
        f'<link rel="prefetch" as="image" href="{html_lib.escape(svg_url)}?'
        f'{html_lib.escape(urlencode({"theme": name, "size": size, "sort_by": sort_by, "shape": shape}))}">'
        for name in THEMES
        if name != theme
    )

    script = (
        _PAGE_SCRIPT.replace("__BASE__", _js_literal(initial_img.rsplit("?", 1)[0]))
        .replace("__THEME__", _js_literal(theme))
    )

    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n<head>\n'
        '  <meta charset="utf-8" />\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1" />\n'
        f"  <title>{title} — LibCloud</title>\n"
        f'  <meta property="og:title" content="{title} — LibCloud" />\n'
        '  <meta property="og:description" content="View this developer\'s dependency logo cloud." />\n'
        f'  <meta property="og:image" content="{html_lib.escape(og_url)}" />\n'
        f'  <meta name="twitter:image" content="{html_lib.escape(og_url)}" />\n'
        '  <meta name="twitter:card" content="summary_large_image" />\n'
        f"{prefetch}\n"
        f"  <style>{_PAGE_CSS}</style>\n"
        "</head>\n<body>\n"
        '  <div class="container">\n'
        f"    <h1>{title}</h1>\n"
        '    <p class="sub">Theme, size, sort and shape are query parameters — edit the URL to pin a variant.</p>\n'
        '    <div class="cloud-box">\n'
        f'      <img id="cloud" src="{html_lib.escape(initial_img)}" alt="{title}" />\n'
        "    </div>\n"
        '    <div class="controls">\n'
        f"      {theme_buttons}\n"
        f'      <select id="size" aria-label="Size">{size_options}</select>\n'
        f'      <select id="sort" aria-label="Sort">{sort_options}</select>\n'
        f'      <select id="shape" aria-label="Shape">{shape_options}</select>\n'
        "    </div>\n"
        '    <a class="btn" href="/">Generate Your Own Cloud →</a>\n'
        "  </div>\n"
        f"  <script>{script}</script>\n"
        "</body>\n</html>"
    )
