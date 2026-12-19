"""Render an immutable share scene into a themed standalone SVG.

A scene is a layout snapshot produced by the frontend:

    {
      "canvas": {"width": 1400, "height": 900},
      "seed": "octocat",
      "nodes": [
        {
          "slug": "react", "name": "React", "count": 12,
          "x": 0.42, "y": 0.55, "r": 0.031,
          "chip": "auto" | "dark" | "transparent",
          "letter": "R",
          "icon_light": "data:image/svg+xml;base64,...",
          "icon_dark": "data:image/svg+xml;base64,..."
        }
      ]
    }

``x`` is normalised against the canvas width, ``y`` against the canvas
height, and ``r`` against ``min(width, height)``. Because everything is
normalised, the same scene can be re-rendered at any output size without
re-running layout.

The output mirrors the frontend's static export (``buildSvgString``): no
tooltips, no interactive layers. Theme, size, sort and max logos are applied
at render time, so one stored scene serves every variant.
"""

from __future__ import annotations

import math
from typing import Any, Iterable
from xml.sax.saxutils import escape

from app.export.themes import (
    PLATE_DARK,
    PLATE_ON_DARK,
    PLATE_ON_LIGHT,
    SIZES,
    THEMES,
    resolve_shape,
    resolve_size,
    resolve_sort,
    resolve_theme,
)

Scene = dict[str, Any]
Node = dict[str, Any]


# ---------------------------------------------------------------------------
# Small JS-compatible number helpers
# ---------------------------------------------------------------------------


def _to_int32(value: int) -> int:
    """Coerce to a signed 32-bit integer (JS ``| 0``)."""
    value &= 0xFFFFFFFF
    return value - 0x100000000 if value >= 0x80000000 else value


def _to_uint32(value: int) -> int:
    return value & 0xFFFFFFFF


def _imul(a: int, b: int) -> int:
    """JS ``Math.imul``: 32-bit signed multiplication."""
    return _to_int32((_to_uint32(a) * _to_uint32(b)) & 0xFFFFFFFF)


def _ushr(value: int, shift: int) -> int:
    """JS ``>>>``: unsigned right shift on a 32-bit value."""
    return _to_uint32(value) >> shift


def _hash_seed(value: str) -> int:
    """FNV-1a over UTF-16 code units, matching ``Decorations.tsx``."""
    hash_value = 2166136261
    data = value.encode("utf-16-le")
    for index in range(0, len(data), 2):
        unit = data[index] | (data[index + 1] << 8)
        hash_value = _imul(hash_value ^ unit, 16777619)
    return _to_uint32(hash_value)


def _mulberry32(seed: int):
    """Deterministic PRNG matching ``Decorations.tsx``."""
    state = _to_int32(seed)

    def random() -> float:
        nonlocal state
        state = _to_int32(state + 0x6D2B79F5)
        t = _imul(state ^ _ushr(state, 15), 1 | state)
        t = _to_int32(t + _imul(t ^ _ushr(t, 7), 61 | t)) ^ t
        t = _to_int32(t)
        return _ushr(t ^ _ushr(t, 14), 0) / 4294967296.0

    return random


# ---------------------------------------------------------------------------
# Radius + ordering (mirrors libcloud/src/useForceLayout.ts)
# ---------------------------------------------------------------------------


def _radius_bounds(total: int) -> tuple[float, float]:
    safe_total = max(total, 1)
    base = min(24.0, max(8.0, 18.0 * math.sqrt(200 / safe_total)))
    return base, min(52.0, base * (46 / 18))


def _logo_radius(
    count: int,
    min_count: int,
    max_count: int,
    total: int,
    sort_by: str,
) -> float:
    min_radius, max_radius = _radius_bounds(total)
    if max_count == min_count:
        return (min_radius + max_radius) / 2

    normalized = (count - min_count) / (max_count - min_count)
    weight = 1 - normalized if sort_by == "least-used" else normalized
    exponent = 0.55 if sort_by == "balanced" else 1.2
    return min_radius + (weight**exponent) * (max_radius - min_radius)


def _ordered_nodes(nodes: Iterable[Node], sort_by: str) -> list[Node]:
    items = list(nodes)
    if sort_by == "least-used":
        return sorted(items, key=lambda n: (int(n.get("count", 0)), str(n.get("name", ""))))
    return sorted(items, key=lambda n: (-int(n.get("count", 0)), str(n.get("name", ""))))


# ---------------------------------------------------------------------------
# SVG fragment helpers
# ---------------------------------------------------------------------------


def _attr(value: Any) -> str:
    return escape(str(value), {'"': "&quot;"})


def _text(value: Any) -> str:
    return escape(str(value))


