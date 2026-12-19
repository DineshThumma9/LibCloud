import asyncio
import ipaddress
import logging
import re
import socket
import struct
import time
from typing import Optional
from urllib.parse import urljoin, urlparse
import httpx
from bs4 import BeautifulSoup
from app.config import settings
from app.constants import is_generic_host
from app.sources.base import BaseStrategy, GOOGLE_FAVICON_URL

log = logging.getLogger(__name__)

# Bound favicon probing so a logo wall on a landing page cannot fan out into
# dozens of fetches (or surface a customer's logo instead of the brand).
MAX_FAVICON_CANDIDATES = 8
_MAX_CANDIDATES_EXAMINED = 24

# Candidate source priorities: navbar/head icons beat body <img> guesses.
_CAND_NAVBAR = 0
_CAND_LINK_ICON = 1
_CAND_META = 2
_CAND_BODY_IMG = 3


def _png_dimensions(raw: bytes) -> Optional[tuple[int, int]]:
    """Read PNG width/height from the 24-byte signature + IHDR prefix only."""
    if len(raw) < 24 or raw[:8] != b"\x89PNG\r\n\x1a\n" or raw[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", raw[16:24])


class SSRFBlockedError(Exception):
    """Raised when an outbound HTTP request targets a private or internal address."""
    pass


class FaviconStrategy(BaseStrategy):
    attempt_source = "favicon"

    favicon_url: str = GOOGLE_FAVICON_URL

    async def _is_safe_host(self, host: str) -> bool:
        if not host:
            return False
        h = host.strip()
        # Parse bracketed IPv6 e.g. [fe80::1]:8080 or [::1]
        if h.startswith("[") and "]" in h:
            h = h[1:h.index("]")].strip()
        elif h.count(":") == 1:
            # IPv4 or domain with port, e.g. 127.0.0.1:8000 or example.com:443
            h = h.split(":", 1)[0].strip()
        else:
            h = h.strip("[]")

        h = h.lower()
        if not h:
            return False

        # Check raw IP addresses (IPv4 or IPv6, including zoned link-local like fe80::1%eth0)
        raw_ip = h.split("%", 1)[0]
        try:
            ipaddress.ip_address(raw_ip)
            return False  # Reject all raw IP addresses
        except ValueError:
            if "%" in h:
                return False

        # Check integer or hex IP addresses (e.g. 2130706433 or 0x7f000001)
        if h.isdigit():
            try:
                ipaddress.ip_address(int(h))
                return False
            except ValueError:
                pass
        if h.startswith("0x") or h.startswith("0X"):
            try:
                ipaddress.ip_address(int(h, 16))
                return False
            except ValueError:
                pass

        if h in ("localhost", "metadata.google.internal", "metadata", "instance-data"):
            return False
        if h.endswith((".localhost", ".local", ".internal", ".lan", ".corp", ".home.arpa")):
            return False

        # Check DNS resolution off the event loop and reject any non-global address.
        # Fail closed: if the host cannot be resolved, there is nothing to fetch.
        try:
            infos = await asyncio.to_thread(socket.getaddrinfo, h, None)
        except OSError:
            return False

        for info in infos:
            ip_str = str(info[4][0]).split("%", 1)[0]
            try:
                resolved_ip = ipaddress.ip_address(ip_str)
            except ValueError:
                return False
            if not resolved_ip.is_global:
                return False

        return True

    async def _safe_get(
        self,
        url: str,
        max_redirects: int = 3,
        max_bytes: Optional[int] = None,
    ) -> Optional[httpx.Response]:
        limit = settings.max_image_bytes if max_bytes is None else max_bytes
        current_url = url
        for _ in range(max_redirects + 1):
            parsed = urlparse(current_url)
            host = parsed.hostname or ""
            if not await self._is_safe_host(host):
                raise SSRFBlockedError(f"Unsafe target host: {host}")

            r = await self._get_bounded(
                current_url,
                max_bytes=limit,
                follow_redirects=False,
            )
            if r is None:
                return None
            if r.status_code in (301, 302, 303, 307, 308):
                loc = r.headers.get("location")
                if not loc:
                    return None
                next_url = urljoin(current_url, loc)
                next_parsed = urlparse(next_url)
                if next_parsed.scheme not in ("http", "https"):
                    raise SSRFBlockedError(f"Unsafe scheme in redirect: {next_parsed.scheme}")
                if not await self._is_safe_host(next_parsed.hostname or ""):
                    raise SSRFBlockedError(f"Unsafe redirect host: {next_parsed.hostname}")
                current_url = next_url
                continue
            return r
        return None

    async def _get(self, url: str) -> Optional[httpx.Response]:
        """Route image fetches through _safe_get to prevent redirect SSRF."""
        return await self._safe_get(url)

    async def resolve_domain(self, domain: str, pkg_name: str = "") -> Optional[tuple[str, str, str]]:
        if not domain or "." not in domain or is_generic_host(domain) or not await self._is_safe_host(domain):
            return None

        # 1. Probe domain homepage for high-res vector/SVG brand logo via BeautifulSoup
        try:
            homepage_started = time.perf_counter()
            r = await self._safe_get(
                f"https://{domain}/",
                max_bytes=settings.max_html_bytes,
            )
            self._record_attempt(
                f"https://{domain}/",
                str(r.status_code) if r is not None else "no_response",
                elapsed_ms=int((time.perf_counter() - homepage_started) * 1000),
                source="favicon_homepage",
            )
            if r and r.status_code == 200:
                html = r.text
                base_url = str(r.url)
                soup = BeautifulSoup(html, "html.parser")
                candidates: list[tuple[int, str]] = []

                def add_candidate(category: int, url: str) -> None:
                    if url:
                        candidates.append((category, urljoin(base_url, url)))

                # Navbar / brand anchors (highest priority)
                for a in soup.find_all("a", class_=re.compile(r"navbar-brand|brand|logo", re.I)):
                    img = a.find("img")
                    if img:
                        src = img.get("src") or img.get("data-src")
                        if src:
                            add_candidate(_CAND_NAVBAR, src)
                    svg = a.find("svg")
                    if svg:
                        data_uri = self.processor.to_data_uri(str(svg).encode("utf-8"), "image/svg+xml")
                        if data_uri and self.accept_image(data_uri, base_url):
                            log.info("✓ Brand logo hit for %r via inline SVG (%s)", pkg_name or domain, domain)
                            return data_uri, "homepage_favicon", base_url

                # Touch icons and standard favicons
                for link in soup.find_all("link", rel=True):
                    rels = link.get("rel", [])
                    rel_str = " ".join(rels).lower() if isinstance(rels, list) else str(rels).lower()
                    if "icon" in rel_str or "apple-touch-icon" in rel_str:
                        href = link.get("href")
                        if href:
                            add_candidate(_CAND_LINK_ICON, href)

                # Meta tags (og:image, twitter:image with logo/brand)
                for meta in soup.find_all("meta"):
                    prop = (meta.get("property") or meta.get("name") or "").lower()
                    if prop in ("og:image", "twitter:image"):
                        content = meta.get("content")
                        if content and any(w in content.lower() for w in ("logo", "brand", "icon")):
                            add_candidate(_CAND_META, content)

                # Direct logo/brand images (lowest priority so body logo walls
                # cannot outrank the page's own icon/navbar brand).
                for img in soup.find_all("img"):
                    src = img.get("src") or img.get("data-src")
                    if not src:
                        continue
                    classes = " ".join(img.get("class", [])) if isinstance(img.get("class"), list) else str(img.get("class", ""))
                    img_id = img.get("id", "")
                    alt = img.get("alt", "")
                    text_meta = f"{src} {classes} {img_id} {alt}".lower()
                    if "logo" in text_meta or "brand" in text_meta:
                        add_candidate(_CAND_BODY_IMG, src)

                # Within a source priority: SVGs first, then logo/brand URLs.
                def candidate_rank(u: str) -> int:
                    u_low = u.lower()
                    if ".svg" in u_low:
                        return 0
                    if any(w in u_low for w in ("logo", "brand")):
                        return 1
                    if "apple-touch-icon" in u_low:
                        return 2
                    return 3

                ordered = sorted(
                    candidates,
                    key=lambda item: (item[0], candidate_rank(item[1]), item[1]),
                )

                host_safety: dict[str, bool] = {}
                safe_candidates: list[str] = []
                seen_urls: set[str] = set()
                examined = 0
                for _, u in ordered:
                    if len(safe_candidates) >= MAX_FAVICON_CANDIDATES:
                        break
                    if u in seen_urls:
                        continue
                    if examined >= _MAX_CANDIDATES_EXAMINED:
                        break
                    seen_urls.add(u)
                    examined += 1
                    cand_host = urlparse(u).hostname or ""
                    if cand_host not in host_safety:
                        host_safety[cand_host] = await self._is_safe_host(cand_host)
                    if host_safety[cand_host]:
                        safe_candidates.append(u)
                for url in safe_candidates:
                    icon = await self._fetch_image(url)
                    if not icon:
                        continue
                    # Avoid locking in a tiny raster favicon when a higher-res source exists.
                    if icon.startswith("data:image/png;base64,"):
                        import base64
                        try:
                            raw = base64.b64decode(icon.split(",", 1)[1])
                            dims = _png_dimensions(raw)
                            if dims is not None and dims[0] < 64 and dims[1] < 64:
                                log.debug("Skipping low-res favicon (%dx%d) from %s", dims[0], dims[1], url)
                                continue
                        except Exception:
                            pass
                    log.info("✓ Brand logo hit for %r via %s (%s)", pkg_name or domain, domain, url)
                    return icon, "homepage_favicon", url
        except SSRFBlockedError as e:
            log.warning("SSRF target blocked for %s: %s", domain, e)
            return None
        except Exception as e:
            log.debug("Homepage extraction error for %s: %s", domain, e)

        # 2. Fall back to Google Favicon proxy
        fav_url = self.favicon_url.format(domain=domain)
        icon = await self._fetch_image(fav_url)
        if icon:
            log.info("✓ Icon hit for %r via website favicon (%s)", pkg_name or domain, domain)
            return icon, "homepage_favicon", fav_url
        return None
