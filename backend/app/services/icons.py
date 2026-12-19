from app.services.ratelimit import RateLimitedClient, get_shared_rate_limit_buckets
from app.services.github_quota import personal_github_token
from app.jobs import JobManager
import asyncio
import logging
from collections import Counter
import inspect
from typing import Iterable, Optional, Union

import httpx

from app.client import GraphGithubClient
from app.config import settings
from app.constants import ALL_NOISE, NORM, NOISE, fallback_brand_candidates, is_generic_host, is_noise_pkg, slug_for
from app.constants.no_logo import is_no_logo_expected
from app.deps import get_db
from app.models import PKGInfo, ProjectLinks, is_wrapper_monorepo
from app.reporting.attempts import (
    OUTCOME_FAILED,
    OUTCOME_NO_LOGO_EXPECTED,
    OUTCOME_RESOLVED,
    package_attempts,
    record_attempt,
)
from app.reporting.ops import DepOpsLogger
from app.reporting.taxonomy import (
    NO_LOGO_EXPECTED,
    classify_failure,
    describe_attempts,
)
from app.imaging import ImageProcessor
from app.services.icon_fingerprint import icon_fingerprint
from app.services.live_cluster import cluster_resolved_badge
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
_PERSONAL_ICON_RESOLVE_SEMAPHORE: Optional[asyncio.Semaphore] = None


