"""Find cached icons that are the same picture under unrelated package names.

A wrong logo is usually not a *unique* wrong image -- it is the same fallback
favicon (codeberg, react, one org avatar) served for many packages. Names
cannot reveal that; pixels can. Raster icons are compared with a 64-bit dHash,
SVGs by normalized path data. Each duplicate group is then classified as

  * likely-ok  -- shared brand token or one cohesive family (vscode, fontawesome)
  * generic    -- identical bytes under different owners (a placeholder, not a logo)
  * review     -- one image reused across unrelated names (the false positives)

Usage:
    python ml/icon_phash.py                    # exact bytes + Hamming <= 1
    python ml/icon_phash.py --only review
    python ml/icon_phash.py --threshold 6 --top 30   # looser, noisier
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import io
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

from PIL import Image

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.config import settings  # noqa: E402
from app.identity import cached_package_name  # noqa: E402
from app.storage.mongo import get_client  # noqa: E402
from ml.compare_runs import (  # noqa: E402
    Corpus,
    Families,
    build_families,
    family_key,
    host_brand,
    load_corpus,
)

OUT_DIR = BACKEND / "data" / "ml"
TOKEN_RE = re.compile(r"[^a-z0-9]+")
GENERIC_TOKENS = {
    "js", "ts", "react", "node", "core", "cli", "ui", "web", "app", "api",
    "lib", "sdk", "plugin", "vue", "python", "go", "npm", "css", "html",
}
RASTER_PREFIXES = ("data:image/png", "data:image/jpeg", "data:image/webp", "data:image/x-icon")
SVG_PREFIX = "data:image/svg+xml"
PATH_RE = re.compile(r'\sd="([^"]+)"')


@dataclass
class Icon:
    slug: str
    digest: str
    dhash: int | None
    svg_key: str
    source_url: str


def _pixels(image: Image.Image) -> list[int]:
    getter = getattr(image, "get_flattened_data", None)
    return list(getter()) if getter else list(image.getdata())


def decode_data_uri(uri: str) -> bytes | None:
    from app.services.icon_fingerprint import decode_data_uri as _decode_data_uri

    decoded = _decode_data_uri(uri)
    return decoded[1] if decoded else None


def svg_key(data: bytes) -> str | None:
    """Hash only the shape data, so recolored/reindented copies still match."""
    text = data.decode("utf-8", "replace")
    paths = PATH_RE.findall(text)
    if not paths:
        return None
    normalized = "|".join(re.sub(r"[\s,]+", " ", path).strip() for path in paths)
    return hashlib.sha256(normalized.encode()).hexdigest()[:16]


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
        is_svg = uri.startswith(SVG_PREFIX)
        if not is_svg and not uri.startswith(RASTER_PREFIXES):
            skipped += 1
            continue
        data = decode_data_uri(uri)
        if data is None:
            skipped += 1
            continue
        key = svg_key(data) if is_svg else None
        value = None if is_svg else dhash(data)
        if key is None and value is None:
            skipped += 1
            continue
        icons.append(
            Icon(
                slug=cached_package_name(doc["_id"]),
                digest=hashlib.sha256(data).hexdigest(),
                dhash=value,
                svg_key=key or "",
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
            left, right = icons[i], icons[j]
            if left.svg_key and left.svg_key == right.svg_key:
                dsu.union(i, j)
            elif (
                left.dhash is not None
                and right.dhash is not None
                and (left.dhash ^ right.dhash).bit_count() <= threshold
            ):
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


def source_owner(url: str) -> str:
    """Best-effort owner of a source asset: GitHub org/user, favicon target, CDN slug."""
    if not url:
        return ""
    if "cdn.simpleicons.org/" in url:
        return url.rsplit("/", 1)[-1].split("?")[0].lower()
    match = re.search(r"https?://(?:raw\.githubusercontent\.com|github\.com)/([^/?#]+)", url)
    if match:
        owner = match.group(1).lower().removesuffix(".png")
        # github/explore holds topic artwork, not a package owner.
        return "" if owner in {"github", "explore"} else owner
    match = re.search(r"[?&]url=([^&]+)", url)
    if match:
        target = urlparse(unquote(match.group(1))).netloc.lower().removeprefix("www.")
        return target.split(".")[0] if target else ""
    return host_brand(url) or ""


def evaluate(
    members: list[Icon], corpus: Corpus, families: Families, family_of: dict[str, int]
) -> tuple[str, list[str], list[str], list[str], int]:
    """Classify a duplicate-image group as a family, a generic placeholder, or review.

    The group is only ever a review funnel: pixels prove an image is *reused*,
    not that reuse is wrong. A shared token or one cohesive family means the
    reuse is expected; identical bytes under different owners means a generic
    fallback was served (gstatic/GitHub placeholders), not a logo at all.
    """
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
            cohesive.add(label)
    tokens = common_tokens(slugs)
    owners = sorted({owner for owner in map(lambda icon: source_owner(icon.source_url), members) if owner})
    identical = len({icon.digest for icon in members}) == 1
    if tokens or len(cohesive) == 1:
        verdict = "likely-ok"
    elif identical and len(owners) >= 2:
        # Two domains cannot return the same real favicon: it is a fallback image.
        verdict = "generic"
    else:
        verdict = "review"
    labels = sorted({family_key(name) for name in names if family_of.get(name, -1) in cohesive})
    return verdict, labels, tokens, owners, len(cohesive)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--threshold", type=int, default=1, help="max Hamming distance for a near-duplicate")
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--only", choices=["review", "generic", "likely-ok"], default=None)
    args = parser.parse_args()

    icons, skipped = asyncio.run(load_icons())
    print(f"hashed {len(icons)} icons (raster dHash + svg path data), skipped {skipped}")

    corpus = load_corpus()
    print(f"corpus: {len(corpus.names)} names, {len(corpus.names_by_slug)} slugs")
    families = build_families(corpus.names)
    family_of = dict(zip(corpus.names, families.labels))

    groups = group_icons(icons, args.threshold)
    rows = []
    for members in groups:
        verdict, labels, tokens, owners, clusters = evaluate(members, corpus, families, family_of)
        rows.append({"verdict": verdict, "members": members, "families": labels,
                     "tokens": tokens, "owners": owners, "clusters": clusters})

    order = {"review": 0, "generic": 1, "likely-ok": 2}
    rows.sort(key=lambda r: (order[r["verdict"]], -len(r["members"])))
    counts = defaultdict(int)
    for row in rows:
        counts[row["verdict"]] += len(row["members"])
    print(
        f"groups: {len(rows)}  "
        + "  ".join(f"{k}={sum(1 for r in rows if r['verdict'] == k)} ({counts[k]} icons)"
                    for k in ("review", "generic", "likely-ok"))
    )

    shown = [row for row in rows if args.only is None or row["verdict"] == args.only][: args.top]
    for row in shown:
        members = row["members"]
        print(f"\n[{len(members):>2}] {row['verdict']}  families={','.join(row['families'][:4]) or '-'}"
              f"  tokens={','.join(row['tokens'][:3]) or '-'}  owners={','.join(row['owners'][:3]) or '-'}")
        print("     " + ", ".join(icon.slug for icon in members)[:150])
        print("     from " + (members[0].source_url or "-")[:100])

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / "icon_duplicates.csv"
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["group", "verdict", "size", "families", "clusters", "common_tokens",
                         "owners", "slugs", "source_urls"])
        for idx, row in enumerate(rows):
            writer.writerow([
                idx,
                row["verdict"],
                len(row["members"]),
                "|".join(row["families"]),
                row["clusters"],
                "|".join(row["tokens"]),
                "|".join(row["owners"]),
                "|".join(icon.slug for icon in row["members"]),
                "|".join(icon.source_url for icon in row["members"]),
            ])
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
