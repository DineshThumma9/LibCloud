import logging
import time
from typing import Callable, Optional
import httpx
from app.config import settings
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

    @staticmethod
    def _content_length(headers) -> Optional[int]:
        raw = (headers or {}).get("content-length")
        if raw is None:
            raw = (headers or {}).get("Content-Length")
        if raw is None:
            return None
        try:
            return int(raw)
        except (TypeError, ValueError):
            return None

    async def _get_bounded(
        self,
        url: str,
        *,
        max_bytes: int,
        follow_redirects: bool = True,
        headers: Optional[dict] = None,
        timeout: Optional[float] = None,
    ) -> Optional[httpx.Response]:
        """GET a URL without buffering more than max_bytes into memory.

        Production clients expose ``stream`` so oversized bodies are aborted
        mid-transfer. Simple clients/test doubles that only implement ``get``
        fall back to a normal request with a post-hoc size check.
        """
        max_bytes = max(1, int(max_bytes))
        kwargs = {"headers": headers, "follow_redirects": follow_redirects}
        if timeout is not None:
            kwargs["timeout"] = timeout
        stream = getattr(self.client, "stream", None)
        # An instance-level ``get`` means the caller is a test double; prefer
        # its mocked get() over hitting the network through stream().
        if stream is None or "get" in getattr(self.client, "__dict__", {}):
            res = await self.client.get(url, **kwargs)
            if res is None:
                return None
            if len(getattr(res, "content", b"") or b"") > max_bytes:
                log.debug("Response too large (> %d bytes): %s", max_bytes, url)
                return None
            return res

        async with stream("GET", url, **kwargs) as res:
            # Redirect/error bodies are not needed; keep only status and headers.
            if res.status_code != 200:
                return httpx.Response(
                    res.status_code,
                    headers=res.headers,
                    request=getattr(res, "request", None),
                    content=b"",
                )
            declared = self._content_length(res.headers)
            if declared is not None and declared > max_bytes:
                log.debug("Response too large (> %d bytes): %s", max_bytes, url)
                return None
            chunks: list[bytes] = []
            total = 0
            async for chunk in res.aiter_bytes():
                total += len(chunk)
                if total > max_bytes:
                    log.debug("Response too large (> %d bytes): %s", max_bytes, url)
                    return None
                chunks.append(chunk)
            return httpx.Response(
                res.status_code,
                headers=res.headers,
                request=getattr(res, "request", None),
                content=b"".join(chunks),
            )

    async def _get(self, url: str) -> Optional[httpx.Response]:
        return await self._get_bounded(
            url,
            max_bytes=settings.max_image_bytes,
            follow_redirects=True,
        )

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