def get_icon_resolve_semaphore(personal: bool = False) -> asyncio.Semaphore:
    global _ICON_RESOLVE_SEMAPHORE, _PERSONAL_ICON_RESOLVE_SEMAPHORE
    if personal:
        if _PERSONAL_ICON_RESOLVE_SEMAPHORE is None:
            _PERSONAL_ICON_RESOLVE_SEMAPHORE = asyncio.Semaphore(settings.personal_max_concurrent_icon_resolves)
        return _PERSONAL_ICON_RESOLVE_SEMAPHORE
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
    return is_noise_pkg(norm_name, key, dep_origin)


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
        self.personal_access = personal_github_token(github_token) is not None
        self.url_cache: dict[str, str] = {}
        self.failed_icons: list[dict] = []
        self._seen_failed: set[str] = set()
        self._miss_cache: set[str] = set()

        # Telemetry & metrics ledgers
        self.recovery_stats = Counter()
        self.resolved_methods: dict[str, str] = {}
        self.resolved_urls: dict[str, str] = {}
        # Raw per-attempt ledger behind the aggregate metrics above.
        self.icon_attempts: list[dict] = []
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
            github_token=github_token,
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
        self.favicon = FaviconStrategy(self.client, self.processor, self.url_cache)
        self.github = HeuristicStrategy(
            self.client,
            self.processor,
            self.github_token,
            self.url_cache,
            self.ghc,
            favicon=self.favicon,
        )
        for strategy in (self.iconlib, self.github, self.favicon):
            strategy.accept_image = self._accept_image

    @property
    def validation_failures(self) -> list[dict]:
        return self.processor.validation_failures

    @property
    def hard_failures(self) -> list[dict]:
        """Misses that should have produced a logo."""
        return [
            failure
            for failure in self.failed_icons
            if failure.get("reason") != NO_LOGO_EXPECTED
        ]

    @property
    def no_logo_expected(self) -> list[dict]:
        """Curated packages that never had a brand mark; reported separately."""
        return [
            failure
            for failure in self.failed_icons
            if failure.get("reason") == NO_LOGO_EXPECTED
        ]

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

    def _accept_image(self, icon: str, url: str = "", method: str = "candidate") -> bool:
        """Reject learned placeholders at fetch time so a strategy can try its next candidate."""
        if self.ml.active and not self._ml_allow_icon(icon, method):
            record_attempt("ml", url=url, status="rejected_generic")
            return False
        return True

    def _family_group_key(self, entry: dict) -> Optional[str]:
        """Identity under which family members resolve as one badge.

        Only learned evidence merges entries up front: an alias brand
        (`@anthropic-ai/sdk` -> `anthropic`) or a phash-validated
        brand-less scope family (`@remotion/*`). Entries sharing only a slug
        keep their own lookups until post-resolution deduplication.
        """
        norm_name = entry["norm_name"]
        alias = self.ml.alias(norm_name)
        if alias and alias.lower() != slug_for(norm_name):
            return alias.lower()
        scope_family = self.ml.scope_family(norm_name)
        if scope_family:
            return scope_family
        return None

    def _build_merge_payload(
        self,
        winner_name: str,
        members: list[tuple[str, int]],
        total_count: int,
    ) -> Optional[dict]:
        """Build an icon.merged payload for members absorbed by winner."""
        if len(members) <= 1:
            return None
        absorbed = [
            {"slug": slug_for(name), "name": name, "count": cnt}
            for name, cnt in members
            if name != winner_name
        ]
        if not absorbed:
            return None
        return {
            "winner_slug": slug_for(winner_name),
            "winner_name": winner_name,
            "absorbed": absorbed,
            "total_count": total_count,
        }

    def _merge_family_groups(self, grouped: dict[str, dict]) -> tuple[dict[str, dict], list[dict]]:
        """Collapse learned-family entries so they resolve (and emit) once."""
        if not self.ml.enabled:
            return grouped, []
        merged: dict[tuple[str, str], dict] = {}
        members_by_key: dict[tuple[str, str], list[tuple[str, int]]] = {}
        winner_counts: dict[tuple[str, str], int] = {}
        absorbed = 0
        for entry in grouped.values():
            group_key = self._family_group_key(entry)
            if group_key is None:
                merged.setdefault(("pkg", entry["norm_name"]), dict(entry))
                continue
            key = ("group", group_key)
            current = merged.get(key)
            if current is None:
                merged[key] = dict(entry)
                winner_counts[key] = entry["count"]
                members_by_key[key] = [(entry["norm_name"], entry["count"])]
                continue
            absorbed += 1
            current["count"] += entry["count"]
            members_by_key[key].append((entry["norm_name"], entry["count"]))
            # Prefer the canonical brand holder as representative, then the
            # most-used member: its name/raw_name drive the single lookup.
            cur_is_brand = slug_for(current["norm_name"]) == group_key
            new_is_brand = slug_for(entry["norm_name"]) == group_key
            if (new_is_brand and not cur_is_brand) or (
                new_is_brand == cur_is_brand and entry["count"] > winner_counts[key]
            ):
                keep_count = current["count"]
                current.clear()
                current.update(entry)
                current["count"] = keep_count
                winner_counts[key] = entry["count"]
        if self.ml.active:
            if absorbed:
                self.ml_stats["family_merged"] += absorbed
                log.info("ML family grouping merged %d duplicate entr%s", absorbed, "y" if absorbed == 1 else "ies")
            merges: list[dict] = []
            for key, members in members_by_key.items():
                winner = merged[key]
                payload = self._build_merge_payload(winner["norm_name"], members, winner["count"])
                if payload:
                    merges.append(payload)
            return {entry["norm_name"]: entry for entry in merged.values()}, merges
        if absorbed:
            self.ml_stats["family_would_merge"] += absorbed
        return grouped, []

    def _merge_duplicate_badges(self, results) -> tuple[list[tuple[str, str, int]], list[dict]]:
        """Exact-URI dedup, then perceptual-fingerprint dedup (ML active).

        Returns (badge_items, merges) where merges describes every absorbed
        badge so the frontend can collapse its per-slug logos onto the
        winner -- the backend dedup alone never reached the cloud view.
        """
        # Exact-URI dedup first, but never collapse a template icon: those must
        # reach the fingerprint clustering so is_template_icon can block them.
        exact: dict[object, dict] = {}
        order: list[dict] = []
        check_templates = self.ml.enabled
        for item in results:
            if not item:
                continue
            norm_name, icon, count = item
            is_template = check_templates and self.ml.is_template_icon(icon, norm_name)
            key: object = (icon, norm_name) if is_template else icon
            entry = exact.get(key)
            if entry is None:
                entry = {
                    "norm_name": norm_name,
                    "icon": icon,
                    "count": 0,
                    "members": [],
                    "fingerprint": None,
                    "phash_absorbed": 0,
                    "template": is_template,
                }
                exact[key] = entry
                order.append(entry)
            entry["count"] += count
            entry["members"].append((norm_name, count))

        groups = order
        if self.ml.enabled and len(order) >= 2:
            names = [e["norm_name"] for e in order]
            fingerprints = [icon_fingerprint(e["icon"]) for e in order]
            template_flags = [e["template"] for e in order]
            labels = cluster_resolved_badge(
                names,
                fingerprints,
                template_flags=template_flags,
            )
            by_cluster: dict[int, list[dict]] = {}
            for entry, label in zip(order, labels):
                by_cluster.setdefault(label, []).append(entry)

            merged_groups: list[dict] = []
            absorbed_total = 0

            for cluster_entries in by_cluster.values():
                winner = max(cluster_entries, key=lambda e: e["count"])
                combined = dict(winner, members=[])
                combined["count"] = sum(e["count"] for e in cluster_entries)
                for e in cluster_entries:
                    combined["members"].extend(e["members"])
                absorbed = len(cluster_entries) - 1
                combined["phash_absorbed"] = absorbed
                absorbed_total += absorbed
                merged_groups.append(combined)

                if absorbed and not self.ml.active:
                    log.info(
                        "ML live cluster would_merge -> %s: %s",
                        winner["norm_name"],
                        [e["norm_name"] for e in cluster_entries if e is not winner],
                    )

            if self.ml.active:
                groups = merged_groups
                if absorbed_total:
                    self.ml_stats["phash_merged"] += absorbed_total
            elif absorbed_total:
                self.ml_stats["phash_would_merge"] += absorbed_total

        badge_items = [(g["norm_name"], g["icon"], g["count"]) for g in groups]
        merges: list[dict] = []
        for group in groups:
            payload = self._build_merge_payload(group["norm_name"], group["members"], group["count"])
            if payload:
                merges.append(payload)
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

    async def _resolve_github_repo_or_avatar(
        self, owner: str, repo: str, pkg_name: str
    ) -> Optional[tuple[str, str, str]]:
        res_h = await self.github.resolve(owner, repo, pkg_name)
        if res_h:
            return res_h
        avatar_owner = self.github.canonical_owner(owner, repo)
        return await self.github.resolve_avatar(avatar_owner, pkg_name)

    async def _record_hit(
        self,
        slug: str,
        norm_name: str,
        res: tuple[str, str, str],
        count: int,
        *,
        cache_key: Optional[str] = None,
        alias: str = "",
    ) -> tuple[str, str, int]:
        icon, method, source_url = res
        self.recovery_stats[method] += 1
        self.resolved_methods[norm_name] = method
        self.resolved_urls[norm_name] = source_url or method
        if cache_key:
            await self.cache.save_icon(cache_key, icon, source_url=source_url)
        if alias:
            self.ml_aliases[norm_name] = alias
            self.ml_stats["alias_applied"] += 1
            log.info("ML alias applied: %s -> %s", norm_name, alias)
        await self._emit_resolved(slug, norm_name, res, ml_alias=alias, count=count)
        return (norm_name, icon, count)

    async def resolve_package(
        self,
        pkg_name: str,
        dep_origin: str,
        norm_name: str,
        *,
        check_cache: bool = True,
        scan_done: Optional[asyncio.Event] = None,
    ) -> Optional[tuple[str, str, str]]:
        """Resolves package to icon via registry -> website favicon -> GitHub heuristic -> GitHub avatar."""
        if not dep_origin:
            return None

        # Check in-memory run-scoped miss cache
        slug = slug_for(norm_name)
        if slug in self._miss_cache:
            return None

        if check_cache and settings.icon_cache_read:
            cached = await self.db_cache.resolve(slug)
            if cached and not (self.ml.active and self.ml.is_generic_icon(cached[0])):
                return cached

        async def wait_scan_done() -> None:
            if scan_done is not None and not scan_done.is_set():
                await scan_done.wait()

        # Direct GitHub Actions repository probe
        if dep_origin == "actions":
            if "/" in pkg_name:
                await wait_scan_done()
                parts = pkg_name.split("/")
                return await self._resolve_github_repo_or_avatar(parts[0], parts[1].split("@")[0], pkg_name)
            return None

        # Direct Go module repository probe
        if dep_origin == "go":
            if pkg_name.startswith("github.com/"):
                parts = [p for p in pkg_name.split("/") if p]
                if len(parts) >= 3:
                    await wait_scan_done()
                    return await self._resolve_github_repo_or_avatar(parts[1], parts[2], pkg_name)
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
            await wait_scan_done()
            search_match = await self.github.search_repo(pkg_name, dep_origin)
            if search_match:
                owner, repo, custom_domain = search_match
                links.github_owner = owner
                links.github_repo = repo
                if not links.custom_domain and custom_domain:
                    links.custom_domain = custom_domain

        try:
            # 1. GitHub heuristic (GraphQL OpenGraph, root SVG probes, Git Tree scan)
            if links.github_owner and links.github_repo:
                await wait_scan_done()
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
                await wait_scan_done()
                res_av = await self.github.resolve_avatar(links.github_owner, pkg_name)
                if res_av:
                    return res_av

        except Exception as e:
            log.debug("Failed resolving icon links for %r: %s", pkg_name, e)

        log.warning("✗ Missing icon for %r — no icon found across all sources", pkg_name)
        return None

    async def _resolve_entry(
        self,
        entry: dict,
        theme,
        slug: str,
        candidates: list[str],
        alias: Optional[str],
        telemetry,
        scan_done: Optional[asyncio.Event] = None,
    ):
        """Resolve one grouped package and return (result, outcome, reason)."""
        norm_name = entry["norm_name"]
        count = entry["count"]
        dep_origin = entry["dep_origin"]
        raw_name = entry["raw_name"]
        alias_slug = alias.lower() if alias else None

        if is_no_logo_expected(norm_name):
            # Curated no-brand packages are not requested at all.
            record_attempt("resolver", url=raw_name, status="skipped")
            return None, OUTCOME_NO_LOGO_EXPECTED, NO_LOGO_EXPECTED

        for cand in candidates:
            if cand in self._miss_cache:
                record_attempt("resolver", url=cand, status="miss_cache")
                continue

            applied_alias = alias if (self.ml.active and cand == alias_slug) else ""

            if settings.icon_cache_read:
                cached = await self.db_cache.resolve(cand)
                if cached:
                    record_attempt("db_cache", url=cached[2] or cand, status="hit")
                    if self._ml_allow_icon(cached[0], "db_cache"):
                        return (
                            await self._record_hit(
                                slug, norm_name, cached, count, alias=applied_alias
                            ),
                            OUTCOME_RESOLVED,
                            "",
                        )
                    record_attempt("ml", url=cand, status="rejected_generic")
                else:
                    record_attempt("db_cache", url=cand, status="miss")
                    get_miss_fn = getattr(self.cache, "get_icon_miss", None)
                    if inspect.iscoroutinefunction(get_miss_fn):
                        miss_key = f"{dep_origin}:{cand}" if dep_origin else cand
                        cached_miss = await get_miss_fn(miss_key)
                        if cached_miss:
                            # Skip only this candidate; aliases, later slugs,
                            # registry lookups and fallbacks may still resolve it.
                            record_attempt("miss_cache", url=cand, status="hit")
                            continue
            else:
                record_attempt("db_cache", url=cand, status="disabled")

            # Icon libraries next (Devicon, SimpleIcons, Iconify)
            res_cdn = await self.iconlib.resolve(cand, theme=theme)
            if res_cdn:
                if self._ml_allow_icon(res_cdn[0], "iconlib"):
                    return (
                        await self._record_hit(
                            slug, norm_name, res_cdn, count, cache_key=cand, alias=applied_alias
                        ),
                        OUTCOME_RESOLVED,
                        "",
                    )
                record_attempt("ml", url=res_cdn[2] or cand, status="rejected_generic")

        # Fall back to package registry & GitHub heuristic lookup
        res_pkg = None
        if dep_origin:
            res_pkg = await self.resolve_package(
                raw_name, dep_origin, norm_name, check_cache=False, scan_done=scan_done
            )
            if not res_pkg and slug and slug != raw_name.lower():
                res_pkg = await self.resolve_package(
                    slug, dep_origin, norm_name, check_cache=False, scan_done=scan_done
                )

        if res_pkg and self._ml_allow_icon(res_pkg[0], "package"):
            # Package icon, not the brand icon: keep it under the package
            # slug so an alias lookup can never poison the brand cache.
            return (
                await self._record_hit(slug, norm_name, res_pkg, count, cache_key=slug),
                OUTCOME_RESOLVED,
                "",
            )
        if res_pkg:
            record_attempt("ml", url=res_pkg[2] or norm_name, status="rejected_generic")

        # Token/affix & @scope fallback against verified catalog / cache before failing
        for fb in fallback_brand_candidates(norm_name, slug):
            if fb in self._miss_cache:
                continue
            if settings.icon_cache_read:
                cached_fb = await self.db_cache.resolve(fb)
                if cached_fb and self._ml_allow_icon(cached_fb[0], "db_cache"):
                    return (
                        await self._record_hit(slug, norm_name, cached_fb, count),
                        OUTCOME_RESOLVED,
                        "",
                    )
            res_fb = await self.iconlib.resolve(fb, theme=theme)
            if res_fb and self._ml_allow_icon(res_fb[0], "iconlib"):
                return (
                    await self._record_hit(slug, norm_name, res_fb, count, cache_key=fb),
                    OUTCOME_RESOLVED,
                    "",
                )

        reason = classify_failure(norm_name, raw_name, dep_origin, telemetry.attempts)
        outcome = (
            OUTCOME_NO_LOGO_EXPECTED if reason == NO_LOGO_EXPECTED else OUTCOME_FAILED
        )
        return None, outcome, reason

    @staticmethod
    def _normalize_entry(norm_name: str, val: Union[PKGInfo, int]) -> Optional[dict]:
        if isinstance(val, PKGInfo):
            count = val.count
            dep_origin = val.dep_origin
            raw_name = next(iter(val.raw_names), norm_name) if val.raw_names else norm_name
        else:
            count = val
            dep_origin = ""
            raw_name = norm_name

        # Skip cross-language all_norm remapping when dep_origin is already known
        # (prevents e.g. another ecosystem's normalization from overwriting the current name).
        canonical_name = norm_name if dep_origin else all_norm.get(norm_name.lower(), norm_name)
        slug = slug_for(canonical_name)
        if _is_noise(canonical_name, slug, dep_origin):
            return None

        return {
            "norm_name": canonical_name,
            "count": count,
            "dep_origin": dep_origin,
            "raw_name": raw_name,
            "val_ref": val if isinstance(val, PKGInfo) else None,
        }

    def _group_packages(self, items: Iterable[tuple[str, Union[PKGInfo, int]]]) -> dict[str, dict]:
        grouped: dict[str, dict] = {}
        for norm_name, val in items:
            entry = self._normalize_entry(norm_name, val)
            if entry is None:
                continue
            key = entry["norm_name"]
            if key in grouped:
                grouped[key]["count"] += entry["count"]
            else:
                grouped[key] = entry
        return grouped

    async def _resolve_one_entry(
        self,
        entry: dict,
        theme: Optional[str],
        log_prefix: str = "",
        scan_done: Optional[asyncio.Event] = None,
    ) -> Optional[tuple[str, str, int]]:
        norm_name = entry["norm_name"]
        count = entry["count"]
        dep_origin = entry["dep_origin"]
        raw_name = entry["raw_name"]
        if log_prefix:
            log.info("%s %s", log_prefix, norm_name)
        else:
            log.info("%s", norm_name)

        slug = slug_for(norm_name)
        alias = self.ml.alias(norm_name)
        alias_slug = alias.lower() if alias else None
        candidates: list[str] = []
        if alias_slug and alias_slug != slug:
            if self.ml.active:
                candidates.append(alias_slug)
            else:
                self.ml_stats["alias_would_apply"] += 1
        candidates.append(slug)

        with package_attempts(norm_name, dep_origin) as telemetry:
            res, outcome, reason = await self._resolve_entry(
                entry, theme, slug, candidates, alias, telemetry, scan_done=scan_done
            )
            self.icon_attempts.extend(telemetry.finalize(outcome, reason))

        if res:
            return res

        log.warning("✗ Missing icon for %r (%s) — skipped from cloud", norm_name, reason)
        save_miss_fn = getattr(self.cache, "save_icon_miss", None)
        for cand in candidates:
            self._miss_cache.add(cand)
            if reason in {"provider_missing", NO_LOGO_EXPECTED} and inspect.iscoroutinefunction(save_miss_fn):
                miss_key = f"{dep_origin}:{cand}" if dep_origin else cand
                await save_miss_fn(miss_key, reason)
        if norm_name not in self._seen_failed:
            self._seen_failed.add(norm_name)
            reason_detail = describe_attempts(telemetry.attempts)
            self.failed_icons.append({
                "norm_name": norm_name,
                "raw_name": raw_name,
                "dep_origin": dep_origin,
                "count": count,
                "slug_tried": slug,
                "reason": reason,
                "reason_detail": reason_detail,
            })
        await self._emit_failed(slug, norm_name, reason)
        return None

    async def _finalize_badges(
        self,
        results: list[Optional[tuple[str, str, int]]],
        export_csv: bool = True,
    ) -> list[tuple[str, str, int]]:
        badge_items, merges = await asyncio.to_thread(self._merge_duplicate_badges, results)
        for merge in merges:
            log.info(
                "Icon merge: %s absorbs %s",
                merge["winner_name"],
                ", ".join(a["name"] for a in merge["absorbed"]),
            )
            await self._emit_merged(merge)

        self.export_reports(badge_items, should_export=export_csv)
        return badge_items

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
        grouped = self._group_packages(items)

        grouped, family_merges = self._merge_family_groups(grouped)
        for merge in family_merges:
            log.info(
                "Icon merge: %s absorbs %s",
                merge["winner_name"],
                ", ".join(a["name"] for a in merge["absorbed"]),
            )
            await self._emit_merged(merge)

        total = len(grouped)
        semp = get_icon_resolve_semaphore(self.personal_access)

        async def task(i: int, entry: dict):
            async with semp:
                return await self._resolve_one_entry(entry, theme, log_prefix=f"[{i}/{total}]")

        results = await asyncio.gather(*(task(i, v) for i, v in enumerate(grouped.values(), 1)))
        return await self._finalize_badges(results, export_csv=export_csv)

    async def resolve_stream(
        self,
        pkg_queue: asyncio.Queue,
        pkg_dic: dict[str, Union[PKGInfo, int]],
        scan_done: asyncio.Event,
        export_csv: bool = True,
        theme: Optional[str] = None,
    ) -> list[tuple[str, str, int]]:
        """Consume packages from pkg_queue as repos finish scanning and resolve concurrently."""
        semp = get_icon_resolve_semaphore(self.personal_access)
        seen_keys: set[str] = set()
        tasks: list[asyncio.Task] = []
        seq = 0

        async def run_one(index: int, entry: dict):
            async with semp:
                res = await self._resolve_one_entry(
                    entry, theme, log_prefix=f"[#{index}]", scan_done=scan_done
                )
            return res

        try:
            while True:
                item = await pkg_queue.get()
                if item is None:
                    break
                norm_name, val = item
                entry = self._normalize_entry(norm_name, val)
                if entry is None:
                    continue
                key = entry["norm_name"]
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                seq += 1
                tasks.append(asyncio.create_task(run_one(seq, entry)))

            raw_results = await asyncio.gather(*tasks) if tasks else []
        except BaseException:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise

        # Attach final accumulated counts from pkg_dic and apply family/phash merges.
        final_grouped = self._group_packages(pkg_dic.items())
        final_grouped, family_merges = self._merge_family_groups(final_grouped)
        resolved_names = {item[0] for item in raw_results if item}
        absorbed_names: set[str] = set()
        for merge in family_merges:
            winner_name = merge["winner_name"]
            if winner_name not in resolved_names:
                # The representative failed while a sibling resolved: keep the
                # sibling's badge instead of deleting the family from the cloud.
                log.info(
                    "Icon merge skipped: family winner %s did not resolve",
                    winner_name,
                )
                continue
            log.info(
                "Icon merge: %s absorbs %s",
                winner_name,
                ", ".join(a["name"] for a in merge["absorbed"]),
            )
            await self._emit_merged(merge)
            for absorbed in merge.get("absorbed", []):
                absorbed_names.add(absorbed["name"])

        updated_results: list[Optional[tuple[str, str, int]]] = []
        for item in raw_results:
            if not item:
                continue
            name, icon, old_count = item
            if name in absorbed_names:
                continue
            final_entry = final_grouped.get(name)
            final_count = final_entry["count"] if final_entry else old_count
            updated_results.append((name, icon, final_count))

        return await self._finalize_badges(updated_results, export_csv=export_csv)

    def export_reports(self, badge_items: list[tuple[str, str, int]], should_export: bool = True):
        """Exports all report CSVs and HTML visual audit via exporter if should_export is True."""
        if not should_export or not self.exporter:
            return
        self.exporter.export_failed_icons_csv(self.hard_failures)
        self.exporter.export_no_logo_expected_csv(self.no_logo_expected)
        self.exporter.export_output_csv(badge_items, self.resolved_methods, self.resolved_urls)
        self.exporter.export_resolution_metrics_csv(self.recovery_stats, self.hard_failures)
        self.exporter.export_icon_attempts_csv(self.icon_attempts)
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
