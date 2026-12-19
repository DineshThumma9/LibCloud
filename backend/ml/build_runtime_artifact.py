"""Export the offline family model into the small artifact the runtime loads.

The runtime (`app/services/ml_runtime.py`) has no scikit-learn and never
touches the network. This script does the learning once, from historical run
CSVs plus the icon cache, and writes:

  * ``aliases``         family member -> canonical catalog brand
  * ``generic_digests`` SHA-256 of placeholder images reused across domains

Two independent signals must agree before a name is aliased:

1. **Family consensus** -- names HDBSCAN-clustered by char TF-IDF vote (by
   TF-IDF top-1 catalog brand) for one brand, anchored by a member that *is*
   that brand in the catalog (sim >= 0.9). Spelling clusters alone are not
   trusted: `tiktoken` clusters with `tiktok` by spelling, which is wrong.
2. **Scope structure** -- for `@scope/pkg`, the brand must match the scope
   as a whole token / token prefix (`@phosphor-icons/*` -> phosphoricons,
   `@anthropic-ai/*` -> anthropic), the package's first token, and agree
   with the TF-IDF top-1 or the family brand.

Members that already resolve to their own repository icon in history
(e.g. `markdown-it`) are never aliased, and a member with a confident
*distinct* catalog brand keeps it.

Usage:
    python ml/build_runtime_artifact.py
    python ml/build_runtime_artifact.py --out app/data/ml_runtime.json --min-cohesion 0.30
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402

from app.config import settings  # noqa: E402
from app.constants import SLUG_MAP  # noqa: E402
from app.identity import cached_package_name, identity_keys  # noqa: E402
from app.services.icon_fingerprint import decode_data_uri, fingerprints_close, icon_fingerprint  # noqa: E402
from ml.compare_runs import (  # noqa: E402
    all_run_dirs,
    build_families,
    load_catalog,
    load_corpus,
    name_of,
    read_csv,
    top_brands,
)
from ml.icon_phash import source_owner  # noqa: E402

DEFAULT_OUT = BACKEND / "app" / "data" / "ml_runtime.json"


def alnum(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


def confident_brand(
    name: str,
    ranking: dict[str, list[tuple[str, float]]],
    min_sim: float,
    min_margin: float,
) -> str | None:
    brands = ranking.get(name) or []
    if not brands:
        return None
    brand, sim = brands[0]
    margin = sim - brands[1][1] if len(brands) > 1 else sim
    return str(brand) if sim >= min_sim and margin >= min_margin else None


def top1_brand(name: str, ranking) -> tuple[str | None, float]:
    brands = ranking.get(name) or []
    if not brands:
        return None, 0.0
    return str(brands[0][0]), float(brands[0][1])


def historical_sources() -> dict[str, list[str]]:
    """name (lower) -> every source_url it ever resolved from."""
    sources: dict[str, list[str]] = defaultdict(list)
    for path in all_run_dirs():
        for row in read_csv(path / "resolved.csv"):
            name = name_of(row)
            if name and row.get("source_url"):
                sources[name.lower()].append(row["source_url"])
    return sources


def own_source_looks_correct(name: str, sources: dict[str, list[str]]) -> bool:
    """True when history already served this package its own repo/org icon."""
    key = alnum(name)
    if len(key) < 4:
        return False
    for url in sources.get(name.lower(), []):
        if "gstatic" in url or "favicon" in url:
            continue
        if "github/explore" in url:  # topic images are about another brand
            continue
        if key in alnum(url):
            return True
    return False


def _contains_brand(member: str, brand: str) -> bool:
    """Brand is the member's leading identity, not a coincidental substring.

    `postgresql` contains `postgres` (prefix) and `eslint-plugin` contains
    `eslint`; but `gunicorn` merely *ends* with `unicorn`, `jid3` merely
    *contains* `d3`, and `security-framework` has `framework` as a suffix
    rather than its leading identity.
    """
    tokens = [t for t in re.split(r"[^a-z0-9]+", (member or "").lower()) if t]
    if not tokens:
        return False
    if tokens[0] == brand:
        return True
    compact = alnum(member)
    if len(brand) >= 4 and compact.startswith(brand):
        return True
    return len(compact) >= 4 and brand.startswith(compact)


def build_aliases(
    corpus,
    families,
    ranking,
    catalog_slugs: set[str],
    sources: dict[str, list[str]],
    min_size: int,
    min_cohesion: float,
    min_key_share: float,
    min_brand_share: float,
    min_sim: float,
    min_margin: float,
    anchor_sim: float = 0.9,
) -> tuple[dict[str, str], dict[str, dict]]:
    label_of = dict(zip(corpus.names, families.labels))
    by_label: dict[int, list[str]] = defaultdict(list)
    for name in corpus.names:
        label = label_of.get(name, -1)
        if label != -1:
            by_label[label].append(name)

    aliases: dict[str, str] = {}
    meta: dict[str, dict] = {}
    family_brand: dict[int, str] = {}

    # -- signal 1: family consensus, anchored by an exact catalog member --
    for label, members in by_label.items():
        if (
            families.size.get(label, 0) < min_size
            or families.cohesion.get(label, 0.0) < min_cohesion
            or families.key_share.get(label, 0.0) < min_key_share
        ):
            continue
        votes = Counter(b for m in members if (b := top1_brand(m, ranking)[0]))
        if not votes:
            continue
        brand, count = votes.most_common(1)[0]
        share = count / sum(votes.values())
        if count < 2 or share < min_brand_share:
            continue
        anchored = any(
            alnum(m) == brand and top1_brand(m, ranking)[1] >= anchor_sim
            for m in members
        )
        if not anchored:
            continue
        family_brand[label] = brand
        for name in members:
            if alnum(name) in catalog_slugs:
                continue  # own slug already is a catalog brand
            own = confident_brand(name, ranking, min_sim, min_margin)
            if own is not None and own != brand:
                continue
            if not _contains_brand(name, brand):
                continue
            if own_source_looks_correct(name, sources):
                continue
            key = name.lower()
            aliases[key] = brand
            meta[key] = {
                "brand": brand,
                "source": "family",
                "brand_share": round(share, 3),
                "family_size": families.size[label],
                "cohesion": round(families.cohesion.get(label, 0.0), 3),
                "key_share": round(families.key_share.get(label, 0.0), 3),
            }

    # -- signal 2: npm scope structure, corroborated by top-1 / family --
    for name in corpus.names:
        lowered = name.lower()
        if not lowered.startswith("@") or "/" not in lowered:
            continue
        scope, pkg = lowered[1:].split("/", 1)
        scope_tokens = [t for t in re.split(r"[^a-z0-9]+", scope) if t]
        pkg_first = re.split(r"[-_]", pkg)[0]
        label = label_of.get(name, -1)
        top_brand, top_sim = top1_brand(name, ranking)
        agreed_brand = family_brand.get(label) or top_brand
        if not agreed_brand or agreed_brand not in catalog_slugs:
            continue
        brand = agreed_brand
        scope_token_signal = (
            brand == alnum(scope)
            or brand in scope_tokens
            or scope.startswith(brand + "-")
        )
        # A package-name token alone (`@superdoc-dev/react`, `@emotion/react`)
        # names the framework the package plugs into, not its brand -- only
        # trust it when the catalog match is itself strong.
        pkg_signal = brand == alnum(pkg_first) and (scope_token_signal or top_sim >= 0.45)
        scope_signal = scope_token_signal or pkg_signal
        if not scope_signal:
            continue
        if alnum(name) in catalog_slugs:
            continue
        own = confident_brand(name, ranking, min_sim, min_margin)
        if own is not None and own != brand:
            continue
        if own_source_looks_correct(name, sources):
            continue
        key = lowered
        if key in aliases:
            continue
        aliases[key] = brand
        meta[key] = {
            "brand": brand,
            "source": "scope",
            "brand_share": 1.0,
            "family_size": families.size.get(label, 0) if label != -1 else 0,
            "cohesion": round(families.cohesion.get(label, 0.0), 3) if label != -1 else 0.0,
            "key_share": round(families.key_share.get(label, 0.0), 3) if label != -1 else 0.0,
        }
    return aliases, meta


async def fetch_icon_docs() -> list[tuple[str, str, str]]:
    """(slug, icon_uri, source_url) for every cached icon.

    Merges the settings-selected DB with the other local env file's DB:
    runs are produced against both (prod Atlas and dev localhost), and a
    scope family validated against only one cache would silently vanish
    depending on which env the builder happens to run under.
    """
    from dotenv import dotenv_values
    from motor.motor_asyncio import AsyncIOMotorClient

    async def from_db(uri: str, db_name: str) -> list[tuple[str, str, str]]:
        client = AsyncIOMotorClient(uri)
        try:
            docs = []
            async for doc in client[db_name]["icons"].find({}, {"icon_uri": 1, "source_url": 1}):
                docs.append((str(doc.get("_id") or ""), doc.get("icon_uri") or "", doc.get("source_url") or ""))
            return docs
        finally:
            client.close()

    merged: dict[str, tuple[str, str, str]] = {}
    other_file = BACKEND / (".env" if (BACKEND / ".env.dev").exists() and settings.mongo_uri and "localhost" in (settings.mongo_uri or "") else ".env.dev")
    other = dotenv_values(other_file) if other_file.exists() else {}
    other_uri = other.get("MONGO_URI") or ""
    # The DB-name default mirrors Settings ("my_mongodb"): .env.dev omits
    # MONGO_DB_NAME, and querying the other env's db name there silently
    # returns an empty icons collection.
    for uri, db_name in [(settings.mongo_uri or "", settings.mongo_db_name), (other_uri, other.get("MONGO_DB_NAME") or "my_mongodb")]:
        if not uri or uri == settings.mongo_uri and merged:
            continue
        try:
            for slug, icon_uri, source_url in await from_db(uri, db_name):
                package = cached_package_name(slug).lower()
                if slug.startswith("pkg:v1:"):
                    merged[package] = (package, icon_uri, source_url)
                else:
                    merged.setdefault(package, (package, icon_uri, source_url))
        except Exception:
            continue
    return list(merged.values())


def build_generic_digests(docs: list[tuple[str, str, str]], min_owners: int) -> list[str]:
    """Discover repeated favicon placeholders across independent package families."""
    groups: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for slug, uri, source_url in docs:
        if "gstatic.com/favicon" not in source_url:
            continue
        owner = source_owner(source_url)
        decoded = decode_data_uri(uri)
        if not decoded or not owner:
            continue
        _, data = decoded
        groups[hashlib.sha256(data).hexdigest()].append((cached_package_name(slug), owner))
    generic = []
    for digest, members in groups.items():
        if len({owner for _, owner in members}) < min_owners:
            continue
        families: list[set[str]] = []
        for slug, _ in members:
            keys = identity_keys(slug)
            if not keys:
                continue
            related = [family for family in families if family & keys]
            if related:
                keys = keys.union(*related)
                families = [family for family in families if family not in related]
            families.append(keys)
        if len(families) >= min_owners:
            generic.append(digest)
    return generic


def build_generic_fingerprints(docs: list[tuple[str, str, str]], generic_digests: list[str]) -> list[dict]:
    """Fingerprint favicon bytes whose digest was already verified across owners."""
    known = set(generic_digests)
    fingerprints: set[tuple[str, str]] = set()
    for _, uri, source_url in docs:
        if "gstatic.com/favicon" not in source_url:
            continue
        decoded = decode_data_uri(uri)
        if not decoded or hashlib.sha256(decoded[1]).hexdigest() not in known:
            continue
        fp = icon_fingerprint(uri)
        if fp and fp[0] != "bytes":
            fingerprints.add(fp)
    return [
        {"kind": kind, "fp": fp, "placeholder": True}
        for kind, fp in sorted(fingerprints)
    ]


def build_scope_families(
    docs: list[tuple[str, str, str]],
    aliases: dict[str, str],
    corpus_names: list[str],
    min_slugs: int,
    min_share: float,
) -> dict[str, dict]:
    """Scopes whose cached icons are visually one logo (@remotion/*).

    Candidates come from both cached slugs and corpus package names,
    grouped by scope; a scope qualifies when at least ``min_slugs`` of its
    members have a cached icon and one fingerprint (or a Hamming-1
    neighbour of it) covers ``min_share`` of those. ``@types/*`` fails
    this by construction: each member icon is a different brand.
    """
    by_slug = {slug.lower(): uri for slug, uri, _u in docs}
    candidates: dict[str, set[str]] = defaultdict(set)
    for slug, _uri, _u in docs:
        if slug.startswith("@") and "/" in slug:
            candidates[slug[1:].split("/", 1)[0]].add(slug.lower())
    for name in corpus_names:
        lowered = name.lower()
        if lowered.startswith("@") and "/" in lowered:
            candidates[lowered[1:].split("/", 1)[0]].add(lowered)

    families: dict[str, dict] = {}
    for scope, members in candidates.items():
        if len(members) < min_slugs:
            continue
        fps = []
        for member in members:
            saved_slug = SLUG_MAP.get(member, member).lower()
            uri = by_slug.get(member) or by_slug.get(saved_slug)
            if uri:
                fp = icon_fingerprint(uri)
                if fp:
                    fps.append(fp)
        if len(fps) < min_slugs:
            continue
        best_count = 0
        for fp in fps:
            count = sum(1 for other in fps if fingerprints_close(fp, other))
            best_count = max(best_count, count)
        share = best_count / len(fps)
        if share < min_share:
            continue
        brands = Counter(
            brand for name, brand in aliases.items()
            if name.startswith(f"@{scope}/")
        )
        families[scope] = {
            "brand": brands.most_common(1)[0][0] if brands else None,
            "members": len(members),
            "dominant_share": round(share, 3),
        }
    return families


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--min-size", type=int, default=3)
    parser.add_argument("--min-cohesion", type=float, default=0.30)
    parser.add_argument("--min-key-share", type=float, default=0.33)
    parser.add_argument("--min-brand-share", type=float, default=0.50)
    parser.add_argument("--min-sim", type=float, default=0.60)
    parser.add_argument("--min-margin", type=float, default=0.10)
    parser.add_argument("--anchor-sim", type=float, default=0.90)
    parser.add_argument("--scope-family-min-slugs", type=int, default=3)
    parser.add_argument("--scope-family-min-share", type=float, default=0.70)
    parser.add_argument("--generic-owners", type=int, default=3)
    args = parser.parse_args()

    corpus = load_corpus()
    print(f"corpus: {len(corpus.names)} names")
    families = build_families(corpus.names)
    pairs, catalog_slug_set = load_catalog()
    catalog_slugs = {str(s) for s in catalog_slug_set}
    sources = historical_sources()

    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
    vectorizer.fit([*corpus.names, *(form for _, form in pairs)])
    ranking = dict(zip(corpus.names, top_brands(corpus.names, vectorizer, pairs)))

    aliases, meta = build_aliases(
        corpus,
        families,
        ranking,
        catalog_slugs,
        sources,
        args.min_size,
        args.min_cohesion,
        args.min_key_share,
        args.min_brand_share,
        args.min_sim,
        args.min_margin,
        args.anchor_sim,
    )
    icon_docs = asyncio.run(fetch_icon_docs())
    generic = build_generic_digests(icon_docs, args.generic_owners)
    generic_set = set(generic)
    family_docs = [
        (slug, uri, source)
        for slug, uri, source in icon_docs
        if (decoded := decode_data_uri(uri)) is not None
        and hashlib.sha256(decoded[1]).hexdigest() not in generic_set
    ]
    scope_families = build_scope_families(
        family_docs, aliases, corpus.names, args.scope_family_min_slugs, args.scope_family_min_share
    )

    payload = {
        "version": 3,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "thresholds": {
            "min_size": args.min_size,
            "min_cohesion": args.min_cohesion,
            "min_key_share": args.min_key_share,
            "min_brand_share": args.min_brand_share,
            "min_sim": args.min_sim,
            "min_margin": args.min_margin,
            "anchor_sim": args.anchor_sim,
            "scope_family_min_slugs": args.scope_family_min_slugs,
            "scope_family_min_share": args.scope_family_min_share,
            "generic_owners": args.generic_owners,
        },
        "aliases": dict(sorted(aliases.items())),
        "alias_meta": meta,
        "scope_families": dict(sorted(scope_families.items())),
        "generic_digests": sorted(generic),
        "generic_fingerprints": build_generic_fingerprints(icon_docs, generic),
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    families_with_brand = len({m["brand"] for m in meta.values()})
    print(f"wrote {out}")
    print(f"  aliases: {len(aliases)} across {families_with_brand} brands")
    print(f"  scope families: {len(scope_families)}")
    print(f"  generic digests: {len(generic)}")
    for name in list(sorted(aliases))[:10]:
        print(f"    {name:<42} -> {aliases[name]}")


if __name__ == "__main__":
    main()
