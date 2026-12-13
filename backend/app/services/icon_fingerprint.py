"""Perceptual fingerprints for icon URIs, stdlib-only.

The offline detector (`ml/icon_phash.py`) used Pillow; the runtime cannot.
This module reuses the app's own pure-python PNG decoder
(`app/imaging/png.py`, already used for pixel validation) to compute a
64-bit dHash that is stable across re-encoding, resizing, and PNG
compression differences, so the *same logo served as different files*
still groups together. SVGs fingerprint by their normalised path data.

Thresholds follow the offline findings: identical fingerprints always
group; Hamming distance 1 groups in ML-active mode; larger distances do
not (distinct circular logos collide at distance 2+).
"""

from __future__ import annotations

import base64
import hashlib
import re
from typing import Optional
from urllib.parse import unquote

from app.imaging.png import png_pixels

PHASH_MAX_DISTANCE = 1


def decode_data_uri(icon_uri: str) -> Optional[tuple[str, bytes]]:
    if not icon_uri or not icon_uri.startswith("data:") or "," not in icon_uri:
        return None
    head, raw = icon_uri.split(",", 1)
    mime = head[5:].split(";")[0].strip().lower()
    try:
        if ";base64" in head:
            data = base64.b64decode(raw + "=" * (-len(raw) % 4))
        else:
            data = unquote(raw).encode("utf-8")
    except Exception:
        return None
    return mime, data


def _png_dhash(data: bytes) -> Optional[str]:
    decoded = png_pixels(data)
    if decoded is None:
        return None
    width, height, color_type, pixels = decoded
    bpp = 3 if color_type == 2 else 4

    # Downsample to at most 128px on the long side (nearest neighbour),
    # then box-average into a 9x8 luminance grid, flattening alpha onto
    # white first -- transparent icons otherwise hash as all-black.
    step = max(1, max(width, height) // 128)

    def lum_at(x: int, y: int) -> float:
        off = (y * width + x) * bpp
        r, g, b = pixels[off], pixels[off + 1], pixels[off + 2]
        if bpp == 4:
            a = pixels[off + 3] / 255.0
            r = r * a + 255 * (1 - a)
            g = g * a + 255 * (1 - a)
            b = b * a + 255 * (1 - a)
        return 0.299 * r + 0.587 * g + 0.114 * b

    grid: list[list[float]] = []
    for gy in range(8):
        row: list[float] = []
        y0, y1 = gy * height // 8, max(gy * height // 8 + 1, (gy + 1) * height // 8)
        for gx in range(9):
            x0, x1 = gx * width // 9, max(gx * width // 9 + 1, (gx + 1) * width // 9)
            total, n = 0.0, 0
            y = y0
            while y < y1:
                x = x0
                while x < x1:
                    total += lum_at(x, y)
                    n += 1
                    x += step
                y += step
            row.append(total / max(1, n))
        grid.append(row)

    bits = 0
    for gy in range(8):
        for gx in range(8):
            bits = (bits << 1) | (1 if grid[gy][gx] > grid[gy][gx + 1] else 0)

    # dHash is all-zero for any flat image (solid, halves), so carry a coarse
    # average-colour bucket alongside it; closeness requires both to agree.
    tr = tg = tb = n = 0
    y = 0
    while y < height:
        x = 0
        while x < width:
            off = (y * width + x) * bpp
            r, g, b = pixels[off], pixels[off + 1], pixels[off + 2]
            if bpp == 4:
                a = pixels[off + 3] / 255.0
                r = int(r * a + 255 * (1 - a))
                g = int(g * a + 255 * (1 - a))
                b = int(b * a + 255 * (1 - a))
            tr += r
            tg += g
            tb += b
            n += 1
            x += step
        y += step
    avg = (tr // max(1, n), tg // max(1, n), tb // max(1, n))
    return f"{bits:016x}:{(avg[0] >> 4):x}{(avg[1] >> 4):x}{(avg[2] >> 4):x}"


def _svg_fingerprint(text: str) -> str:
    cleaned = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    cleaned = re.sub(r"<\?.*?\?>", "", cleaned, flags=re.S)
    cleaned = re.sub(r"<!DOCTYPE[^>]*>", "", cleaned, flags=re.I)
    viewbox = re.search(r'viewBox="([^"]+)"', cleaned)
    paths = re.findall(r'\bd="([^"]+)"', cleaned)
    basis = (viewbox.group(1) if viewbox else "") + "|" + "|".join(
        re.sub(r"\s+", " ", p).strip() for p in paths
    )
    if not paths:
        basis = re.sub(r"\s+", " ", cleaned).strip()
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def icon_fingerprint(icon_uri: str) -> Optional[tuple[str, str]]:
    """(kind, fingerprint) for near-duplicate grouping, or None.

    kind is ``png`` (dHash hex), ``svg`` (normalised path hash), or
    ``bytes`` (raw digest fallback for formats we cannot parse).
    """
    decoded = decode_data_uri(icon_uri or "")
    if decoded is None:
        return None
    mime, data = decoded
    if mime == "image/png" or data.startswith(b"\x89PNG\r\n\x1a\n"):
        hashed = _png_dhash(data)
        if hashed:
            return ("png", hashed)
    if mime == "image/svg+xml" or data.lstrip()[:5] == b"<?xml" or b"<svg" in data[:512]:
        return ("svg", _svg_fingerprint(data.decode("utf-8", errors="ignore")))
    return ("bytes", hashlib.sha256(data).hexdigest())


def fingerprints_close(a: Optional[tuple[str, str]], b: Optional[tuple[str, str]]) -> bool:
    if not a or not b or a[0] != b[0]:
        return False
    if a[1] == b[1]:
        return True
    if a[0] != "png":
        return False
    try:
        ha, _, ca = a[1].partition(":")
        hb, _, cb = b[1].partition(":")
        distance = bin(int(ha, 16) ^ int(hb, 16)).count("1")
    except ValueError:
        return False
    if distance > PHASH_MAX_DISTANCE:
        return False
    if ca and cb and len(ca) == len(cb) == 3:
        return all(abs(int(x, 16) - int(y, 16)) <= 1 for x, y in zip(ca, cb))
    return True


def hamming(a: str, b: str) -> int:
    return bin(int(a.split(":")[0], 16) ^ int(b.split(":")[0], 16)).count("1")
