import logging
import time
from typing import Callable, Optional
import httpx
from app.imaging import ImageProcessor
from app.reporting.attempts import record_attempt

log = logging.getLogger(__name__)

GOOGLE_FAVICON_URL = (
    "https://t1.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON"
    "&fallback_opts=TYPE,SIZE,URL&url=https://{domain}&size=128"
)


class BaseStrategy:
    #: Label used by the per-attempt telemetry. Subclasses override it.
    attempt_source = "http"

    def __init__(
        self,
        client: httpx.AsyncClient,
        processor: ImageProcessor,
        url_cache: Optional[dict[str, str]] = None,
    ):
         
        self.client = client
        self.processor = processor
        self.url_cache = url_cache if url_cache is not None else {}
        self.accept_image: Callable[[str, str], bool] = lambda icon, url: True

    def _record_attempt(
        self,
        url: str,
        status: str,
        validation_reason: str = "",
        elapsed_ms: int = 0,
        source: Optional[str] = None,
    ) -> None:
        record_attempt(
            source or self.attempt_source,
            url=url,
            status=status,
            validation_reason=validation_reason,
            elapsed_ms=elapsed_ms,
        )

    async def _get(self, url: str) -> Optional[httpx.Response]:
        return await self.client.get(url, follow_redirects=True)

    async def _fetch_image(self, url: str) -> Optional[str]:
        """Fetch image bytes and return as base64 data URI via ImageProcessor with URL caching."""
        if url in self.url_cache:
            self._record_attempt(url, "cache_hit")
            log.info("⚡ [Cache HIT: Image URL] %s", url)
            icon = self.url_cache[url]
            return icon if self.accept_image(icon, url) else None
        started = time.perf_counter()
        res = None
        try:
            res = await self._get(url)
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            if res and res.status_code == 200 and len(res.content) > 0:
                ct = res.headers.get("content-type", "").lower()
                validation = self.processor.validate_image(res.content, ct)
                self._record_attempt(
                    url,
                    str(res.status_code),
                    "" if validation.is_valid else validation.reason,
                    elapsed_ms,
                )
                data_uri = self.processor.to_data_uri(
                    res.content,
                    mime=ct,
                    source=url,
                    validation=validation,
                )
                if data_uri:
                    self.url_cache[url] = data_uri
                    return data_uri if self.accept_image(data_uri, url) else None
            else:
                if res is None:
                    status = "no_response"
                elif res.status_code == 200:
                    status = "empty"
                else:
                    status = str(res.status_code)
                self._record_attempt(url, status, elapsed_ms=elapsed_ms)
            if res:
                log.debug("HTTP %d for image: %s", res.status_code, url)
        except Exception as e:
            self._record_attempt(
                url,
                "exception",
                elapsed_ms=int((time.perf_counter() - started) * 1000),
            )
            log.debug("Failed fetching image from %s: %s", url, e)
        return None

    async def _fetch_json(self, url: str, headers: Optional[dict] = None) -> Optional[dict]:
        """Fetch JSON data from package registries."""
        started = time.perf_counter()
        source = f"{self.attempt_source}_json"
        try:
            res = await self.client.get(url, headers=headers, follow_redirects=True)
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            if res.status_code == 200:
                try:
                    payload = res.json()
                except Exception:
                    self._record_attempt(
                        url, "invalid_json", elapsed_ms=elapsed_ms, source=source
                    )
                    log.debug("Invalid JSON from %s", url)
                    return None
                self._record_attempt(url, "200", elapsed_ms=elapsed_ms, source=source)
                return payload
            self._record_attempt(
                url, str(res.status_code), elapsed_ms=elapsed_ms, source=source
            )
            log.debug("HTTP %d for registry JSON: %s", res.status_code, url)
        except Exception as e:
            self._record_attempt(
                url,
                "exception",
                elapsed_ms=int((time.perf_counter() - started) * 1000),
                source=source,
            )
            log.debug("Failed fetching JSON from %s: %s", url, e)
        return None
