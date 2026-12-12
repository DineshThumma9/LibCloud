"""Build one feature row per (run, package) from everything the pipeline persists.

This is the table a noise/FP classifier would train on, and the table a reviewer
can sort by suspicion today. It joins the run CSVs with the catalog and the
family graph; no decisions are made here.

The 2026-12-12 run-schema change added raw_name / language / dep_origin /
origin_path to resolved.csv. Older runs keep them empty, so watch the metadata
coverage printed at the end.

Usage:
    python ml/features.py                     # all runs in data/runs
    python ml/features.py --users koala73 ... # only some users
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.constants.constants import is_generic_host  # noqa: E402
from ml.compare_runs import (  # noqa: E402
    all_run_dirs,
    build_families,
    family_key,
    host_brand,
    load_catalog,
    name_of,
    read_csv,
    top_brands,
    unquote,
)

OUT_DIR = BACKEND / "data" / "ml"
KINDS = (
    ("resolved", "resolved.csv"),
    ("failed", "failed_icons.csv"),
    ("unnormalized", "unnormalized.csv"),
    ("filtered", "filtered.csv"),
)
STATUS_ORDER = ("resolved", "failed", "unnormalized", "filtered")


@dataclass
class Observation:
    run_id: str
    user: str
    name: str
    counts: Counter = field(default_factory=Counter)
    slug: str = ""
    slug_tried: str = ""
    method: str = ""
    source_url: str = ""
    reason: str = ""
    raw_name: str = ""
    language: str = ""
    dep_origin: str = ""
    origin_path: str = ""

    def note(self, key: str, value: str) -> None:
        if value and not getattr(self, key):
            setattr(self, key, value)

    @property
    def status(self) -> str:
        for kind in STATUS_ORDER:
            if self.counts[kind]:
                return kind
        return "unknown"


def load_phash_groups() -> dict[str, tuple[int, str]]:
    """slug -> (group, verdict) from icon_phash.py, when that report exists."""
    path = OUT_DIR / "icon_duplicates.csv"
    if not path.exists():
        return {}
    groups: dict[str, tuple[int, str]] = {}
    for row in csv.DictReader(path.open()):
        for slug in row.get("slugs", "").split("|"):
            if slug:
                groups.setdefault(slug, (int(row["group"]), row["verdict"]))
    return groups


def collect(users: set[str] | None) -> list[Observation]:
    observations: dict[tuple[str, str], Observation] = {}
    for path in all_run_dirs():
        user = path.parent.name
        if users and user not in users:
            continue
        for kind, filename in KINDS:
            for row in read_csv(path / filename):
                name = name_of(row)
                if not name:
                    continue
                obs = observations.setdefault(
                    (path.name, name), Observation(run_id=path.name, user=user, name=name)
                )
                obs.counts[kind] += 1
                if kind == "resolved":
                    obs.note("slug", unquote(row.get("slug")))
                    obs.note("method", row.get("method", ""))
                    obs.note("source_url", row.get("source_url", ""))
                elif kind == "failed":
                    obs.note("slug_tried", unquote(row.get("slug_tried")))
                if kind in ("filtered", "failed"):
                    obs.note("reason", row.get("reason", ""))
                obs.note("raw_name", unquote(row.get("raw_name")))
                obs.note("language", row.get("language", ""))
                obs.note("dep_origin", row.get("dep_origin", ""))
                obs.note("origin_path", row.get("origin_path", ""))
                try:
                    obs.counts["mentions"] = max(obs.counts["mentions"], int(float(row.get("count") or 0)))
                except ValueError:
                    pass
    return list(observations.values())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--users", nargs="*", default=None)
    args = parser.parse_args()

    observations = collect(set(args.users) if args.users else None)
    if not observations:
        raise SystemExit("no run CSVs found")
    print(f"observations: {len(observations)} (run, package) pairs across {len({o.run_id for o in observations})} runs")

    names = sorted({o.name for o in observations})
    catalog_pairs, catalog_slugs = load_catalog()
    from sklearn.feature_extraction.text import TfidfVectorizer

    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
    vectorizer.fit([*names, *[form for _, form in catalog_pairs]])
    ranking = dict(zip(names, top_brands(names, vectorizer, catalog_pairs)))

    families = build_families(names)
    family_of = dict(zip(names, families.labels))
    phash = load_phash_groups()
    print(f"phash groups: {len({g for g, _ in phash.values()})} covering {len(phash)} slugs")

    runs_by_name: dict[str, set[str]] = defaultdict(set)
    users_by_name: dict[str, set[str]] = defaultdict(set)
    names_by_slug: dict[str, set[str]] = defaultdict(set)
    for obs in observations:
        runs_by_name[obs.name].add(obs.run_id)
        users_by_name[obs.name].add(obs.user)
        if obs.slug:
            names_by_slug[obs.slug].add(obs.name)

    rows = []
    for obs in observations:
        brands = ranking[obs.name]
        brand, sim = brands[0] if brands else ("", 0.0)
        margin = sim - brands[1][1] if len(brands) > 1 else sim
        label = family_of.get(obs.name, -1)
        host = host_brand(obs.source_url) or ""
        source_host = ""
        if obs.source_url:
            source_host = (obs.source_url.split("/")[2] if "//" in obs.source_url else "").lower()
        scope = obs.name[1:].split("/", 1)[0] if obs.name.startswith("@") and "/" in obs.name else ""
        rows.append({
            "run_id": obs.run_id,
            "user": obs.user,
            "name": obs.name,
            "status": obs.status,
            "resolved": int(bool(obs.counts["resolved"])),
            "failed": int(bool(obs.counts["failed"])),
            "unnormalized": int(bool(obs.counts["unnormalized"])),
            "filtered": int(bool(obs.counts["filtered"])),
            "mentions": obs.counts["mentions"],
            "n_runs": len(runs_by_name[obs.name]),
            "n_users": len(users_by_name[obs.name]),
            "raw_name": obs.raw_name,
            "language": obs.language,
            "dep_origin": obs.dep_origin,
            "origin_path": obs.origin_path,
            "slug": obs.slug,
            "slug_in_catalog": int(obs.slug in catalog_slugs) if obs.slug else "",
            "slug_reuse": len(names_by_slug[obs.slug]) if obs.slug else "",
            "method": obs.method,
            "source_url": obs.source_url,
            "source_host": source_host,
            "is_generic_host": int(is_generic_host(source_host)) if source_host else "",
            "host_brand": host,
            "phash_group": phash.get(obs.slug, (-1, ""))[0] if obs.slug else "",
            "phash_verdict": phash.get(obs.slug, (-1, ""))[1] if obs.slug else "",
            "brand_top": brand,
            "brand_sim": round(sim, 3),
            "brand_margin": round(margin, 3),
            "family_label": label,
            "family_size": families.size.get(label, 0),
            "family_cohesion": round(families.cohesion.get(label, 0.0), 3),
            "family_key_share": round(families.key_share.get(label, 0.0), 3),
            "family_key": family_key(obs.name),
            "name_len": len(obs.name),
            "n_segments": len([p for p in obs.name.replace("/", "-").split("-") if p]),
            "scope": scope,
            "reason": obs.reason,
        })

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / "features.csv"
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    print(f"wrote {out} ({len(rows)} rows, {len(rows[0])} columns)")
    print("\nstatus:", dict(Counter(row["status"] for row in rows)))
    for column in ("raw_name", "language", "dep_origin", "origin_path", "method", "source_url"):
        filled = sum(1 for row in rows if row.get(column))
        print(f"  {column:<14} filled {filled / len(rows):>6.0%}")
    resolved_rows = [row for row in rows if row["resolved"]]
    if resolved_rows:
        weak = [row for row in resolved_rows if row["brand_sim"] < 0.15]
        print(f"  resolved with brand_sim<0.15: {len(weak)} ({len(weak) / len(resolved_rows):.0%}) "
              "-- fallback-looking icons")
        suspect = [row for row in resolved_rows if row["phash_verdict"] == "suspicious"]
        print(f"  resolved in a suspicious phash group: {len(suspect)} "
              f"(names: {', '.join(sorted({row['name'] for row in suspect})[:6])})")


if __name__ == "__main__":
    main()
