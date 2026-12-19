"""Offline, reproducible logo evaluation from stored scan reports."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlparse

from app.constants.no_logo import is_no_logo_expected
from app.reporting.csv import write_csv_rows
from app.identity import source_matches


FIELDS = (
    "sample_id", "username", "run_id", "package", "raw_name", "ecosystem",
    "source_url", "method", "outcome", "failure_reason", "observations", "users",
    "label", "label_source", "notes",
)
LABELS = {"correct", "wrong_icon", "valid_parent_brand", "no_logo_expected", "known_brand_missing", "uncertain"}


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _unescape(value: str) -> str:
    return value[1:] if value.startswith(("'@", "'-", "'+", "'=")) else value


def _compact(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def run_directories(roots: list[Path], date: str = "") -> list[Path]:
    """Find completed runs, including benchmark directories, without double counting copies."""
    runs = {}
    for root in roots:
        for path in sorted(root.rglob("summary.json")):
            try:
                summary = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            run_id = summary.get("run_id") or path.parent.name
            user = (summary.get("username") or path.parent.parent.name).lower()
            if summary.get("status") != "completed" or not run_id.startswith(date):
                continue
            runs.setdefault((user, run_id), path.parent)
    return sorted(runs.values(), key=lambda p: (p.name, str(p)))


def _seed_label(row: dict) -> tuple[str, str, str]:
    """Seed only evidence-based labels; unresolved cases remain for review."""
    package, source = row["package"], row["source_url"]
    if row["outcome"] == "no_logo_expected" and is_no_logo_expected(package):
        return "no_logo_expected", "curated_no_logo", "Existing curated no-logo identity"
    if row["outcome"] != "resolved":
        return "", "", ""
    try:
        parsed = urlparse(source)
    except ValueError:
        return "", "", ""
    # The exact catalog identity is useful provenance-based supervision.
    # It still needs an independent visual review for a gold-standard label.
    if parsed.hostname == "cdn.simpleicons.org" and _compact(package) == _compact(parsed.path):
        return "correct", "catalog_identity_rule", "Exact package and Simple Icons identity; visual review pending"
    if not source_matches((package, row["raw_name"]), source):
        return "", "", "Source identity requires independent review"
    return "", "", ""


def build_evaluation(roots: list[Path], output: Path, *, date: str = "", limit: int = 500) -> dict:
    """Deduplicate package/source pairs and stratify a reproducible review sample."""
    existing = {row["sample_id"]: row for row in _read(output)}
    grouped: dict[str, dict] = {}
    run_dirs = run_directories(roots, date)
    for directory in run_dirs:
        for filename, outcome in (
            ("resolved.csv", "resolved"),
            ("failed_icons.csv", "failed"),
            ("no_logo_expected.csv", "no_logo_expected"),
        ):
            for row in _read(directory / filename):
                package = _unescape(row.get("norm_name") or "")
                raw = _unescape(row.get("raw_name") or package)
                ecosystem = (row.get("language") if outcome == "resolved" else row.get("dep_origin")) or ""
                source = row.get("source_url") or ""
                reason = row.get("reason") or ""
                identity = (ecosystem, package.lower(), raw.lower(), source, outcome, reason)
                key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:24]
                previous = grouped.get(key)
                users = previous["users"] if previous else set()
                users.add(row.get("username") or directory.parent.name)
                grouped[key] = {
                    "sample_id": key, "username": row.get("username") or directory.parent.name,
                    "run_id": row.get("run_id") or directory.name,
                    "package": package, "raw_name": raw, "ecosystem": ecosystem,
                    "source_url": source, "method": row.get("method") or "",
                    "outcome": outcome, "failure_reason": reason,
                    "observations": (previous["observations"] if previous else 0) + 1,
                    "users": users,
                }

    strata: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    selected = []
    for row in grouped.values():
        row["users"] = len(row["users"])
        label, label_source, notes = _seed_label(row)
        prior = existing.get(row["sample_id"])
        if prior and prior["label_source"] == "manual":
            label, label_source, notes = prior["label"], prior["label_source"], prior["notes"]
        row.update(label=label, label_source=label_source, notes=notes)
        # Retain independent reviews.
        if row["label_source"] == "manual":
            selected.append(row)
        else:
            strata[(row["label"] or "pending", row["outcome"], row["method"] or row["failure_reason"])].append(row)

    for bucket in strata.values():
        bucket.sort(key=lambda row: row["sample_id"], reverse=True)
    # Reserve half the sample for seed labels when available, while leaving
    # space for the cases that actually require human review.
    while len(selected) < limit // 2:
        eligible = [key for key, bucket in strata.items() if key[0] != "pending" and bucket]
        if not eligible:
            break
        for key in sorted(eligible):
            if len(selected) < limit // 2:
                selected.append(strata[key].pop())
    # Round robin across source/miss strata; the hash gives a stable sample.
    while len(selected) < limit and any(strata.values()):
        for key in sorted(strata):
            if strata[key] and len(selected) < limit:
                selected.append(strata[key].pop())
    selected.sort(key=lambda row: (row["label"] != "wrong_icon", row["outcome"], row["package"].lower(), row["sample_id"]))
    write_csv_rows(output, FIELDS, selected)
    return {"runs": len(run_dirs), "unique_pairs": len(grouped), "output": str(output), **score_evaluation(output)}


def score_evaluation(path: Path) -> dict:
    """Score the sampled labels, with independent manual metrics when available."""
    rows = _read(path)
    labels = Counter(row["label"] or "pending" for row in rows)
    sources = Counter(row["label_source"] or "pending" for row in rows)
    for row in rows:
        if row["label"] and row["label"] not in LABELS:
            raise ValueError(f"Unknown label {row['label']!r} for {row['sample_id']}")

    def precision(samples: list[dict]) -> dict:
        correct = sum(row["label"] in {"correct", "valid_parent_brand"} for row in samples)
        wrong = sum(row["label"] == "wrong_icon" for row in samples)
        return {
            "correct": correct, "wrong": wrong, "assessed": correct + wrong,
            "precision": round(correct / (correct + wrong), 4) if correct + wrong else None,
        }

    manual = [row for row in rows if row["label_source"] == "manual"]
    verified_resolved = sum(
        row["outcome"] == "resolved" and row["label"] in {"correct", "valid_parent_brand"}
        for row in manual
    )
    known_missing = sum(row["label"] == "known_brand_missing" for row in manual)
    return {
        "samples": len(rows), "labels": dict(labels), "label_sources": dict(sources),
        # Seed labels are deliberately biased toward supported identities;
        # only independent reviews can estimate correctness.
        "manual_precision": precision([row for row in manual if row["outcome"] == "resolved"]),
        "manual_brand_coverage": {
            "resolved": verified_resolved, "known_missing": known_missing,
            "coverage": round(verified_resolved / (verified_resolved + known_missing), 4)
            if verified_resolved + known_missing else None,
        },
    }
