"""Deterministic runtime application of the offline ML artifact.

`ml/build_runtime_artifact.py` learns package families from historical runs and
writes a small JSON file. This module only *reads* it -- no scikit-learn, no
network, no training. That keeps the core pipeline deterministic while still
using what the data taught us.

Artifact decisions:

* ``aliases`` -- family -> canonical brand, e.g. ``@fortawesome/vue-fontawesome
  -> fontawesome``. An alias is preferred over the package's own slug when
  looking up a cached/CDN icon, so a family member that would otherwise fall
  back to an unrelated favicon gets the family's real logo. The runtime also
  generalises the learned families it was shipped: every ``@scope/*`` member
  of a scope whose learned aliases agree on one brand resolves to that brand,
  and so does every ``<token>-*`` member of a learned prefix family. That is
  the clustering applied to names the offline run never saw.
* ``scope_families`` -- brand-less scope families validated offline by icon
  similarity (e.g. every ``@remotion/*`` package shows the Remotion logo).
  Members of one such scope are resolved as a single badge, however many
  packages the run contains.
* ``generic_digests`` -- SHA-256 of placeholder images (the same bytes served
  for several unrelated domains). Returning no icon is better than rendering a
  generic globe, so these are rejected.

``settings.ml_mode`` controls enforcement: ``off`` does nothing, ``shadow``
records what would happen, ``active`` applies it.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Optional

from app.config import settings
from app.services.icon_fingerprint import decode_data_uri, fingerprints_close, icon_fingerprint

log = logging.getLogger(__name__)

VALID_MODES = {"off", "shadow", "active"}


class MLRuntime:
    def __init__(self, path: Optional[str | Path] = None, mode: Optional[str] = None):
        self.mode = (mode or settings.ml_mode or "off").strip().lower()
        if self.mode not in VALID_MODES:
            raise ValueError(f"invalid ml_mode {self.mode!r}")
        self.path = Path(path or settings.ml_artifact_path)
        self.version = 0
        self.aliases: dict[str, str] = {}
        self.alias_meta: dict[str, dict] = {}
        self.generic_digests: set[str] = set()
        self.generic_fingerprints: list[dict] = []
        self.scope_brands: dict[str, str] = {}
        self.prefix_brands: dict[str, str] = {}
        self.scope_families: dict[str, dict] = {}
        self.loaded = False
        if self.enabled:
            self._load()

    @property
    def enabled(self) -> bool:
        return self.mode in {"shadow", "active"}

    @property
    def active(self) -> bool:
        return self.mode == "active"

    def _load(self) -> None:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            log.warning(
                "ml_mode=%s but artifact %s is missing; ML decisions are disabled",
                self.mode,
                self.path,
            )
            return
        except Exception:
            log.exception("Could not read ML artifact %s", self.path)
            return

        self.version = int(payload.get("version", 0) or 0)
        self.aliases = {
            str(name).lower(): str(brand)
            for name, brand in (payload.get("aliases") or {}).items()
            if name and brand
        }
        self.alias_meta = payload.get("alias_meta") or {}
        self.generic_digests = {
            str(digest).lower() for digest in (payload.get("generic_digests") or []) if digest
        }
        self.generic_fingerprints = [
            item
            for item in (payload.get("generic_fingerprints") or [])
            if isinstance(item, dict) and item.get("kind") and item.get("fp")
        ]
        self.loaded = True
        self.scope_brands = self._generalise_scopes()
        self.prefix_brands = self._generalise_prefixes()
        self.scope_families = {}
        for scope, meta in (payload.get("scope_families") or {}).items():
            if scope:
                self.scope_families[str(scope).lower()] = meta if isinstance(meta, dict) else {}
        log.info(
            "ML runtime %s: artifact v%s, %d aliases, %d generic digests",
            self.mode,
            self.version,
            len(self.aliases),
            len(self.generic_digests),
        )

    @staticmethod
    def _consensus(votes: Counter, min_total: int, min_share: float) -> Optional[str]:
        total = sum(votes.values())
        if total < min_total or not votes:
            return None
        brand, count = votes.most_common(1)[0]
        return brand if count / total >= min_share else None

    def _generalise_scopes(self) -> dict[str, str]:
        """@scope/* -> brand when the scope's learned aliases agree.

        A single learned member (`@biomejs/biome -> biome`) is enough to
        cover unseen siblings (`@biomejs/cli-linux-x64`); a scope whose
        members learned *different* brands (e.g. `@types/*`) is not a
        family and generalises to nothing.
        """
        votes: dict[str, Counter] = defaultdict(Counter)
        for name, brand in self.aliases.items():
            if name.startswith("@") and "/" in name:
                votes[name[1:].split("/", 1)[0]][brand] += 1
        scopes: dict[str, str] = {}
        for scope, counter in votes.items():
            brand = self._consensus(counter, min_total=1, min_share=0.8)
            if not brand:
                continue
            scope_compact = re.sub(r"[^a-z0-9]", "", scope)
            scope_tokens = [t for t in re.split(r"[^a-z0-9]+", scope) if t]
            scope_related = (
                brand == scope_compact
                or scope_compact.startswith(brand)
                or brand in scope_tokens
            )
            # One learned member generalises only when the scope itself names
            # the brand (`@biomejs/biome -> biome`, `@vscode/vsce -> vscode`).
            # A lone `@napi-rs/canvas -> canvas` must not brand every
            # `@napi-rs/*` package with the Canvas logo.
            if sum(counter.values()) >= 2 or scope_related:
                scopes[scope] = brand
        return scopes

    def _generalise_prefixes(self) -> dict[str, str]:
        """`<token>-*` -> brand when >=2 learned members share token+brand."""
        votes: dict[str, Counter] = defaultdict(Counter)
        for name, brand in self.aliases.items():
            if name.startswith("@"):
                continue
            parts = [p for p in re.split(r"[-_]", name) if p]
            if len(parts) >= 2 and len(parts[0]) >= 4:
                votes[parts[0]][brand] += 1
        prefixes: dict[str, str] = {}
        for token, counter in votes.items():
            brand = self._consensus(counter, min_total=2, min_share=0.8)
            if brand:
                prefixes[token] = brand
        return prefixes

    def alias(self, name: str) -> Optional[str]:
        """Canonical brand for a package name, if the family learner found one.

        Exact learned aliases win, then the learned scope family
        (`@biomejs/* -> biome`), then the learned prefix family
        (`eslint-* -> eslint`).
        """
        if not self.enabled:
            return None
        key = (name or "").strip().lower()
        brand = self.aliases.get(key)
        if brand:
            return brand
        if key.startswith("@") and "/" in key:
            return self.scope_brands.get(key[1:].split("/", 1)[0])
        parts = [p for p in re.split(r"[-_]", key) if p]
        if len(parts) >= 2:
            return self.prefix_brands.get(parts[0])
        return None

    def scope_family(self, name: str) -> Optional[str]:
        """Validated brand-less scope family for a scoped name, e.g. '@remotion'."""
        if not self.enabled:
            return None
        key = (name or "").strip().lower()
        if key.startswith("@") and "/" in key:
            scope = key[1:].split("/", 1)[0]
            if scope in self.scope_families:
                return f"@{scope}"
        return None

    def alias_detail(self, name: str) -> dict:
        if not self.enabled:
            return {}
        return self.alias_meta.get((name or "").strip().lower(), {})

    @staticmethod
    def icon_digest(icon_uri: str) -> str:
        """SHA-256 of the decoded image bytes, matching the artifact builder."""
        decoded = decode_data_uri(icon_uri)
        if decoded is None:
            return ""
        _, data = decoded
        return hashlib.sha256(data).hexdigest()

    def is_template_icon(self, icon_uri: str, pkg_name: str) -> bool:
        """True when icon matches a known template/default favicon for an unrelated package."""
        if not self.enabled or not self.generic_fingerprints:
            return False
        fp = icon_fingerprint(icon_uri)
        if fp is None:
            return False
        pkg_tokens = set(re.findall(r"[a-z0-9]+", pkg_name.lower()))
        for entry in self.generic_fingerprints:
            entry_fp = (str(entry["kind"]), str(entry["fp"]))
            if fingerprints_close(fp, entry_fp):
                brand = str(entry.get("brand") or "").lower()
                if brand and brand in pkg_tokens:
                    return False
                return True
        return False
            
    def is_generic_icon(self, icon_uri: str) -> bool:
        """True when the image is a learned placeholder, not a brand logo."""
        if not self.enabled:
            return False
        if self.icon_digest(icon_uri).lower() in self.generic_digests:
            return True
        # Only explicitly learned placeholder fingerprints are eligible for
        # rejection. Brand-specific template fingerprints are merge guards.
        placeholders = [item for item in self.generic_fingerprints if item.get("placeholder")]
        if not placeholders:
            return False
        fp = icon_fingerprint(icon_uri)
        return fp is not None and any(fp == (item["kind"], item["fp"]) for item in placeholders)

    def summary(self) -> dict:
        return {
            "mode": self.mode,
            "artifact_version": self.version,
            "artifact_loaded": self.loaded,
            "aliases_available": len(self.aliases),
            "scope_brands_available": len(self.scope_brands),
            "prefix_families_available": len(self.prefix_brands),
            "scope_families_available": len(self.scope_families),
            "generic_digests_available": len(self.generic_digests),
            "generic_fingerprints_available": len(self.generic_fingerprints),
        }


_runtime: Optional[MLRuntime] = None


def get_ml_runtime(reload: bool = False) -> MLRuntime:
    """Process-wide runtime; reload is for tests and long-lived workers."""
    global _runtime
    if reload or _runtime is None:
        _runtime = MLRuntime()
    return _runtime
