import asyncio
import ipaddress
import logging
import re
import socket
from typing import Optional
from urllib.parse import urljoin, urlparse
import httpx
from bs4 import BeautifulSoup
from app.constants import is_generic_host
from app.sources.base import BaseStrategy

log = logging.getLogger(__name__)


class SSRFBlockedError(Exception):
    """Raised when an outbound HTTP request targets a private or internal address."""
    pass


class FaviconStrategy(BaseStrategy):
    favicon_url: str = "https://t1.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON&fallback_opts=TYPE,SIZE,URL&url=https://{domain}&size=128"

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

        # Check DNS resolution off the event loop and reject any non-global address
        try:
            infos = await asyncio.to_thread(socket.getaddrinfo, h, None)
        except OSError:
            return True

        for info in infos:
            ip_str = str(info[4][0]).split("%", 1)[0]
            try:
                resolved_ip = ipaddress.ip_address(ip_str)
            except ValueError:
                return False
            if not resolved_ip.is_global:
                return False

        return True

    async def _safe_get(self, url: str, max_redirects: int = 3) -> Optional[httpx.Response]:
        current_url = url
        for _ in range(max_redirects + 1):
            parsed = urlparse(current_url)
            host = parsed.hostname or ""
            if not await self._is_safe_host(host):
                raise SSRFBlockedError(f"Unsafe target host: {host}")

            r = await self.client.get(current_url, follow_redirects=False)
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

    async def _fetch_image(self, url: str) -> Optional[str]:
        """Safely fetch image via _safe_get to prevent redirect SSRF."""
        if url in self.url_cache:
            log.info("⚡ [Cache HIT: Image URL] %s", url)
            return self.url_cache[url]
        try:
            res = await self._safe_get(url)
            if res and res.status_code == 200 and len(res.content) > 0:
                ct = res.headers.get("content-type", "").lower()
                data_uri = self.processor.to_data_uri(res.content, mime=ct, source=url)
                if data_uri:
                    self.url_cache[url] = data_uri
                    return data_uri
            if res:
                log.debug("HTTP %d for image: %s", res.status_code, url)
        except Exception as e:
            log.debug("Failed fetching image from %s: %s", url, e)
        return None

    async def resolve_domain(self, domain: str, pkg_name: str = "") -> Optional[tuple[str, str, str]]:
        if not domain or "." not in domain or is_generic_host(domain) or not await self._is_safe_host(domain):
            return None

        # 1. Probe domain homepage for high-res vector/SVG brand logo via BeautifulSoup
        try:
            r = await self._safe_get(f"https://{domain}/")
            if r and r.status_code == 200:
                html = r.text
                base_url = str(r.url)
                soup = BeautifulSoup(html, "html.parser")
                candidates: list[str] = []

                # Navbar / brand anchors
                for a in soup.find_all("a", class_=re.compile(r"navbar-brand|brand|logo", re.I)):
                    img = a.find("img")
                    if img:
                        src = img.get("src") or img.get("data-src")
                        if src:
                            candidates.append(urljoin(base_url, src))
                    svg = a.find("svg")
                    if svg:
                        data_uri = self.processor.to_data_uri(str(svg).encode("utf-8"), "image/svg+xml")
                        if data_uri:
                            log.info("✓ Brand logo hit for %r via inline SVG (%s)", pkg_name or domain, domain)
                            return data_uri, "homepage_favicon", base_url

                # Direct logo/brand images
                for img in soup.find_all("img"):
                    src = img.get("src") or img.get("data-src")
                    if not src:
                        continue
                    classes = " ".join(img.get("class", [])) if isinstance(img.get("class"), list) else str(img.get("class", ""))
                    img_id = img.get("id", "")
                    alt = img.get("alt", "")
                    text_meta = f"{src} {classes} {img_id} {alt}".lower()
                    if "logo" in text_meta or "brand" in text_meta:
                        candidates.append(urljoin(base_url, src))

                # Touch icons and standard favicons
                for link in soup.find_all("link", rel=True):
                    rels = link.get("rel", [])
                    rel_str = " ".join(rels).lower() if isinstance(rels, list) else str(rels).lower()
                    if "icon" in rel_str or "apple-touch-icon" in rel_str:
                        href = link.get("href")
                        if href:
                            candidates.append(urljoin(base_url, href))

                # Meta tags (og:image, twitter:image with logo/brand)
                for meta in soup.find_all("meta"):
                    prop = (meta.get("property") or meta.get("name") or "").lower()
                    if prop in ("og:image", "twitter:image"):
                        content = meta.get("content")
                        if content and any(w in content.lower() for w in ("logo", "brand", "icon")):
                            candidates.append(urljoin(base_url, content))

                # Sort candidates: SVGs first, then PNGs, then other formats
                def candidate_rank(u: str) -> int:
                    u_low = u.lower()
                    if ".svg" in u_low:
                        return 0
                    if any(w in u_low for w in ("logo", "brand")):
                        return 1
                    if "apple-touch-icon" in u_low:
                        return 2
                    return 3

                candidates.sort(key=candidate_rank)

                host_safety: dict[str, bool] = {}
                safe_candidates: list[str] = []
                for u in dict.fromkeys(candidates):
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
                            dims = self.processor._png_pixels(raw)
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
