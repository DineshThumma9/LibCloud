"""Offline experiment: discover package-name families with char-n-gram TF-IDF + HDBSCAN.

Reads the per-run CSVs under data/runs/, clusters every package name by lexical
similarity, and prints the families it found so they can be judged by eye.
Nothing here runs at request time and nothing is written back to the app's
constants or regex tables -- it only emits a report.

There is no clean ground truth for "same family" in the data we have (the
resolved `slug` is per-package, e.g. `langchain-cerebras -> langchain-cerebras`,
so it cannot be used as a brand label). Judge the output by reading the clusters.

Usage:
    python ml/family_finder.py                        # cluster + report
    python ml/family_finder.py --compare              # size/granularity sweep
    python ml/family_finder.py --include unnormalized filtered --min-size 5
"""

from __future__ import annotations

import argparse
import csv
import math
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from sklearn.cluster import HDBSCAN
from sklearn.feature_extraction.text import TfidfVectorizer

BACKEND = Path(__file__).resolve().parent.parent
RUNS_DIR = BACKEND / "data" / "runs"
OUT_DIR = BACKEND / "data" / "ml"

SOURCES = ("resolved", "failed", "unnormalized", "filtered")
SEGMENT_RE = re.compile(r"[-_/@.]+")


@dataclass
class NameRecord:
    name: str
    sources: set[str] = field(default_factory=set)
    slugs: Counter = field(default_factory=Counter)
    languages: set[str] = field(default_factory=set)
    reasons: Counter = field(default_factory=Counter)
    count: int = 0

    @property
    def slug(self) -> str | None:
        return self.slugs.most_common(1)[0][0] if self.slugs else None


def load_names(runs_dir: Path, include: set[str]) -> dict[str, NameRecord]:
    records: dict[str, NameRecord] = {}
    for path in sorted(runs_dir.glob("*/*/*.csv")):
        if path.stem not in include:
            continue
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                name = _text(row, "norm_name", "cleaned_name", "raw_name")
                if not name:
                    continue
                rec = records.setdefault(name, NameRecord(name))
                rec.sources.add(path.stem)
                slug = _text(row, "slug", "slug_tried")
                if slug:
                    rec.slugs[slug] += 1
                for lang in (_text(row, "language"), _text(row, "dep_origin")):
                    if lang:
                        rec.languages.add(lang)
                reason = _text(row, "reason")
                if reason:
                    rec.reasons[reason] += 1
                rec.count += _int(row.get("count"))
    return records


def _text(row: dict, *keys: str) -> str:
    for key in keys:
        value = (row.get(key) or "").strip()
        if value:
            return value
    return ""


def _int(value: str | None) -> int:
    try:
        return int(float(value or 0))
    except (TypeError, ValueError):
        return 0


def family_key(name: str) -> str:
    """Crude 'brand' guess: npm scope, owner, or first hyphenated segment."""
    lowered = name.lower()
    if lowered.startswith("@") and "/" in lowered:
        return lowered[1:].split("/", 1)[0]
    if "/" in lowered:
        return lowered.split("/", 1)[0]
    return SEGMENT_RE.split(lowered, 1)[0]


@dataclass
class Config:
    analyzer: str = "char_wb"
    ngram_min: int = 3
    ngram_max: int = 5
    min_df: int = 1
    min_cluster_size: int = 4
    min_samples: int = 1
    selection: str = "leaf"

    @property
    def label(self) -> str:
        return f"{self.analyzer}{self.ngram_min}-{self.ngram_max} mcs={self.min_cluster_size} ms={self.min_samples} {self.selection}"


def vectorize(names: list[str], cfg: Config) -> TfidfVectorizer:
    vectorizer = TfidfVectorizer(
        analyzer=cfg.analyzer,
        ngram_range=(cfg.ngram_min, cfg.ngram_max),
        min_df=cfg.min_df,
        sublinear_tf=True,
        lowercase=True,
    )
    vectorizer.fit(names)
    return vectorizer


def cluster(matrix, cfg: Config) -> np.ndarray:
    model = HDBSCAN(
        min_cluster_size=cfg.min_cluster_size,
        min_samples=cfg.min_samples,
        metric="cosine",
        cluster_selection_method=cfg.selection,
        n_jobs=-1,
    )
    return model.fit_predict(matrix)


