import hashlib
import struct

# Sphinx/Read the Docs serve this generic "building" favicon when a docs site
# has no custom icon. Hashes cover the original ICO and Google's favicon proxy
# PNG conversions (16, 24, and 32 px).
_DEFAULT_FAVICON_HASHES = {
    "4572d525a087c261031a23447de6eaaa37e399bd8283f6aaed7f1f23a66c9efd",
    "18a50089a978a01e9e19b67cfedbffe2f837a38a6a50d8dcaac7b3b51fe114b6",
    "038d03f0b9dd9506fe2408ac2ee534c98876ffc95f61978275f85f285c880050",
    "000433a08e62149bd582f327c170254df0f312d2d3f4c4b88058278a7d3db4b6",
}


class ValidationResult(tuple):
    """
    Tuple representing (is_valid, reason).
    Unpacks as 2 items (is_valid, reason) for backwards compatibility with tests,
    while also exposing .mime_type, .is_valid, and .reason attributes.
    """

    def __new__(cls, is_valid: bool, reason: str, mime_type: str = ""):
        obj = super().__new__(cls, (is_valid, reason))
        obj.is_valid = is_valid
        obj.reason = reason
        obj.mime_type = mime_type
        return obj


def validate_image_bytes(content: bytes, mime_type: str = "") -> ValidationResult:
    """
    Validates image bytes. Returns ValidationResult(is_valid, reason, mime_type).
    Checks file signatures (magic bytes), minimum size, and SVG structure.
    """
    if not content or len(content) < 40:
        return ValidationResult(False, "file_too_small_or_empty", "")

    # Reject HTML error pages masked as 200 OK
    header = content[:1024].lower()
    if b"<!doctype html" in header or b"<html" in header:
        return ValidationResult(False, "is_html_page_not_image", "")

    if hashlib.sha256(content).hexdigest() in _DEFAULT_FAVICON_HASHES:
        return ValidationResult(False, "rejected_default_placeholder_favicon", "")

    # SVG Validation
    if b"<svg" in header or "svg" in mime_type:
        text = content.decode("utf-8", errors="ignore").lower()
        if "<svg" not in text:
            return ValidationResult(False, "malformed_svg_missing_svg_tag", "")
        if "</svg>" not in text and "/>" not in text:
            return ValidationResult(False, "malformed_svg_unclosed", "")
        return ValidationResult(True, "valid_svg", "image/svg+xml")

    # PNG Validation
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        if len(content) < 24:
            return ValidationResult(False, "corrupt_png_header", "")
        try:
            width, height = struct.unpack(">II", content[16:24])
            if width <= 2 and height <= 2:
                return ValidationResult(False, f"rejected_tracking_pixel_{width}x{height}", "")
            aspect = max(width, height) / max(min(width, height), 1)
            if (width >= 600 and aspect > 1.6) or aspect > 4.5:
                return ValidationResult(False, f"rejected_banner_aspect_ratio_{width}x{height}", "")
            return ValidationResult(True, f"valid_png_{width}x{height}", "image/png")
        except Exception:
            return ValidationResult(True, "valid_png", "image/png")

    # ICO Validation
    if content.startswith(b"\x00\x00\x01\x00"):
        return ValidationResult(True, "valid_ico", "image/x-icon")

    # JPEG Validation
    if content.startswith(b"\xff\xd8\xff"):
        return ValidationResult(True, "valid_jpeg", "image/jpeg")

    # WebP Validation
    if content.startswith(b"RIFF") and b"WEBP" in content[8:16]:
        return ValidationResult(True, "valid_webp", "image/webp")

    return ValidationResult(False, "unknown_unsupported_format", "")
