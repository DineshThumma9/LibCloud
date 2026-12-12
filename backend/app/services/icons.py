from app.services.ratelimit import RateLimitedClient, get_shared_rate_limit_buckets
from app.jobs import JobManager
import asyncio
import logging
from collections import Counter
from typing import Iterable, Optional, Union

import httpx

from app.client import GraphGithubClient
from app.config import settings
from app.constants import ALL_NOISE, NORM, NOISE, SLUG_MAP, is_generic_host
from app.deps import get_db
from app.models import PKGInfo, ProjectLinks, is_wrapper_monorepo
from app.reporting.ops import DepOpsLogger
from app.imaging import ImageProcessor
from app.services.icon_fingerprint import fingerprints_close, icon_fingerprint
from app.services.ml_runtime import get_ml_runtime
from app.storage import DepsDB
from app.sources import (
    DBCache,
    FaviconStrategy,
    HeuristicStrategy,
    IconLib,
    RegistryStrategy,
)

log = logging.getLogger(__name__)

_ICON_RESOLVE_SEMAPHORE: Optional[asyncio.Semaphore] = None


def get_icon_resolve_semaphore() -> asyncio.Semaphore:
    global _ICON_RESOLVE_SEMAPHORE
    if _ICON_RESOLVE_SEMAPHORE is None:
        _ICON_RESOLVE_SEMAPHORE = asyncio.Semaphore(settings.max_concurrent_icon_resolves)
    return _ICON_RESOLVE_SEMAPHORE

# Flatten normalized package maps for quick canonical lookup
all_norm: dict[str, str] = {}
for lang_map in NORM.values():
    all_norm.update({k.lower(): v for k, v in lang_map.items()})


def _is_noise(norm_name: str, key: str, dep_origin: str) -> bool:
    """Check noise for the package's own ecosystem.

    `ALL_NOISE` is a union of every language. Using it here would let a generic
    Go name such as "json" hide a Python/TS package with the same canonical
    name, so keep the check origin-aware.

    Only the canonical name and slug are checked. A group can contain several
    raw names and `resolve()` picks one arbitrarily; checking that raw name
    would let a noisy sub-crate (for example `serde_derive`) hide its branded
    parent (Serde).
    """
    noise = NOISE.get(dep_origin, ALL_NOISE) if dep_origin else ALL_NOISE
    return norm_name.lower() in noise or key in noise