@dataclass
class Summary:
    clusters: int
    noise: int
    biggest: int
    median: float
    cohesion: float


def mean_pairwise_cosine(matrix) -> float:
    n = matrix.shape[0]
    if n < 2:
        return 1.0
    sims = (matrix @ matrix.T).toarray()
    return float((sims.sum() - np.trace(sims)) / (n * (n - 1)))


def summarize(labels: np.ndarray, matrix, cfg: Config) -> Summary:
    sizes = Counter(labels.tolist())
    noise = sizes.pop(-1, 0)
    per_cluster = {}
    for label in sizes:
        idxs = np.flatnonzero(labels == label)
        per_cluster[label] = mean_pairwise_cosine(matrix[idxs])
    return Summary(
        clusters=len(sizes),
        noise=noise,
        biggest=max(sizes.values(), default=0),
        median=float(np.median(list(sizes.values()))) if sizes else 0.0,
        cohesion=float(np.mean(list(per_cluster.values()))) if per_cluster else 0.0,
    )


def cluster_report(
    names: list[str],
    labels: np.ndarray,
    matrix,
    records: dict[str, NameRecord],
    global_df: Counter,
    total: int,
) -> list[dict]:
    groups: dict[int, list[int]] = defaultdict(list)
    for idx, label in enumerate(labels):
        if label != -1:
            groups[label].append(idx)

    rows = []
    for label, idxs in groups.items():
        members = [names[i] for i in idxs]
        n = len(idxs)
        idx_array = np.asarray(idxs)
        cohesion = mean_pairwise_cosine(matrix[idx_array])

        segments = Counter()
        for name in members:
            for seg in set(SEGMENT_RE.split(name.lower())):
                if seg:
                    segments[seg] += 1
        distinctive = sorted(
            ((seg, c) for seg, c in segments.items() if c > 1),
            key=lambda item: item[1] * math.log(total / max(global_df[item[0]], 1)),
            reverse=True,
        )[:3]
        keys = Counter(family_key(name) for name in members)
        rows.append(
            {
                "cluster": label,
                "size": n,
                "cohesion": cohesion,
                "key": keys.most_common(1)[0][0],
                "key_share": keys.most_common(1)[0][1] / n,
                "distinctive": [seg for seg, _ in distinctive],
                "members": sorted(members, key=lambda name: (-records[name].count, name)),
            }
        )
    rows.sort(key=lambda row: (-row["size"], row["key"]))
    return rows


def segment_df(names: list[str]) -> Counter:
    df: Counter = Counter()
    for name in names:
        for seg in set(SEGMENT_RE.split(name.lower())):
            if seg:
                df[seg] += 1
    return df


def print_report(rows: list[dict], top: int, min_size: int, min_cohesion: float, min_key_share: float) -> None:
    kept = [row for row in rows if row["size"] >= min_size]
    shown = [
        row
        for row in kept
        if row["cohesion"] >= min_cohesion and row["key_share"] >= min_key_share
    ][:top]
    print(
        f"\nfamilies: {len(rows)} total -> {len(kept)} >= {min_size} members "
        f"-> {len(shown)} pass cohesion>={min_cohesion} & key-share>={min_key_share}"
    )
    for row in shown:
        print(
            f"\n[{row['size']:>3}] key={row['key']:<16} share={row['key_share']:.0%} "
            f"cohesion={row['cohesion']:.2f}"
        )
        if row["distinctive"]:
            print(f"      tokens: {', '.join(row['distinctive'])}")
        preview = row["members"][:8]
        print(f"      {', '.join(preview)}")
        if len(row["members"]) > len(preview):
            print(f"      ... +{len(row['members']) - len(preview)} more")