def _chip_fill(chip: str, theme: dict[str, Any]) -> tuple[str, str, float]:
    if chip == "transparent":
        return "transparent", "transparent", 0.0
    if chip == "dark":
        return PLATE_DARK, "rgba(255, 255, 255, 0.16)", 1.0
    if theme["dark"]:
        return PLATE_ON_DARK, "rgba(255, 255, 255, 0.35)", 1.0
    return PLATE_ON_LIGHT, theme["line"], 1.0


def _icon_for(node: Node, theme: dict[str, Any]) -> str:
    preferred = "icon_dark" if theme["dark"] else "icon_light"
    icon = str(node.get(preferred) or "")
    if icon:
        return icon
    return str(node.get("icon_dark") or node.get("icon_light") or node.get("icon") or "")


def _chip_svg(
    shape: str,
    radius: float,
    fill: str,
    stroke: str,
    stroke_width: float,
) -> str:
    common = (
        f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}" '
        f'filter="url(#logo-shadow)"'
    )
    if shape == "square":
        side = radius * 2
        rx = radius * 0.22
        return (
            f'    <rect x="{-radius:.2f}" y="{-radius:.2f}" '
            f'width="{side:.2f}" height="{side:.2f}" rx="{rx:.2f}" {common} />\n'
        )
    if shape == "hexagon":
        outer = radius * 1.05
        height = outer * math.sqrt(3) / 2
        points = " ".join(
            [
                f"{outer:.2f},0",
                f"{outer / 2:.2f},{height:.2f}",
                f"{-outer / 2:.2f},{height:.2f}",
                f"{-outer:.2f},0",
                f"{-outer / 2:.2f},{-height:.2f}",
                f"{outer / 2:.2f},{-height:.2f}",
            ]
        )
        return f'    <polygon points="{points}" {common} />\n'
    if shape == "cookie":
        lobes = 9
        inner = radius * 0.84
        ctrl = radius * 1.16
        step = math.tau / lobes
        splay = step * 0.14
        start_angle = -math.pi / 2 - step / 2
        parts = []
        for i in range(lobes):
            a0 = start_angle + i * step
            a1 = start_angle + (i + 1) * step
            if i == 0:
                parts.append(
                    f"M{inner * math.cos(a0):.2f},{inner * math.sin(a0):.2f}"
                )
            cp1x = ctrl * math.cos(a0 + splay)
            cp1y = ctrl * math.sin(a0 + splay)
            cp2x = ctrl * math.cos(a1 - splay)
            cp2y = ctrl * math.sin(a1 - splay)
            ex = inner * math.cos(a1)
            ey = inner * math.sin(a1)
            parts.append(
                f"C{cp1x:.2f},{cp1y:.2f} {cp2x:.2f},{cp2y:.2f} {ex:.2f},{ey:.2f}"
            )
        parts.append("Z")
        return f'    <path d="{" ".join(parts)}" {common} />\n'
    return f'    <circle cx="0" cy="0" r="{radius:.2f}" {common} />\n'


def _render_node(
    node: Node,
    theme: dict[str, Any],
    px: float,
    py: float,
    radius: float,
    shape: str = "circle",
) -> str:
    name = _text(node.get("name", ""))
    chip = str(node.get("chip", "auto"))
    fill, stroke, stroke_width = _chip_fill(chip, theme)
    icon = _icon_for(node, theme)

    parts = [
        f'  <g class="logo-item" transform="translate({px:.1f}, {py:.1f})">\n',
        _chip_svg(shape, radius, fill, stroke, stroke_width),
    ]

    if icon:
        image_size = radius * 1.35
        half = image_size / 2
        parts.append(
            f'    <image href="{_attr(icon)}" x="{-half:.2f}" y="{-half:.2f}" '
            f'width="{image_size:.2f}" height="{image_size:.2f}" '
            f'preserveAspectRatio="xMidYMid meet"><title>{name}</title></image>\n'
        )
    else:
        letter = str(node.get("letter") or (str(node.get("name", "?"))[:1] or "?"))
        if chip == "transparent":
            text_fill = theme["ink"]
        elif chip == "dark":
            text_fill = "#f8fafc"
        else:
            text_fill = "#64748b"
        parts.append(
            f'    <text x="0" y="{radius * 0.28:.2f}" '
            f'font-family="ui-sans-serif, system-ui, sans-serif" '
            f'font-weight="bold" font-size="{radius * 0.72:.2f}" '
            f'text-anchor="middle" fill="{text_fill}">{_text(letter.upper())}</text>\n'
        )

    parts.append("  </g>\n")
    return "".join(parts)


# ---------------------------------------------------------------------------
# Decorations (mirrors libcloud/src/components/canvas/Decorations.tsx)
# ---------------------------------------------------------------------------


