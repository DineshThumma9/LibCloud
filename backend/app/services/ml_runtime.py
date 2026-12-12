"""Deterministic runtime application of the offline ML artifact.

`ml/build_runtime_artifact.py` learns package families from historical runs and
writes a small JSON file. This module only *reads* it -- no scikit-learn, no
network, no training. That keeps the core pipeline deterministic while still
using what the data taught us.

Artifact decisions:

* ``aliases`` -- family -> canonical brand, e.g. ``@fortawesome/vue-fontawesome
  -> fontawesome``. An alias is preferred over the package's own slug when
  looking up a cached/CDN icon, so a family member that would otherwise fall
  back to an unrelated favicon gets the family's real logo.
* ``generic_digests`` -- SHA-256 of placeholder images (the same bytes served
  for several unrelated domains). Returning no icon is better than rendering a
  generic globe, so these are rejected.

``settings.ml_mode`` controls enforcement: ``off`` does nothing, ``shadow``
records what would happen, ``active`` applies it.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
from pathlib import Path
from typing import Optional

from app.config import settings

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
        self.loaded = True
        log.info(
            "ML runtime %s: artifact v%s, %d aliases, %d generic digests",
            self.mode,
            self.version,
            len(self.aliases),
            len(self.generic_digests),
        )

    def alias(self, name: str) -> Optional[str]:
        """Canonical brand for a package name, if the family learner found one."""
        if not self.enabled:
            return None
        return self.aliases.get((name or "").strip().lower())

    def alias_detail(self, name: str) -> dict:
        if not self.enabled:
            return {}
        return self.alias_meta.get((name or "").strip().lower(), {})

    @staticmethod
    def icon_digest(icon_uri: str) -> str:
        """SHA-256 of the decoded image bytes, matching the artifact builder."""
        if not icon_uri or "," not in icon_uri:
            return ""
        try:
            head, raw = icon_uri.split(",", 1)
            if ";base64" in head:
                data = base64.b64decode(raw + "=" * (-len(raw) % 4))
            else:
                data = raw.encode("utf-8")
        except Exception:
            return ""
        return hashlib.sha256(data).hexdigest()

    def is_generic_icon(self, icon_uri: str) -> bool:
        """True when the image is a learned placeholder, not a brand logo."""
        if not self.enabled or not self.generic_digests:
            return False
        return self.icon_digest(icon_uri).lower() in self.generic_digests

    def summary(self) -> dict:
        return {
            "mode": self.mode,
            "artifact_version": self.version,
            "artifact_loaded": self.loaded,
            "aliases_available": len(self.aliases),
            "generic_digests_available": len(self.generic_digests),
        }


_runtime: Optional[MLRuntime] = None


def get_ml_runtime(reload: bool = False) -> MLRuntime:
    """Process-wide runtime; reload is for tests and long-lived workers."""
    global _runtime
    if reload or _runtime is None:
        _runtime = MLRuntime()
    return _runtime