def write_csvs(rows: list[dict], names: list[str], labels: np.ndarray, records: dict[str, NameRecord]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with (OUT_DIR / "families.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["cluster", "size", "key", "key_share", "cohesion", "distinctive", "members"])
        for row in rows:
            writer.writerow(
                [
                    row["cluster"],
                    row["size"],
                    row["key"],
                    round(row["key_share"], 3),
                    round(row["cohesion"], 3),
                    "|".join(row["distinctive"]),
                    "|".join(row["members"]),
                ]
            )

    with (OUT_DIR / "assignments.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["name", "cluster", "resolved_slug", "languages", "sources", "count"])
        for name, label in zip(names, labels):
            rec = records[name]
            writer.writerow(
                [
                    name,
                    label,
                    rec.slug or "",
                    "|".join(sorted(rec.languages)),
                    "|".join(sorted(rec.sources)),
                    rec.count,
                ]
            )
    print(f"\nwrote {OUT_DIR / 'families.csv'}")
    print(f"wrote {OUT_DIR / 'assignments.csv'}")


def run(args: argparse.Namespace) -> None:
    include = {"resolved", "failed"} | set(args.include)
    records = load_names(RUNS_DIR, include)
    names = sorted(records)
    if not names:
        sys.exit(f"no names found under {RUNS_DIR}")
    print(f"names={len(names)}  resolved={sum(1 for r in records.values() if r.slug)}  sources={sorted(include)}")

    if args.compare:
        print(
            f"\n{'config':<38}{'clusters':>9}{'noise':>8}{'biggest':>9}"
            f"{'median':>8}{'cohesion':>10}"
        )
        grid = [
            ("char_wb", (3, 5), 2, "leaf"),
            ("char_wb", (3, 5), 4, "leaf"),
            ("char_wb", (3, 5), 8, "leaf"),
            ("char", (3, 5), 4, "leaf"),
            ("char", (3, 4), 4, "leaf"),
            ("word", (1, 2), 4, "leaf"),
            ("char_wb", (3, 5), 4, "eom"),
            ("char_wb", (3, 5), 12, "eom"),
        ]
        for analyzer, (lo, hi), mcs, selection in grid:
            cfg = Config(analyzer=analyzer, ngram_min=lo, ngram_max=hi, min_cluster_size=mcs, selection=selection)
            matrix = vectorize(names, cfg).transform(names)
            labels = cluster(matrix, cfg)
            s = summarize(labels, matrix, cfg)
            print(
                f"{cfg.label:<38}{s.clusters:>9}{s.noise / len(names):>8.0%}"
                f"{s.biggest:>9}{s.median:>8.0f}{s.cohesion:>10.2f}"
            )
        return

    cfg = Config(
        analyzer=args.analyzer,
        ngram_min=args.ngram_min,
        ngram_max=args.ngram_max,
        min_df=args.min_df,
        min_cluster_size=args.min_cluster_size,
        min_samples=args.min_samples,
        selection=args.selection,
    )
    vectorizer = vectorize(names, cfg)
    matrix = vectorizer.transform(names)
    labels = cluster(matrix, cfg)
    s = summarize(labels, matrix, cfg)
    print(
        f"\n{cfg.label}  features={matrix.shape[1]:,}  clusters={s.clusters} "
        f"noise={s.noise / len(names):.0%}  biggest={s.biggest}  cohesion={s.cohesion:.2f}"
    )

    rows = cluster_report(names, labels, matrix, records, segment_df(names), len(names))
    print_report(rows, args.top, args.min_size, args.min_cohesion, args.min_key_share)
    write_csvs(rows, names, labels, records)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--include", nargs="*", default=[], choices=SOURCES)
    parser.add_argument("--analyzer", default="char_wb", choices=["char", "char_wb", "word"])
    parser.add_argument("--ngram-min", type=int, default=3)
    parser.add_argument("--ngram-max", type=int, default=5)
    parser.add_argument("--min-df", type=int, default=1)
    parser.add_argument("--min-cluster-size", type=int, default=4)
    parser.add_argument("--min-samples", type=int, default=1)
    parser.add_argument("--selection", default="leaf", choices=["leaf", "eom"])
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--min-size", type=int, default=2, help="hide clusters smaller than this")
    parser.add_argument("--min-cohesion", type=float, default=0.0, help="hide loose clusters")
    parser.add_argument("--min-key-share", type=float, default=0.0, help="hide chimeras spanning many brands")
    parser.add_argument("--compare", action="store_true", help="sweep vectorizer/cluster configs")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
