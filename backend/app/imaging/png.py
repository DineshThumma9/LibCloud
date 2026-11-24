import struct
import zlib
from typing import Optional


def png_pixels(content: bytes) -> Optional[tuple[int, int, int, bytes]]:
    """Decode raw PNG bytes into (width, height, color_type, reconstructed_pixel_bytes).

    Parses PNG IHDR/IDAT chunks, uncompresses the zlib stream, and undoes
    the standard PNG filter algorithms (Sub, Up, Average, Paeth) for 8-bit RGB/RGBA images.
    """
    if not content.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    pos = 8
    ihdr = None
    chunks = []
    while pos + 8 <= len(content):
        length = struct.unpack(">I", content[pos : pos + 4])[0]
        kind = content[pos + 4 : pos + 8]
        body = content[pos + 8 : pos + 8 + length]
        if kind == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            chunks.append(body)
        pos += 12 + length
    if not ihdr or not chunks:
        return None
    width, height, depth, color_type, _, _, interlace = ihdr
    if depth != 8 or color_type not in (2, 6) or interlace != 0:
        return None
    bpp = 3 if color_type == 2 else 4
    stride = width * bpp
    try:
        raw = zlib.decompress(b"".join(chunks))
    except zlib.error:
        return None
    if len(raw) < height * (stride + 1):
        return None
    out = bytearray(height * stride)
    prev = bytearray(stride)
    pos = 0
    for y in range(height):
        filter_type = raw[pos]
        pos += 1
        row = bytearray(raw[pos : pos + stride])
        pos += stride
        if filter_type == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 255
        elif filter_type == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 255
        elif filter_type == 3:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prev[i]) >> 1)) & 255
        elif filter_type == 4:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                up = prev[i]
                up_left = prev[i - bpp] if i >= bpp else 0
                p = left + up - up_left
                pa = abs(p - left)
                pb = abs(p - up)
                pc = abs(p - up_left)
                predictor = left if (pa <= pb and pa <= pc) else (up if pb <= pc else up_left)
                row[i] = (row[i] + predictor) & 255
        elif filter_type != 0:
            return None
        out[y * stride : (y + 1) * stride] = row
        prev = row
    return width, height, color_type, bytes(out)


def same_png_pixels(a: bytes, b: bytes) -> bool:
    """Compare two image byte arrays for pixel identity."""
    if a == b:
        return True
    try:
        left = png_pixels(a)
        right = png_pixels(b)
    except Exception:
        return False
    return left is not None and left == right
