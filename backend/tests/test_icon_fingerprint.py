import base64
import struct
import zlib

from app.services.icon_fingerprint import fingerprints_close, icon_fingerprint


def _png(width, height, pixel_fn, level=9):
    raw = b""
    for y in range(height):
        raw += b"\x00" + b"".join(bytes(pixel_fn(x, y)) for x in range(width))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    data = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, level))
        + chunk(b"IEND", b"")
    )
    return "data:image/png;base64," + base64.b64encode(data).decode()


def _disc(x, y):
    return (30, 100, 220, 255) if (x - 16) ** 2 + (y - 16) ** 2 < 100 else (255, 255, 255, 255)


def test_same_logo_reencoded_groups_together():
    a = _png(32, 32, _disc, level=9)
    b = _png(32, 32, _disc, level=1)
    assert a != b
    assert icon_fingerprint(a) == icon_fingerprint(b)
    assert fingerprints_close(icon_fingerprint(a), icon_fingerprint(b))


def test_flat_distinct_colours_do_not_merge():
    white = _png(32, 32, lambda x, y: (255, 255, 255, 255))
    black = _png(32, 32, lambda x, y: (0, 0, 0, 255))
    # dHash alone is all-zero for both; the colour bucket must separate them.
    assert not fingerprints_close(icon_fingerprint(white), icon_fingerprint(black))
    assert not fingerprints_close(icon_fingerprint(white), icon_fingerprint(_png(32, 32, _disc)))


def test_svg_fingerprint_ignores_formatting():
    def svg(text):
        return "data:image/svg+xml;base64," + base64.b64encode(text.encode()).decode()

    a = svg('<svg viewBox="0 0 10 10"><path d="M0 0L10 10"/></svg>')
    b = svg('<svg   viewBox="0 0 10 10" >\n<path  d="M0 0L10 10" /></svg>')
    c = svg('<svg viewBox="0 0 10 10"><path d="M0 10L10 0"/></svg>')
    assert icon_fingerprint(a) == icon_fingerprint(b)
    assert not fingerprints_close(icon_fingerprint(a), icon_fingerprint(c))


def test_unparseable_uri_has_no_fingerprint():
    assert icon_fingerprint("") is None
    assert icon_fingerprint("not-a-data-uri") is None
    assert fingerprints_close(None, icon_fingerprint("data:image/png;base64,eA==")) is False
