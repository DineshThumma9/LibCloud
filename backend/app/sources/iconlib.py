import logging
from typing import Optional
import httpx

from app.processor import ImageProcessor
from app.sources.base import BaseStrategy
from app.storage.catalog import CatalogStore

log = logging.getLogger(__name__)


class IconLib(BaseStrategy):
    def __init__(
        self,
        client: httpx.AsyncClient,
        processor: ImageProcessor,
        url_cache: Optional[dict[str, str]] = None,
        catalog_store: Optional[CatalogStore] = None,
    ):
        super().__init__(client, processor, url_cache)
        self.catalog_store = catalog_store

    async def fetch_iconlib(
        self, slug: str, theme: Optional[str] = None
    ) -> Optional[tuple[str, str]]:
        """
        Tries vector registries (Devicon, SimpleIcons, Iconify) using verified
        tech catalog mappings when CatalogStore is available, or legacy
        candidate URLs when running standalone. Returns (icon, source_url).
        """
        if slug.startswith(("http://", "https://")):
            icon = await self._fetch_image(slug)
            if icon:
                log.info("✓ Icon hit for %r via direct URL", slug)
                return icon, slug
            return None

        # When CatalogStore is configured, query verified catalog first.
        if self.catalog_store is not None:
            entry = await self.catalog_store.find_by_alias(slug)
            if entry:
                candidate_urls: list[str] = []

                # 1. Prefer theme-specific variants if requested
                if theme in ("light", "dark"):
                    for src in entry.get("variants", {}).get(theme, {}).get("sources", []):
                        if src and src not in candidate_urls:
                            candidate_urls.append(src)

                # 2. Add verified provider sources (ordered Devicon -> SimpleIcons -> Iconify)
                for src in entry.get("sources", []):
                    u = src.get("url") if isinstance(src, dict) else str(src)
                    if u and u not in candidate_urls:
                        candidate_urls.append(u)

                # 3. Add any remaining variant sources
                if not candidate_urls:
                    for t in ("light", "dark"):
                        for u in entry.get("variants", {}).get(t, {}).get("sources", []):
                            if u and u not in candidate_urls:
                                candidate_urls.append(u)

                for url in candidate_urls:
                    icon = await self._fetch_image(url)
                    if icon:
                        log.info("✓ Icon hit for %r via catalog URL %s", slug, url)
                        return icon, url

                return None

        # Fall back to speculative candidate probing when no CatalogStore is provided
        # or when the slug was not found in the catalog (e.g., unseeded MongoDB).
        raw = slug.strip().lower().replace("_", "-")

        compact = raw.replace(" ", "").replace("-", "").replace(".", "dot")
        kebab = raw.replace(" ", "-").replace(".", "")

        candidate_urls = [
            # Tier 1: Devicon (True multi-color official SVGs)
            f"https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/{compact}/{compact}-original.svg",
            f"https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/{compact}/{compact}-original-wordmark.svg",
            f"https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/{compact}/{compact}-plain-wordmark.svg",

            # Tier 2: SimpleIcons (Official brand hex colors, 3,300+ entries, square icon marks)
            f"https://cdn.simpleicons.org/{compact}",
            f"https://cdn.simpleicons.org/{kebab}",

            # Tier 3: Iconify Logos (Gil Barbara vector marks)
            f"https://api.iconify.design/logos/{kebab}-icon.svg",
            f"https://api.iconify.design/logos/{kebab}.svg",
            f"https://api.iconify.design/logos/{compact}-icon.svg",
            f"https://api.iconify.design/logos/{compact}.svg",

            # Tier 4: Devicon plain
            f"https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/{compact}/{compact}-plain.svg",
        ]

        for url in dict.fromkeys(candidate_urls):
            icon = await self._fetch_image(url)
            if icon:
                log.info("✓ Icon hit for %r via %s", slug, url)
                return icon, url

        return None

    async def resolve(
        self, slug: str, theme: Optional[str] = None
    ) -> Optional[tuple[str, str, str]]:
        res = await self.fetch_iconlib(slug, theme=theme)
        if res:
            icon, source_url = res
            return icon, "cdn_catalog", source_url
        return None