class ImageResolver:
    def __init__(
        self,
        timeout: float = settings.request_timeout_seconds,
        headers: Optional[dict] = None,
        github_token: Optional[str] = None,
        cache: Optional[DepsDB] = None,
        job_manager:Optional[JobManager] = None,
        exporter: Optional[DepOpsLogger] = None,
        client:Optional[httpx.AsyncClient] = None 
    ):

        self.cache = cache if cache is not None else get_db()
        self.url_cache: dict[str, str] = {}
        self.failed_icons: list[dict] = []
        self._seen_failed: set[str] = set()
        self._miss_cache: set[str] = set()

        # Telemetry & metrics ledgers
        self.recovery_stats = Counter()
        self.resolved_methods: dict[str, str] = {}
        self.resolved_urls: dict[str, str] = {}
        self.exporter = exporter

        # Learned runtime decisions (off unless settings.ml_mode is set)
        self.ml = get_ml_runtime()
        self.ml_stats: Counter = Counter()
        self.ml_aliases: dict[str, str] = {}

        contact = settings.crates_contact_email or "dineshthumma15@gmail.com"
        repo_url = settings.app_repo_url or "https://github.com/DineshThumma9/LibCloud"
        default_ua = f"LibCloud-IconResolver/1.0 (contact: {contact}; {repo_url})"
        client_headers = headers or {"User-Agent": default_ua}
        self.client = client or RateLimitedClient(
            buckets=get_shared_rate_limit_buckets(),
            timeout=timeout,
            headers=client_headers,
        )
        self.ghc = GraphGithubClient(token=github_token, client=self.client)
        self.github_token = self.ghc.token

        # Image processing & validation
        self.processor = ImageProcessor()
        self.job_manager = job_manager
        # Resolution strategies
        self.db_cache = DBCache(cache=self.cache, processor=self.processor)
        catalog_store = getattr(self.cache, "catalog_store", None)
        self.iconlib = IconLib(self.client, self.processor, self.url_cache, catalog_store=catalog_store)
        self.registry = RegistryStrategy(self.client, self.processor, self.url_cache)
        self.github = HeuristicStrategy(self.client, self.processor, self.github_token, self.url_cache, self.ghc)
        self.favicon = FaviconStrategy(self.client, self.processor, self.url_cache)

    @property
    def validation_failures(self) -> list[dict]:
        return self.processor.validation_failures

    def _ml_allow_icon(self, icon: str, method: str) -> bool:
        """Reject learned placeholder images in active mode; count in shadow mode."""
        if not self.ml.is_generic_icon(icon):
            return True
        if self.ml.active:
            self.ml_stats["generic_rejected"] += 1
            log.warning("✗ ML rejected a generic placeholder icon from %s", method)
            return False
        self.ml_stats["generic_would_reject"] += 1
        return True

    @staticmethod
    def _slug_for(norm_name: str) -> str:
        slug = SLUG_MAP.get(norm_name, norm_name)
        if not slug.startswith(("http://", "https://")):
            slug = slug.lower()
        return slug

    def _family_group_key(self, entry: dict) -> Optional[str]:
        """Identity under which family members resolve as one badge.

        Only learned evidence merges entries up front: an alias brand
        (`@anthropic-ai/sdk` -> `anthropic`) or a phash-validated
        brand-less scope family (`@remotion/*`). Entries that merely
        share a generic slug (Black and Beautiful Soup both slug-map to
        `python`) keep their own lookups; the post-resolution merge
        collapses their identical icons in the cloud view instead.
        """
        norm_name = entry["norm_name"]
        alias = self.ml.alias(norm_name)
        if alias and alias.lower() != self._slug_for(norm_name):
            return alias.lower()
        scope_family = self.ml.scope_family(norm_name)
        if scope_family:
            return scope_family
        return None

    def _merge_family_groups(self, grouped: dict[str, dict]) -> dict[str, dict]:
        """Collapse learned-family entries so they resolve (and emit) once."""
        if not self.ml.enabled:
            return grouped
        merged: dict[str, dict] = {}
        absorbed = 0
        for entry in grouped.values():
            group_key = self._family_group_key(entry)
            if group_key is None:
                merged.setdefault(entry["norm_name"], dict(entry))
                continue
            current = merged.get(group_key)
            if current is None:
                merged[group_key] = dict(entry)
                continue
            absorbed += 1
            current["count"] += entry["count"]
            # Prefer the canonical brand holder as representative, then the
            # most-used member: its name/raw_name drive the single lookup.
            cur_is_brand = self._slug_for(current["norm_name"]) == group_key
            new_is_brand = self._slug_for(entry["norm_name"]) == group_key
            if (new_is_brand and not cur_is_brand) or (
                new_is_brand == cur_is_brand and entry["count"] > current["count"] - entry["count"]
            ):
                keep_count = current["count"]
                current.clear()
                current.update(entry)
                current["count"] = keep_count
        if self.ml.active:
            if absorbed:
                self.ml_stats["family_merged"] += absorbed
                log.info("ML family grouping merged %d duplicate entr%s", absorbed, "y" if absorbed == 1 else "ies")
            return {entry["norm_name"]: entry for entry in merged.values()}
        if absorbed:
            self.ml_stats["family_would_merge"] += absorbed
        return grouped

    def _merge_duplicate_badges(self, results) -> tuple[list[tuple[str, str, int]], list[dict]]:
        """Exact-URI dedup, then perceptual-fingerprint dedup (ML active).

        Returns (badge_items, merges) where merges describes every absorbed
        badge so the frontend can collapse its per-slug logos onto the
        winner -- the backend dedup alone never reached the cloud view.
        """
        exact: dict[str, dict] = {}
        order: list[dict] = []
        for item in results:
            if not item:
                continue
            norm_name, icon, count = item
            entry = exact.get(icon)
            if entry is None:
                entry = {
                    "norm_name": norm_name,
                    "icon": icon,
                    "count": 0,
                    "members": [],
                    "fingerprint": None,
                    "phash_absorbed": 0,
                }
                exact[icon] = entry
                order.append(entry)
            entry["count"] += count
            entry["members"].append((norm_name, count))

        groups = order
        if self.ml.enabled:
            merged_groups: list[dict] = []
            for entry in order:
                entry["fingerprint"] = icon_fingerprint(entry["icon"])
                landed = None
                for group in merged_groups:
                    if fingerprints_close(group["fingerprint"], entry["fingerprint"]):
                        landed = group
                        break
                if landed is None:
                    merged_groups.append(entry)
                    continue
                landed["count"] += entry["count"]
                landed["members"].extend(entry["members"])
                landed["phash_absorbed"] += 1 + entry["phash_absorbed"]
            if self.ml.active:
                groups = merged_groups
                for group in groups:
                    if group["phash_absorbed"]:
                        self.ml_stats["phash_merged"] += group["phash_absorbed"]
            else:
                would = sum(1 for g in merged_groups if g["phash_absorbed"])
                if would:
                    self.ml_stats["phash_would_merge"] += would

        badge_items = [(g["norm_name"], g["icon"], g["count"]) for g in groups]
        merges: list[dict] = []
        for group in groups:
            if len(group["members"]) <= 1:
                continue
            winner_name = group["norm_name"]
            absorbed = [
                {"slug": self._slug_for(name), "name": name, "count": cnt}
                for name, cnt in group["members"]
                if name != winner_name
            ]
            if absorbed:
                merges.append({
                    "winner_slug": self._slug_for(winner_name),
                    "winner_name": winner_name,
                    "absorbed": absorbed,
                    "total_count": group["count"],
                })
        return badge_items, merges

    async def _emit_resolved(
        self,
        slug: str,
        norm_name: str,
        result: tuple[str, str, str],
        strategy: Optional[str] = None,
        ml_alias: str = "",
        count: int = 0,
    ) -> tuple[str, str, str]:
        icon, method, source = result
        if self.job_manager:
            await self.job_manager.emit("icon.resolved", {
                "slug": slug,
                "strategy": strategy or method,
                "method": method,
                "icon": icon,
                "source": source or "",
                "name": norm_name,
                "ml_alias": ml_alias,
                "count": count,
            })
        return result

    async def _emit_merged(self, merge: dict):
        if self.job_manager:
            await self.job_manager.emit("icon.merged", merge)

    async def _emit_failed(self, slug: str, norm_name: str, reason: str):
        if self.job_manager:
            await self.job_manager.emit("icon.failed", {
                "slug": slug,
                "name": norm_name,
                "reason": reason,
            })

    async def resolve_package(self, pkg_name: str, dep_origin: str, norm_name: str) -> Optional[tuple[str, str, str]]:
        """Resolves package to icon via registry -> website favicon -> GitHub heuristic -> GitHub avatar."""
        if not dep_origin:
            return None

        # Check in-memory run-scoped miss cache
        slug = SLUG_MAP.get(norm_name, norm_name).lower()
        if slug in self._miss_cache:
            return None

        # Check DB cache first
        cached = await self.db_cache.resolve(slug)
        if cached:
            return cached

        # Direct GitHub Actions repository probe
        if dep_origin == "actions":
            if "/" in pkg_name:
                parts = pkg_name.split("/")
                owner = parts[0]
                repo = parts[1].split("@")[0]
                res_h = await self.github.resolve(owner, repo, pkg_name)
                if res_h:
                    return res_h

                avatar_owner = self.github.canonical_owner(owner, repo)
                avatar = await self.github.resolve_avatar(avatar_owner, pkg_name)
                if avatar:
                    return avatar
            return None

        # Direct Go module repository probe
        if dep_origin == "go":
            if pkg_name.startswith("github.com/"):
                parts = [p for p in pkg_name.split("/") if p]
                if len(parts) >= 3:
                    owner, repo = parts[1], parts[2]
                    res_h = await self.github.resolve(owner, repo, pkg_name)
                    if res_h:
                        return res_h

                    # Fall back to GitHub organization avatar
                    avatar_owner = self.github.canonical_owner(owner, repo)
                    avatar = await self.github.resolve_avatar(avatar_owner, pkg_name)
                    if avatar:
                        return avatar
                return None
            elif "/" in pkg_name:
                parts = [p for p in pkg_name.split("/") if p]
                domain = parts[0]
                if not is_generic_host(domain):
                    res_fav = await self.favicon.resolve_domain(domain, pkg_name)
                    if res_fav:
                        return res_fav
                return None

        # Registry lookup (PyPI, npm, Maven, Cargo, RubyGems)
        links = await self.registry.get_links(pkg_name, dep_origin)
        if not links:
            links = ProjectLinks()

        # Dynamic Monorepo Guard:
        # If registry resolved a repository that belongs to an umbrella wrapper monorepo
        # (e.g. langchain-ai/langchain for target "nomic"), discard the monorepo repo logo.
        if links.github_owner and links.github_repo:
            target_brand = getattr(links, "target_sdk", None) or pkg_name
            if is_wrapper_monorepo(links.github_owner, links.github_repo, target_brand=target_brand, raw_name=pkg_name):
                log.info(
                    "Monorepo collision: %s/%s claims %r (target: %r). Discarding monorepo repo logo.",
                    links.github_owner,
                    links.github_repo,
                    pkg_name,
                    target_brand,
                )
                links.github_owner = None
                links.github_repo = None

        # Search fallback if registry metadata had missing/placeholder URLs
        if not (links.github_owner and links.github_repo):
            search_match = await self.github.search_repo(pkg_name)
            if search_match:
                owner, repo, custom_domain = search_match
                links.github_owner = owner
                links.github_repo = repo
                if not links.custom_domain and custom_domain:
                    links.custom_domain = custom_domain

        try:
            # 1. GitHub heuristic (GraphQL OpenGraph, root SVG probes, Git Tree scan)
            if links.github_owner and links.github_repo:
                res_h = await self.github.resolve(links.github_owner, links.github_repo, pkg_name)
                if res_h:
                    return res_h
                links.github_owner = self.github.canonical_owner(links.github_owner, links.github_repo)

            # 2. Custom domain favicon fallback
            if links.custom_domain:
                res_fav = await self.favicon.resolve_domain(links.custom_domain, pkg_name)
                if res_fav:
                    return res_fav

            # 3. GitHub organization avatar
            if links.github_owner:
                res_av = await self.github.resolve_avatar(links.github_owner, pkg_name)
                if res_av:
                    return res_av

        except Exception as e:
            log.debug("Failed resolving icon links for %r: %s", pkg_name, e)

        log.warning("✗ Missing icon for %r — no icon found across all sources", pkg_name)
        return None

    async def resolve(
        self,
        pkg_dic: Union[dict[str, Union[PKGInfo, int]], Iterable[tuple[str, Union[PKGInfo, int]]]],
        export_csv: bool = True,
        theme: Optional[str] = None,
    ) -> list[tuple[str, str, int]]:
        """
        Resolves all packages to data URI icons.
        Groups by canonical tool (slug) first so technologies never appear twice,
        and their total counts accumulate correctly.
        """
        items = list(pkg_dic.items()) if hasattr(pkg_dic, "items") else list(pkg_dic)

        # 1. Group and accumulate by canonical key before fetching
        grouped: dict[str, dict] = {}
        for norm_name, val in items:
            if isinstance(val, PKGInfo):
                count = val.count
                dep_origin = val.dep_origin
                raw_name = next(iter(val.raw_names), norm_name) if val.raw_names else norm_name
            else:
                count = val
                dep_origin = ""
                raw_name = norm_name

            # Skip cross-language all_norm remapping when dep_origin is already known
            # (prevents e.g. Python's "mcp" -> "FastMCP" from overwriting "MCP").
            canonical_name = norm_name if dep_origin else all_norm.get(norm_name.lower(), norm_name)
            slug = SLUG_MAP.get(canonical_name, canonical_name).lower()
            key = canonical_name

            if _is_noise(canonical_name, slug, dep_origin):
                continue

            if key in grouped:
                grouped[key]["count"] += count
            else:
                grouped[key] = {
                    "norm_name": canonical_name,
                    "count": count,
                    "dep_origin": dep_origin,
                    "raw_name": raw_name,
                    "val_ref": val if isinstance(val, PKGInfo) else None,
                }

        grouped = self._merge_family_groups(grouped)

        total = len(grouped)
        semp = get_icon_resolve_semaphore()

        async def task(i: int, key: str, entry: dict):
            async with semp:
                norm_name = entry["norm_name"]
                count = entry["count"]
                dep_origin = entry["dep_origin"]
                raw_name = entry["raw_name"]
                log.info("[%d/%d] %s", i, total, norm_name)

                # Check DB cache first
                slug = SLUG_MAP.get(norm_name, norm_name)
                if not slug.startswith(("http://", "https://")):
                    slug = slug.lower()

                # Family alias: a learned canonical brand is tried before the
                # package's own slug, because the own slug's cached icon is
                # often exactly the wrong favicon the family learner exists
                # to replace. `slug` stays the reported package slug; the
                # alias is only recorded when it actually produces the icon.
                alias = self.ml.alias(norm_name)
                alias_slug = alias.lower() if alias else None
                candidates: list[str] = []
                if alias_slug and alias_slug != slug:
                    if self.ml.active:
                        candidates.append(alias_slug)
                    else:
                        self.ml_stats["alias_would_apply"] += 1
                candidates.append(slug)

                for cand in candidates:
                    if cand in self._miss_cache:
                        continue

                    cached = await self.db_cache.resolve(cand)
                    if cached and self._ml_allow_icon(cached[0], "db_cache"):
                        cached_icon, method, cached_url = cached
                        self.recovery_stats[method] += 1
                        self.resolved_methods[norm_name] = method
                        self.resolved_urls[norm_name] = cached_url or method
                        if self.ml.active and cand == alias_slug:
                            self.ml_aliases[norm_name] = alias
                            self.ml_stats["alias_applied"] += 1
                            log.info("ML alias applied: %s -> %s", norm_name, alias)
                        await self._emit_resolved(
                            slug, norm_name, cached,
                            ml_alias=alias if (self.ml.active and cand == alias_slug) else "",
                            count=count,
                        )
                        return (norm_name, cached_icon, count)

                    # Icon libraries next (Devicon, SimpleIcons, Iconify)
                    res_cdn = await self.iconlib.resolve(cand, theme=theme)
                    if res_cdn and self._ml_allow_icon(res_cdn[0], "iconlib"):
                        icon, method, source_url = res_cdn
                        self.recovery_stats[method] += 1
                        self.resolved_methods[norm_name] = method
                        self.resolved_urls[norm_name] = source_url
                        await self.cache.save_icon(cand, icon, source_url=source_url)
                        if self.ml.active and cand == alias_slug:
                            self.ml_aliases[norm_name] = alias
                            self.ml_stats["alias_applied"] += 1
                            log.info("ML alias applied: %s -> %s", norm_name, alias)
                        await self._emit_resolved(
                            slug, norm_name, res_cdn,
                            ml_alias=alias if (self.ml.active and cand == alias_slug) else "",
                            count=count,
                        )
                        return (norm_name, icon, count)

                # Fall back to package registry & GitHub heuristic lookup
                res_pkg = None
                if dep_origin:
                    res_pkg = await self.resolve_package(raw_name, dep_origin, norm_name)
                    if not res_pkg and slug and slug != raw_name.lower():
                        res_pkg = await self.resolve_package(slug, dep_origin, norm_name)

                if res_pkg and self._ml_allow_icon(res_pkg[0], "package"):
                    icon, method, source_url = res_pkg
                    self.recovery_stats[method] += 1
                    self.resolved_methods[norm_name] = method
                    self.resolved_urls[norm_name] = source_url
                    # Package icon, not the brand icon: keep it under the package
                    # slug so an alias lookup can never poison the brand cache.
                    await self.cache.save_icon(slug, icon, source_url=source_url)
                    await self._emit_resolved(slug, norm_name, res_pkg, count=count)
                    return (norm_name, icon, count)

                log.warning("✗ Missing icon for %r — skipped from cloud", norm_name)
                for cand in candidates:
                    self._miss_cache.add(cand)
                if norm_name not in self._seen_failed:
                    self._seen_failed.add(norm_name)
                    self.failed_icons.append({
                        "norm_name": norm_name,
                        "raw_name": raw_name,
                        "dep_origin": dep_origin,
                        "count": count,
                        "slug_tried": slug,
                        "reason": "no_icon_found",
                    })
                await self._emit_failed(slug, norm_name, "no_icon_found")
                return None

        results = await asyncio.gather(*(task(i, k, v) for i, (k, v) in enumerate(grouped.items(), 1)))

        # Collapse identical/near-identical logos into single badges and tell
        # the frontend which slugs were absorbed, so the cloud renders one
        # logo per brand instead of one per package.
        badge_items, merges = self._merge_duplicate_badges(results)
        for merge in merges:
            log.info(
                "Icon merge: %s absorbs %s",
                merge["winner_name"],
                ", ".join(a["name"] for a in merge["absorbed"]),
            )
            await self._emit_merged(merge)

        self.export_reports(badge_items, should_export=export_csv)
        return badge_items

    def export_reports(self, badge_items: list[tuple[str, str, int]], should_export: bool = True):
        """Exports all report CSVs and HTML visual audit via exporter if should_export is True."""
        if not should_export or not self.exporter:
            return
        self.exporter.export_failed_icons_csv(self.failed_icons)
        self.exporter.export_output_csv(badge_items, self.resolved_methods, self.resolved_urls)
        self.exporter.export_resolution_metrics_csv(self.recovery_stats, self.failed_icons)
        if self.validation_failures:
            self.exporter.export_validation_failures_csv(self.validation_failures)

    async def aclose(self):
        await self.client.aclose()
        if hasattr(self, "ghc") and self.ghc:
            await self.ghc.close()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.aclose()
