"""Post-run unsupervised clustering on failed/unnormalized package names.

Reads per-run CSVs under ``data/runs/`` via ``ml.family_finder.load_names``,
clusters failed names with char-ngram TF-IDF + HDBSCAN(metric="cosine"),
computes cluster cohesion, and writes ``data/ml/failure_families.csv``.

Usage:
    .venv/bin/python ml/cluster_failures.py
    .venv/bin/python ml/cluster_failures.py --min-size 3 --include failed unnormalized
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.cluster import HDBSCAN
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from ml.family_finder import OUT_DIR, RUNS_DIR, load_names  # noqa: E402

_DELIM_RE = re.compile(r"[-_/.@]+")


def _normalize_package_text(name: str) -> str:
    return _DELIM_RE.sub(" ", name.lower()).strip()


def cluster_failures(
    names: list[str],
    *,
    min_cluster_size: int = 3,
    min_samples: int = 1,
) -> tuple[np.ndarray, np.ndarray]:
    """Return (labels, tfidf_matrix) for failed package names."""
    if len(names) < min_cluster_size:
        return np.full(len(names), -1, dtype=int), np.empty((len(names), 0))

    vectorizer = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 5),
        preprocessor=_normalize_package_text,
    )
    matrix = vectorizer.fit_transform(names)
    clustering = HDBSCAN(
        metric="cosine",
        min_cluster_size=min_cluster_size,
        min_samples=min_samples,
        cluster_selection_method="leaf",
    )
    labels = clustering.fit_predict(matrix)
    return labels, matrix


def summarize_clusters(
    names: list[str],
    records: dict,
    labels: np.ndarray,
    matrix,
) -> list[dict]:
    """Compute size, cohesion, top failure reasons, and sample members per cluster."""
    by_label: dict[int, list[int]] = defaultdict(list)
    for idx, label in enumerate(labels):
        if label != -1:
            by_label[int(label)].append(idx)

    rows: list[dict] = []
    for label, indices in by_label.items():
        sub = matrix[indices]
        sim = cosine_similarity(sub)
        n = len(indices)
        # Mean off-diagonal cosine similarity
        cohesion = float((sim.sum() - n) / (n * (n - 1))) if n > 1 else 1.0

        reasons: Counter = Counter()
        total_hits = 0
        members = [names[i] for i in indices]
        for name in members:
            rec = records[name]
            total_hits += rec.count
            reasons.update(rec.reasons)

        top_reason = reasons.most_common(1)[0][0] if reasons else ""
        rows.append(
            {
                "cluster": label,
                "size": n,
                "total_hits": total_hits,
                "cohesion": round(cohesion, 3),
                "top_reason": top_reason,
                "members": ", ".join(sorted(members)[:15]),
            }
        )

    rows.sort(key=lambda r: (r["cohesion"], r["size"], r["total_hits"]), reverse=True)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    parser.add_argument("--out", type=Path, default=OUT_DIR / "failure_families.csv")
    parser.add_argument("--min-size", type=int, default=3)
    parser.add_argument(
        "--include",
        nargs="+",
        default=["failed_icons"],
        help="Run CSV stems to include (default: failed_icons)",
    )
    args = parser.parse_args()

    records = load_names(args.runs_dir, set(args.include))
    names = sorted(records)
    if not names:
        print(f"No records found in {args.runs_dir} for {args.include}")
        return 0

    labels, matrix = cluster_failures(names, min_cluster_size=args.min_size)
    rows = summarize_clusters(names, records, labels, matrix)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["cluster", "size", "total_hits", "cohesion", "top_reason", "members"]
    with args.out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    noise = int((labels == -1).sum())
    print(
        f"Clustered {len(names)} failed names -> {len(rows)} families "
        f"({noise} noise). Wrote {args.out}"
    )
    for row in rows[:15]:
        print(
            f"  [{row['cluster']:>3}] size={row['size']:<3} "
            f"cohesion={row['cohesion']:.3f} reason={row['top_reason'] or '-':<18} "
            f"{row['members']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