def _dots(width: int, height: int, line: str) -> str:
    return (
        f'  <defs>\n'
        f'    <pattern id="cloud-dots" width="28" height="28" patternUnits="userSpaceOnUse">\n'
        f'      <circle cx="1.5" cy="1.5" r="1.1" fill="{line}" opacity="0.7" />\n'
        f'    </pattern>\n'
        f'  </defs>\n'
        f'  <rect width="{width}" height="{height}" fill="url(#cloud-dots)" />\n'
    )


def _techy(width: int, height: int, line: str, accent: str) -> str:
    inset = 22
    arm = 30
    brackets = [
        f"M {inset} {inset + arm} V {inset} H {inset + arm}",
        f"M {width - inset - arm} {inset} H {width - inset} V {inset + arm}",
        f"M {inset} {height - inset - arm} V {height - inset} H {inset + arm}",
        f"M {width - inset - arm} {height - inset} H {width - inset} V {height - inset - arm}",
    ]
    lines = [56 + index * 72 for index in range(max(0, (height - 80) // 72))]
    ticks = [64 + index * 96 for index in range(max(0, (width - 80) // 96))]

    parts = ['  <g aria-hidden="true">\n']
    for y in lines:
        parts.append(
            f'    <line x1="{inset}" x2="{width - inset}" y1="{y}" y2="{y}" '
            f'stroke="{line}" stroke-width="1" opacity="0.22" />\n'
        )
    for x in ticks:
        parts.append(
            f'    <line x1="{x}" x2="{x}" y1="{inset}" y2="{inset + 5}" '
            f'stroke="{line}" stroke-width="1" opacity="0.7" />\n'
        )
    for path in brackets:
        parts.append(
            f'    <path d="{path}" fill="none" stroke="{accent}" '
            f'stroke-width="1" opacity="0.55" />\n'
        )
    parts.append("  </g>\n")
    return "".join(parts)


def _space(width: int, height: int, seed: str, ink: str, line: str) -> str:
    random = _mulberry32(_hash_seed(seed))
    parts = ['  <g aria-hidden="true">\n']
    for _ in range(70):
        x = random() * width
        y = random() * height
        radius = 0.6 + random() * 1.2
        opacity = 0.15 + random() * 0.45
        parts.append(
            f'    <circle cx="{x:.2f}" cy="{y:.2f}" r="{radius:.2f}" '
            f'fill="{ink}" opacity="{opacity:.3f}" />\n'
        )
    radius = min(width, height)
    parts.append(
        f'    <circle cx="{width / 2:.1f}" cy="{height / 2:.1f}" r="{radius * 0.28:.1f}" '
        f'fill="none" stroke="{line}" stroke-width="1" opacity="0.5" />\n'
    )
    parts.append(
        f'    <circle cx="{width / 2:.1f}" cy="{height / 2:.1f}" r="{radius * 0.42:.1f}" '
        f'fill="none" stroke="{line}" stroke-width="1" opacity="0.3" />\n'
    )
    parts.append("  </g>\n")
    return "".join(parts)


# ---------------------------------------------------------------------------
# Edges (mirrors libcloud/src/lib/edges.ts)
# ---------------------------------------------------------------------------


def _build_edges(geoms: dict[str, tuple[float, float]]) -> list[tuple[str, str]]:
    ids = list(geoms)
    if len(ids) < 2:
        return []

    degree = {node_id: 0 for node_id in ids}
    seen: set[str] = set()
    edges: list[tuple[str, str]] = []

    def add_edge(a: str, b: str) -> None:
        key = f"{a}|{b}" if a < b else f"{b}|{a}"
        if key in seen:
            return
        if degree[a] >= 3 or degree[b] >= 3:
            return
        seen.add(key)
        degree[a] += 1
        degree[b] += 1
        edges.append((a, b))

    for a in ids:
        ax, ay = geoms[a]
        first: str | None = None
        second: str | None = None
        first_dist = math.inf
        second_dist = math.inf
        for b in ids:
            if b == a:
                continue
            bx, by = geoms[b]
            dist_sq = (ax - bx) ** 2 + (ay - by) ** 2
            if dist_sq < first_dist:
                second, second_dist = first, first_dist
                first, first_dist = b, dist_sq
            elif dist_sq < second_dist:
                second, second_dist = b, dist_sq
        if first is not None:
            add_edge(a, first)
        if second is not None:
            add_edge(a, second)

    return edges


def _edges_svg(geoms: dict[str, tuple[float, float]], muted: str) -> str:
    edges = _build_edges(geoms)
    if not edges:
        return ""
    parts = ['  <g aria-hidden="true">\n']
    for a, b in edges:
        ax, ay = geoms[a]
        bx, by = geoms[b]
        mid_x = (ax + bx) / 2
        mid_y = (ay + by) / 2
        dx = bx - ax
        dy = by - ay
        path = (
            f"M {ax:.1f} {ay:.1f} Q {mid_x - dy * 0.12:.1f} "
            f"{mid_y + dx * 0.12:.1f} {bx:.1f} {by:.1f}"
        )
        parts.append(
            f'    <path d="{path}" fill="none" stroke="{muted}" '
            f'stroke-width="1.2" opacity="0.5" />\n'
        )
    parts.append("  </g>\n")
    return "".join(parts)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def render_scene(
    scene: Scene,
    theme_id: str | None = None,
    size_id: str | None = None,
    sort_by: str | None = None,
    max_logos: int | None = None,
    shape: str | None = None,
) -> str:
    """Render ``scene`` as a standalone SVG for the requested variant."""
    theme_key = resolve_theme(theme_id)
    size_key = resolve_size(size_id)
    sort_key = resolve_sort(sort_by)
    shape_key = resolve_shape(shape)
    theme = THEMES[theme_key]
    width, height = SIZES[size_key]

    canvas = scene.get("canvas") or {}
    base_width = int(canvas.get("width") or width)
    base_height = int(canvas.get("height") or height)
    base_min = max(1, min(base_width, base_height))

    scale = min(width / max(base_width, 1), height / max(base_height, 1))
    offset_x = (width - base_width * scale) / 2
    offset_y = (height - base_height * scale) / 2

    nodes = list(scene.get("nodes") or [])
    ordered = _ordered_nodes(nodes, sort_key)
    if max_logos is not None:
        ordered = ordered[: max(1, int(max_logos))]

    counts = [int(node.get("count", 0)) for node in ordered] or [0]
    min_count = min(counts)
    max_count = max(counts)

    geoms: dict[str, tuple[float, float]] = {}
    rendered_nodes: list[str] = []
    for index, node in enumerate(ordered):
        x = float(node.get("x") or 0.0)
        y = float(node.get("y") or 0.0)
        px = offset_x + x * base_width * scale
        py = offset_y + y * base_height * scale
        radius = _logo_radius(
            int(node.get("count", 0)),
            min_count,
            max_count,
            len(ordered),
            sort_key,
        ) * scale

        node_id = str(node.get("slug") or node.get("name") or index)
        if node_id in geoms:
            node_id = f"{node_id}#{index}"
        geoms[node_id] = (px, py)
        rendered_nodes.append(_render_node(node, theme, px, py, radius, shape_key))

    decorations = theme["decorations"]
    if decorations == "dots":
        decor_svg = _dots(width, height, theme["line"])
    elif decorations == "techy":
        decor_svg = _techy(width, height, theme["line"], theme["accent"])
    elif decorations == "stars":
        decor_svg = _space(width, height, str(scene.get("seed") or ""), theme["ink"], theme["line"])
    else:
        decor_svg = ""

    edge_svg = _edges_svg(geoms, theme["muted"]) if decorations == "edges" else ""

    if theme["dark"]:
        filter_svg = (
            f'    <filter id="logo-shadow" x="-30%" y="-30%" width="160%" height="160%">\n'
            f'      <feDropShadow dx="0" dy="0" stdDeviation="4" '
            f'flood-color="#94a3b8" flood-opacity="0.16" result="glow" />\n'
            f'      <feDropShadow dx="0" dy="4" stdDeviation="5" '
            f'flood-color="#000000" flood-opacity="{theme["shadow_opacity"]}" result="shadow" />\n'
            f'      <feMerge>\n'
            f'        <feMergeNode in="glow" />\n'
            f'        <feMergeNode in="shadow" />\n'
            f'        <feMergeNode in="SourceGraphic" />\n'
            f'      </feMerge>\n'
            f'    </filter>\n'
        )
    else:
        filter_svg = (
            f'    <filter id="logo-shadow" x="-30%" y="-30%" width="160%" height="160%">\n'
            f'      <feDropShadow dx="0" dy="4" stdDeviation="5" '
            f'flood-opacity="{theme["shadow_opacity"]}" />\n'
            f'    </filter>\n'
        )

    return (
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'xmlns="http://www.w3.org/2000/svg" '
        f'style="display: block; margin: auto; max-width: 100%; height: auto;">\n'
        f'  <defs>\n{filter_svg}  </defs>\n'
        f'  <rect width="{width}" height="{height}" fill="{theme["canvas"]}" />\n'
        f"{decor_svg}"
        f"{edge_svg}"
        f'  <g class="logo-layer">\n{"".join(rendered_nodes)}  </g>\n'
        f"</svg>"
    )
