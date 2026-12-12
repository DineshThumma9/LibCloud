"""Find cached icons that are the same picture under unrelated package names.

A wrong logo is usually not a *unique* wrong image -- it is the same fallback
favicon (react.dev, spring.io, one org avatar) served for many packages. Names
cannot reveal that; pixels can. This hashes every cached raster icon with dHash
and groups near-identical images, then uses the family graph to separate

  * legitimate shared icons (vscode/monaco, fontawesome, @deepseek-ai/dsh-*)
  * suspicious reuse across unrelated families (the false positives)

Usage:
    python ml/icon_phash.py                    # report + CSV
    python ml/icon_phash.py --threshold 4 --top 30
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import csv
import hashlib
import io
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.config import settings  # noqa: E402
from app.storage.mongo import get_client  # noqa: E402
from ml.compare_runs import (  # noqa: E402
    Corpus,
    Families,
    build_families,
    family_key,
    load_corpus,
)

OUT_DIR = BACKEND / "data" / "ml"
TOKEN_RE = re.compile(r"[^a-z0-9]+")
GENERIC_TOKENS = {
    "js", "ts", "react", "node", "core", "cli", "ui", "web", "app", "api",
    "lib", "sdk", "plugin", "vue", "python", "go", "npm", "css", "html",
}
RASTER_PREFIXES = ("data:image/png", "data:image/jpeg", "data:image/webp", "data:image/x-icon")


@dataclass
class Icon:
    slug: str
    digest: str
    dhash: int
    source_url: str


def _pixels(image: Image.Image) -> list[int]:
    getter = getattr(image, "get_flattened_data", None)
    return list(getter()) if getter else list(image.getdata())


def dhash(data: bytes) -> int | None:
    """64-bit difference hash: one bit per horizontal neighbour comparison."""
    try:
        image = Image.open(io.BytesIO(data))
        image = image.convert("RGBA")
        canvas = Image.new("RGBA", image.size, (255, 255, 255, 255))
        gray = Image.alpha_composite(canvas, image).convert("L").resize((9, 8), Image.LANCZOS)
    except Exception:
        return None
    pixels = _pixels(gray)
    bits = 0
    for y in range(8):
        row = pixels[y * 9:(y + 1) * 9]
        for x in range(8):
            bits = (bits << 1) | (row[x] > row[x + 1])
    return bits


async def load_icons() -> tuple[list[Icon], int]:
    client = get_client()
    collection = client[settings.mongo_db_name]["icons"]
    icons: list[Icon] = []
    skipped = 0
    async for doc in collection.find({}, {"icon_uri": 1, "source_url": 1}):
        uri = doc.get("icon_uri") or ""
        if not uri.startswith(RASTER_PREFIXES):
            skipped += 1
            continue
        try:
            data = base64.b64decode(uri.split(",", 1)[1])
        except Exception:
            skipped += 1
            continue
        value = dhash(data)
        if value is None:
            skipped += 1
            continue
        icons.append(
            Icon(
                slug=doc["_id"],
                digest=hashlib.sha256(data).hexdigest(),
                dhash=value,
                source_url=doc.get("source_url") or "",
            )
        )
    return icons, skipped


class DSU:
    def __init__(self, n: int):
        self.parent = list(range(n))

    def find(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def group_icons(icons: list[Icon], threshold: int) -> list[list[Icon]]:
    dsu = DSU(len(icons))
    by_digest: dict[str, int] = {}
    for idx, icon in enumerate(icons):
        if icon.digest in by_digest:
            dsu.union(by_digest[icon.digest], idx)
        else:
            by_digest[icon.digest] = idx
    for i in range(len(icons)):
        for j in range(i + 1, len(icons)):
            if (icons[i].dhash ^ icons[j].dhash).bit_count() <= threshold:
                dsu.union(i, j)
    groups: dict[int, list[Icon]] = defaultdict(list)
    for idx, icon in enumerate(icons):
        groups[dsu.find(idx)].append(icon)
    return [members for members in groups.values() if len(members) > 1]


def common_tokens(slugs: list[str], min_share: float = 0.7) -> list[str]:
    counts: dict[str, int] = defaultdict(int)
    for slug in slugs:
        for token in {t for t in TOKEN_RE.split(slug.lower()) if len(t) >= 3 and t not in GENERIC_TOKENS}:
            counts[token] += 1
    need = max(2, int(len(slugs) * min_share + 0.999))
    return sorted((t for t, c in counts.items() if c >= need), key=lambda t: -counts[t])


def evaluate(
    members: list[Icon], corpus: Corpus, families: Families, family_of: dict[str, int]
) -> tuple[str, list[str], list[str]]:
    slugs = [icon.slug for icon in members]
    names = sorted({name for slug in slugs for name in corpus.names_by_slug.get(slug, ())})
    cohesive = set()
    for name in names:
        label = family_of.get(name, -1)
        if label == -1:
            continue
        if (
            families.size.get(label, 0) >= 3
            and families.cohesion.get(label, 0.0) >= 0.3
            and families.key_share.get(label, 0.0) >= 0.5
        ):
            cohesive.add(family_key(name))
    tokens = common_tokens(slugs)
    if tokens:
        # Members share a brand-ish token (dsh, fortawesome, webpack, ...): one family.
        verdict = "likely-ok"
    elif not names:
        verdict = "unknown"
    elif len(cohesive) >= 2:
        verdict = "suspicious"
    else:
        verdict = "likely-ok"
    return verdict, sorted(cohesive), tokens


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--threshold", type=int, default=6, help="max Hamming distance for a duplicate")
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--only", choices=["suspicious", "likely-ok", "unknown"], default=None)
    args = parser.parse_args()

    icons, skipped = asyncio.run(load_icons())
    print(f"hashed {len(icons)} raster icons, skipped {skipped} (svg / undecodable)")

    corpus = load_corpus()
    print(f"corpus: {len(corpus.names)} names, {len(corpus.names_by_slug)} slugs")
    families = build_families(corpus.names)
    family_of = dict(zip(corpus.names, families.labels))

    groups = group_icons(icons, args.threshold)
    rows = []
    for members in groups:
        verdict, cohesive, tokens = evaluate(members, corpus, families, family_of)
        rows.append({"verdict": verdict, "members": members, "families": cohesive, "tokens": tokens})

    order = {"suspicious": 0, "unknown": 1, "likely-ok": 2}
    rows.sort(key=lambda r: (order[r["verdict"]], -len(r["members"])))
    counts = defaultdict(int)
    for row in rows:
        counts[row["verdict"]] += len(row["members"])
    print(
        f"groups: {len(rows)}  "
        + "  ".join(f"{k}={sum(1 for r in rows if r['verdict'] == k)} ({counts[k]} icons)"
                    for k in ("suspicious", "likely-ok", "unknown"))
    )

    shown = [row for row in rows if args.only is None or row["verdict"] == args.only][: args.top]
    for row in shown:
        members = row["members"]
        print(f"\n[{len(members):>2}] {row['verdict']}  families={','.join(row['families'][:4]) or '-'}"
              f"  tokens={','.join(row['tokens'][:3]) or '-'}")
        print("     " + ", ".join(icon.slug for icon in members)[:150])
        print("     from " + (members[0].source_url or "-")[:100])

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / "icon_duplicates.csv"
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["group", "verdict", "size", "families", "common_tokens", "slugs", "source_urls"])
        for idx, row in enumerate(rows):
            writer.writerow([
                idx,
                row["verdict"],
                len(row["members"]),
                "|".join(row["families"]),
                "|".join(row["tokens"]),
                "|".join(icon.slug for icon in row["members"]),
                "|".join(icon.source_url for icon in row["members"]),
            ])
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
