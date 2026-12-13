import base64
import logging
from typing import Optional

from app.imaging.png import png_pixels, same_png_pixels
from app.imaging.validation import ValidationResult, validate_image_bytes

log = logging.getLogger(__name__)


class ImageProcessor:
    def __init__(self):
        self.validation_failures: list[dict] = []
        self._seen_validation_failures: set[str] = set()

    @staticmethod
    def validate_image(content: bytes, mime_type: str = "") -> ValidationResult:
        return validate_image_bytes(content, mime_type)

    @staticmethod
    def _png_pixels(content: bytes) -> Optional[tuple[int, int, int, bytes]]:
        return png_pixels(content)

    @classmethod
    def same_pixels(cls, a: bytes, b: bytes) -> bool:
        return same_png_pixels(a, b)

    def to_data_uri(
        self,
        content: bytes,
        mime: str = "",
        source: str = "",
        validation: Optional[ValidationResult] = None,
    ) -> Optional[str]:
        val = validation or self.validate_image(content, mime)
        if not val.is_valid:
            log.info("Validation rejected image from %s: %s", source, val.reason)
            if source and source not in self._seen_validation_failures:
                self._seen_validation_failures.add(source)
                self.validation_failures.append({
                    "url": source,
                    "reason": val.reason,
                    "size_bytes": len(content),
                })
            return None
        detected_mime = val.mime_type or (mime if mime.startswith("image/") else "image/png")
        b64 = base64.b64encode(content).decode("utf-8")
        return f"data:{detected_mime};base64,{b64}"
