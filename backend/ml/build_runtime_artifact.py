"""Export the offline family model into the small artifact the runtime loads.

The runtime (`app/services/ml_runtime.py`) has no scikit-learn and never
touches the network. This script does the learning once, from historical run
CSVs plus the icon cache, and writes:

  * ``aliases``         family member -> canonical catalog brand
  * ``generic_digests`` SHA-256 of placeholder images reused across domains

Usage:
    python ml/build_runtime_artifact.py
    python ml/build_runtime_artifact.py --out app/data/ml_runtime.json --min-cohesion 0.45
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402

from app.config import settings  # noqa: E402
from app.storage.mongo import get_client  # noqa: E402
from ml.compare_runs import (  # noqa: E402
    build_families,
    load_catalog,
    load_corpus,
    top_brands,
)
from ml.icon_phash import source_owner  # noqa: E402

DEFAULT_OUT = BACKEND / "app" / "data" / "ml_runtime.json"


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
    return brand if sim >= min_sim and margin >= min_margin else None


def build_aliases(
    corpus,
    families,
    ranking,
    min_size: int,
    min_cohesion: float,
    min_key_share: float,
    min_brand_share: float,
    min_sim: float,
    min_margin: float,
) -> tuple[dict[str, str], dict[str, dict]]:
    label_of = dict(zip(corpus.names, families.labels))
    by_label: dict[int, list[str]] = defaultdict(list)
    for name in corpus.names:
        label = label_of.get(name, -1)
        if label != -1:
            by_label[label].append(name)

    aliases: dict[str, str] = {}
    meta: dict[str, dict] = {}
    for label, members in by_label.items():
        if (
            families.size.get(label, 0) < min_size
            or families.cohesion.get(label, 0.0) < min_cohesion
            or families.key_share.get(label, 0.0) < min_key_share
        ):
            continue
        brands = [brand for name in members if (brand := confident_brand(name, ranking, min_sim, min_margin))]
        if len(brands) < 2:
            continue
        family_brand, count = Counter(brands).most_common(1)[0]
        share = count / len(brands)
        if share < min_brand_share:
            continue
        for name in members:
            own = confident_brand(name, ranking, min_sim, min_margin)
            if own is not None and own != family_brand:
                # A distinct brand inside the cluster keeps its own logo; never
                # collapse e.g. a genuinely different product into the majority.
                continue
            key = name.lower()
            aliases[key] = family_brand
            meta[key] = {
                "brand": family_brand,
                "brand_share": round(share, 3),
                "family_size": families.size[label],
                "cohesion": round(families.cohesion.get(label, 0.0), 3),
                "key_share": round(families.key_share.get(label, 0.0), 3),
            }
    return aliases, meta


def _decode_uri(uri: str) -> bytes | None:
    if not uri or "," not in uri:
        return None
    try:
        head, raw = uri.split(",", 1)
        if ";base64" in head:
            return base64.b64decode(raw + "=" * (-len(raw) % 4))
        return unquote(raw).encode("utf-8")
    except Exception:
        return None


async def build_generic_digests(min_owners: int) -> list[str]:
    """Images with identical bytes under unrelated source owners are placeholders."""
    client = get_client()
    collection = client[settings.mongo_db_name]["icons"]
    groups: dict[str, list[str]] = defaultdict(list)
    async for doc in collection.find({}, {"icon_uri": 1, "source_url": 1}):
        data = _decode_uri(doc.get("icon_uri") or "")
        if not data:
            continue
        groups[hashlib.sha256(data).hexdigest()].append(source_owner(doc.get("source_url") or ""))
    generic = []
    for digest, owners in groups.items():
        distinct = {owner for owner in owners if owner}
        if len(distinct) >= min_owners:
            generic.append(digest)
    return generic


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--min-size", type=int, default=3)
    parser.add_argument("--min-cohesion", type=float, default=0.45)
    parser.add_argument("--min-key-share", type=float, default=0.70)
    parser.add_argument("--min-brand-share", type=float, default=0.70)
    parser.add_argument("--min-sim", type=float, default=0.60)
    parser.add_argument("--min-margin", type=float, default=0.10)
    parser.add_argument("--generic-owners", type=int, default=2)
    args = parser.parse_args()

    corpus = load_corpus()
    print(f"corpus: {len(corpus.names)} names")
    families = build_families(corpus.names)
    pairs, _catalog_slugs = load_catalog()

    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
    vectorizer.fit([*corpus.names, *(form for _, form in pairs)])
    ranking = dict(zip(corpus.names, top_brands(corpus.names, vectorizer, pairs)))

    aliases, meta = build_aliases(
        corpus,
        families,
        ranking,
        args.min_size,
        args.min_cohesion,
        args.min_key_share,
        args.min_brand_share,
        args.min_sim,
        args.min_margin,
    )
    generic = asyncio.run(build_generic_digests(args.generic_owners))

    payload = {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "thresholds": {
            "min_size": args.min_size,
            "min_cohesion": args.min_cohesion,
            "min_key_share": args.min_key_share,
            "min_brand_share": args.min_brand_share,
            "min_sim": args.min_sim,
            "min_margin": args.min_margin,
            "generic_owners": args.generic_owners,
        },
        "aliases": dict(sorted(aliases.items())),
        "alias_meta": meta,
        "generic_digests": sorted(generic),
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    families_with_brand = len({m["brand"] for m in meta.values()})
    print(f"wrote {out}")
    print(f"  aliases: {len(aliases)} across {families_with_brand} brands")
    print(f"  generic digests: {len(generic)}")
    for name in list(sorted(aliases))[:10]:
        print(f"    {name:<42} -> {aliases[name]}")


if __name__ == "__main__":
    main()
