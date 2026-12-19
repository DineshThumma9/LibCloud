from functools import lru_cache
import json
import logging
from pathlib import Path
from typing import Optional
import httpx

from app.imaging import ImageProcessor
from app.sources.base import BaseStrategy
from app.storage.catalog import CatalogStore

log = logging.getLogger(__name__)

_CATALOG_DIR = Path(__file__).resolve().parent.parent / "catalog"


@lru_cache(maxsize=1)
def _load_local_cdn_index() -> tuple[frozenset[str], dict[str, set[str]]]:
    """Load local SimpleIcons slug set and Devicon SVG variant map once per process."""
    simpleicons_slugs: set[str] = set()
    devicon_variants: dict[str, set[str]] = {}

    slugs_path = _CATALOG_DIR / "slugs.json"
    if slugs_path.exists():
        try:
            raw = json.loads(slugs_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                simpleicons_slugs = {str(v).strip().lower() for v in raw.values() if v}
        except Exception as e:
            log.warning("Failed to load local slugs.json: %s", e)

    devicon_path = _CATALOG_DIR / "devicon.json"
    if devicon_path.exists():
        try:
            raw = json.loads(devicon_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                for item in raw:
                    name = (item.get("name") or "").strip().lower()
                    svgs = set((item.get("versions") or {}).get("svg") or [])
                    if name and svgs:
                        devicon_variants[name] = svgs
        except Exception as e:
            log.warning("Failed to load local devicon.json: %s", e)

    return frozenset(simpleicons_slugs), devicon_variants


class IconLib(BaseStrategy):
    attempt_source = "catalog"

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
                self._record_attempt(slug, "catalog_match", source="identity")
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

        simpleicons_slugs, devicon_variants = _load_local_cdn_index()
        candidate_urls: list[str] = []

        # Tier 1: SimpleIcons (Fast, official brand hex colors, 3,400+ entries)
        if not simpleicons_slugs or compact in simpleicons_slugs:
            candidate_urls.append(f"https://cdn.simpleicons.org/{compact}")
        if kebab != compact and (not simpleicons_slugs or kebab in simpleicons_slugs):
            candidate_urls.append(f"https://cdn.simpleicons.org/{kebab}")

        # Tier 2: Devicon (covers brands SimpleIcons lacks: playwright, vscode, ...)
        if not devicon_variants:
            candidate_urls.extend([
                f"https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/{compact}/{compact}-original.svg",
                f"https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/{compact}/{compact}-plain.svg",
            ])
        elif compact in devicon_variants:
            variants = devicon_variants[compact]
            for style in ("original", "plain"):
                if style in variants:
                    candidate_urls.append(
                        f"https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/{compact}/{compact}-{style}.svg"
                    )

        if candidate_urls and (compact in simpleicons_slugs or kebab in simpleicons_slugs or compact in devicon_variants):
            self._record_attempt(slug, "catalog_match", source="identity")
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
