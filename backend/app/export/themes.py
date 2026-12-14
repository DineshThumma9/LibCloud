"""Server-side mirror of the frontend presets.

Keep these values in sync with ``libcloud/src/lib/presets.ts``. The scene
renderer is deliberately data-driven: a share is a layout snapshot, and a
theme is only a token swap over that snapshot.
"""

from typing import Any

THEMES: dict[str, dict[str, Any]] = {
    "paper": {
        "dark": False,
        "canvas": "#f7f3ea",
        "surface": "#fffdf7",
        "line": "#d8d2c4",
        "ink": "#1c1917",
        "muted": "#78716c",
        "accent": "#c2410c",
        "accent_ink": "#fff7ed",
        "decorations": "dots",
        "shadow_opacity": 0.14,
    },
    "ink": {
        "dark": True,
        "canvas": "#0c0d0f",
        "surface": "#14161a",
        "line": "#262a31",
        "ink": "#e7e5e4",
        "muted": "#8b8f98",
        "accent": "#d7ff3f",
        "accent_ink": "#11130a",
        "decorations": "none",
        "shadow_opacity": 0.30,
    },
    "graph": {
        "dark": True,
        "canvas": "#0b1220",
        "surface": "#101a2e",
        "line": "#233250",
        "ink": "#e2e8f0",
        "muted": "#8190aa",
        "accent": "#34d399",
        "accent_ink": "#06251b",
        "decorations": "edges",
        "shadow_opacity": 0.28,
    },
    "techy": {
        "dark": True,
        "canvas": "#0f1211",
        "surface": "#171b19",
        "line": "#2c342f",
        "ink": "#dbe4dd",
        "muted": "#839089",
        "accent": "#f5a524",
        "accent_ink": "#1a1205",
        "decorations": "techy",
        "shadow_opacity": 0.24,
    },
    "space": {
        "dark": True,
        "canvas": "#0a0f24",
        "surface": "#111a35",
        "line": "#253154",
        "ink": "#e6e9f5",
        "muted": "#8a93b5",
        "accent": "#a78bfa",
        "accent_ink": "#150d2b",
        "decorations": "stars",
        "shadow_opacity": 0.32,
    },
}

SIZES: dict[str, tuple[int, int]] = {
    "web": (1400, 900),
    "readme": (920, 540),
    "social": (1200, 630),
}

# Chip shape is a display choice, independent of the theme.
CHIP_SHAPES = ("circle", "square", "hexagon", "cookie")

DEFAULT_THEME = "paper"
DEFAULT_SIZE = "web"
DEFAULT_SORT = "most-used"
DEFAULT_SHAPE = "circle"

# Plate colours mirrored from ``libcloud/src/lib/color.ts``.
PLATE_ON_DARK = "#f1f5f9"
PLATE_ON_LIGHT = "#ffffff"
PLATE_DARK = "#111827"


def resolve_theme(theme: str | None) -> str:
    return theme if theme in THEMES else DEFAULT_THEME


def resolve_size(size: str | None) -> str:
    return size if size in SIZES else DEFAULT_SIZE


def resolve_sort(sort: str | None) -> str:
    if sort in ("most-used", "least-used", "balanced"):
        return sort
    return DEFAULT_SORT


def resolve_shape(shape: str | None) -> str:
    return shape if shape in CHIP_SHAPES else DEFAULT_SHAPE
