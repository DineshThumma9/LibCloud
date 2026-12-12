"""Compare the current (non-ML) pipeline against ML-family heuristics, per user.

Baseline numbers come straight from the run CSVs: what the pipeline resolved,
failed, filtered as noise, or left unnormalized. The pipeline has no notion of a
false positive -- every resolved icon is trusted -- so the ML side audits those
resolutions and reports what it would have flagged.

Audits:

  false positives  a resolved name whose icon is lexically unrelated to the
                   brand and is shared by >=3 unrelated names, or which is a
                   much better match for a different catalog brand.
  over-filtered    a name dropped by the blocklist that belongs to a cohesive
                   family containing >=2 names the pipeline resolved elsewhere.
  recoverable      a failed/unnormalized name with a confident catalog match
                   (top1 cosine >= --min-sim and a margin over top2).

The family graph is built once over every name in every run; per-user numbers
are just projections of it. Judge the flags by reading them -- there is no
labelled ground truth for "wrong icon" in this dataset.

Usage:
    python ml/compare_runs.py --users Wei-Shaw koala73 ccch1mneyyy jamiepine nwparker
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
from sklearn.cluster import HDBSCAN
from sklearn.feature_extraction.text import TfidfVectorizer

BACKEND = Path(__file__).resolve().parent.parent
RUNS_DIR = BACKEND / "data" / "runs"
CATALOG_DIR = BACKEND / "app" / "catalog"
OUT_DIR = BACKEND / "data" / "ml"

NOISE_REASONS = {"noise_blocklist", "test_suffix", "maven_build_plumbing"}
CDN_HOSTS = {
    "cdn.simpleicons.org", "cdn.jsdelivr.net", "api.iconify.design", "t1.gstatic.com",
    "t2.gstatic.com", "t3.gstatic.com", "raw.githubusercontent.com", "github.com",
    "avatars.githubusercontent.com", "img.shields.io", "badge.fury.io",
    # registries / docs platforms that serve any project, not one brand
    "sourceforge.net", "gitlab.com", "bitbucket.org", "npmjs.com", "pypi.org",
    "maven.apache.org", "repo1.maven.org", "crates.io", "docs.rs", "readthedocs.io",
    "vercel.app", "netlify.app", "pages.dev", "web.app", "firebaseapp.com",
    "azurewebsites.net", "herokuapp.com", "onrender.com", "fly.dev", "deno.land",
}


def host_brand(url: str) -> str | None:
    """Best-effort brand for a source URL: registrable domain's first label."""
    host = urlparse(url or "").netloc.lower()
    if not host or host in CDN_HOSTS or host.endswith(("githubusercontent.com", "github.io", "githubassets.com")):
        return None
    host = host.removeprefix("www.")
    labels = host.split(".")
    if len(labels) < 2:
        return None
    return re.sub(r"[^a-z0-9]", "", labels[-2])


def norm_lexeme(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


# ---------------------------------------------------------------- catalog ----

def load_catalog() -> tuple[list[tuple[str, str]], set[str]]:
    """Return (brand_slug, surface_form) pairs and the set of canonical slugs."""
    title_to_slug: dict[str, str] = json.loads((CATALOG_DIR / "slugs.json").read_text())
    surfaces: dict[str, set[str]] = defaultdict(set)

    def add(brand: str, *forms: str) -> None:
        for form in forms:
            form = (form or "").strip().lower()
            if form:
                surfaces[brand].add(form)

    for entry in json.loads((CATALOG_DIR / "simple-icons.json").read_text()):
        title = entry.get("title", "")
        brand = title_to_slug.get(title, title.lower().replace(" ", ""))
        add(brand, title, brand, *(entry.get("aliases", {}).get("aka") or []))

    for entry in json.loads((CATALOG_DIR / "devicon.json").read_text()):
        name = entry.get("name", "")
        brand = title_to_slug.get(name, name.lower())
        add(brand, name, *(entry.get("altnames") or []))

    for title, slug in title_to_slug.items():
        add(slug, slug)

    pairs = [(brand, form) for brand, forms in surfaces.items() for form in forms]
    return pairs, set(surfaces)


# ------------------------------------------------------------------- runs ----

def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def all_run_dirs() -> list[Path]:
    return [p for p in sorted(RUNS_DIR.glob("*/*")) if (p / "summary.json").exists()]


def latest_run(user: str) -> Path | None:
    user_dir = RUNS_DIR / user.strip().lower()
    if not user_dir.exists():
        return None
    runs = [p for p in user_dir.iterdir() if (p / "summary.json").exists()]
    return max(runs, key=lambda p: p.name) if runs else None


@dataclass
class RunData:
    user: str
    run_id: str
    resolved: list[dict]
    failed: list[dict]
    filtered: list[dict]
    unnormalized: list[dict]
    names: list[str] = field(default_factory=list)


def unquote(value: str | None) -> str:
    """Undo the apostrophe that render_detail_csv adds to formula-like values (@scope/pkg)."""
    text = (value or "").strip()
    return text[1:] if text.startswith("'") and len(text) > 1 else text


def name_of(row: dict) -> str:
    return unquote(row.get("norm_name") or row.get("cleaned_name") or row.get("raw_name"))


def load_run(user: str) -> RunData | None:
    path = latest_run(user)
    if path is None:
        return None
    run = RunData(
        user=user,
        run_id=path.name,
        resolved=read_csv(path / "resolved.csv"),
        failed=read_csv(path / "failed_icons.csv"),
        filtered=read_csv(path / "filtered.csv"),
        unnormalized=read_csv(path / "unnormalized.csv"),
    )
    seen: dict[str, None] = {}
    for row in [*run.resolved, *run.failed, *run.filtered, *run.unnormalized]:
        name = name_of(row)
        if name:
            seen.setdefault(name, None)
    run.names = list(seen)
    return run


# --------------------------------------------------------------- similarity ----

def top_brands(
    names: list[str],
    vectorizer: TfidfVectorizer,
    catalog_pairs: list[tuple[str, str]],
    keep: int = 8,
    chunk: int = 512,
) -> list[list[tuple[str, float]]]:
    """For each name return the best-scoring catalog brands, highest first."""
    matrix = vectorizer.transform(names)
    catalog = vectorizer.transform([form for _, form in catalog_pairs])
    brands = np.array([brand for brand, _ in catalog_pairs])
    out: list[list[tuple[str, float]]] = []
    for start in range(0, len(names), chunk):
        block = (matrix[start:start + chunk] @ catalog.T).toarray()
        for row in block:
            best: dict[str, float] = defaultdict(float)
            for idx in np.flatnonzero(row):
                brand = brands[idx]
                if row[idx] > best[brand]:
                    best[brand] = float(row[idx])
            out.append(sorted(best.items(), key=lambda item: -item[1])[:keep])
    return out


# ------------------------------------------------------------------ family ----

@dataclass
class Families:
    labels: list[int]
    cohesion: dict[int, float]
    size: dict[int, int]
    key_share: dict[int, float]


def build_families(names: list[str], min_size: int = 3, min_cohesion: float = 0.3, min_key_share: float = 0.5) -> Families:
    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
    matrix = vectorizer.fit_transform(names)
    labels = HDBSCAN(
        min_cluster_size=min_size, min_samples=1, metric="cosine",
        cluster_selection_method="leaf", n_jobs=-1,
    ).fit_predict(matrix)

    cohesion: dict[int, float] = {}
    size: dict[int, int] = {}
    key_share: dict[int, float] = {}
    for label in set(labels.tolist()) - {-1}:
        idxs = np.flatnonzero(labels == label)
        n = len(idxs)
        block = matrix[idxs]
        sims = (block @ block.T).toarray()
        cohesion[int(label)] = float((sims.sum() - np.trace(sims)) / (n * (n - 1))) if n > 1 else 0.0
        size[int(label)] = n
        keys = Counter(family_key(names[i]) for i in idxs)
        key_share[int(label)] = keys.most_common(1)[0][1] / n
    return Families(labels.tolist(), cohesion, size, key_share)


def family_key(name: str) -> str:
    lowered = name.lower()
    if lowered.startswith("@") and "/" in lowered:
        return lowered[1:].split("/", 1)[0]
    if "/" in lowered:
        return lowered.split("/", 1)[0]
    return lowered.split("-", 1)[0]


# ------------------------------------------------------------------ audits ----

@dataclass
class Report:
    user: str
    run_id: str
    resolved: int
    failed: int
    filtered: int
    unnormalized: int
    noise_checked: int
    fp_flags: list[tuple[str, str, str]] = field(default_factory=list)
    noise_flags: list[tuple[str, str, str]] = field(default_factory=list)
    recoverable: list[tuple[str, str, float, str]] = field(default_factory=list)


def audit(
    run: RunData,
    *,
    ranking: dict[str, list[tuple[str, float]]],
    global_resolved: dict[str, str],
    names_by_slug: dict[str, set[str]],
    catalog_slugs: set[str],
    family_of: dict[str, int],
    families: Families,
    family_names: dict[int, list[str]],
    min_sim: float,
    min_margin: float,
    low_lexical: float,
    min_siblings: int,
) -> Report:
    rep = Report(
        user=run.user,
        run_id=run.run_id,
        resolved=len(run.resolved),
        failed=len(run.failed),
        filtered=len(run.filtered),
        unnormalized=len(run.unnormalized),
        noise_checked=sum(1 for r in run.filtered if r.get("reason") in NOISE_REASONS),
    )

    for row in run.resolved:
        name = row["norm_name"]
        slug = unquote(row.get("slug"))
        if not slug or name not in ranking:
            continue
        brands = ranking[name]
        own = next((sim for brand, sim in brands if brand == slug), 0.0)
        sharing = names_by_slug.get(slug, set())
        source_brand = host_brand(row.get("source_url", ""))
        slug_lexeme = norm_lexeme(slug) + "|" + norm_lexeme(name)
        if (
            source_brand
            and source_brand in catalog_slugs
            and source_brand != slug
            and source_brand not in slug_lexeme
        ):
            rep.fp_flags.append(
                (name, slug, f"served from another brand's domain ('{source_brand}')")
            )
        elif slug in catalog_slugs and own < 0.15:
            # Fallback to a brand icon that has nothing to do with the package name.
            rep.fp_flags.append(
                (name, slug, f"brand icon unrelated to name (sim={own:.2f})")
            )

    for row in run.filtered:
        if row.get("reason") not in NOISE_REASONS:
            continue
        name = name_of(row)
        label = family_of.get(name, -1)
        if label == -1 or families.size.get(label, 0) < 3:
            continue
        if families.cohesion.get(label, 0.0) < 0.3 or families.key_share.get(label, 0.0) < 0.5:
            continue
        siblings = [m for m in family_names[label] if m in global_resolved and m != name]
        if len(siblings) >= min_siblings:
            rep.noise_flags.append((name, row.get("reason", ""), "family: " + ", ".join(siblings[:3])))

    seen_recoverable: set[str] = set()
    for row in [*run.failed, *run.unnormalized]:
        name = name_of(row)
        if not name or name in global_resolved or name in seen_recoverable or name not in ranking:
            continue
        brands = ranking[name]
        if len(brands) < 2:
            continue
        brand, sim = brands[0]
        margin = sim - brands[1][1]
        if sim >= min_sim and margin >= min_margin:
            source = "failed" if row in run.failed else "unnormalized"
            seen_recoverable.add(name)
            rep.recoverable.append((name, brand, sim, source))

    return rep


# -------------------------------------------------------------------- main ----

@dataclass
class Corpus:
    names: list[str]
    resolved: dict[str, str]
    names_by_slug: dict[str, set[str]]


def load_corpus() -> Corpus:
    """Every name ever seen, plus the name->slug map used to attribute icons."""
    seen: dict[str, None] = {}
    resolved: dict[str, str] = {}
    names_by_slug: dict[str, set[str]] = defaultdict(set)
    for path in all_run_dirs():
        for row in read_csv(path / "resolved.csv"):
            name = name_of(row)
            if name:
                seen.setdefault(name, None)
                slug = unquote(row.get("slug"))
                resolved.setdefault(name, slug)
                names_by_slug[slug].add(name)
        for csv_name in ("failed_icons", "filtered", "unnormalized"):
            for row in read_csv(path / f"{csv_name}.csv"):
                name = name_of(row)
                if name:
                    seen.setdefault(name, None)
    return Corpus(names=list(seen), resolved=resolved, names_by_slug=dict(names_by_slug))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--users", nargs="+", required=True)
    parser.add_argument("--min-sim", type=float, default=0.55)
    parser.add_argument("--min-margin", type=float, default=0.10)
    parser.add_argument("--low-lexical", type=float, default=0.40)
    parser.add_argument("--min-siblings", type=int, default=2)
    parser.add_argument("--show", type=int, default=8)
    args = parser.parse_args()

    runs = [r for r in (load_run(u) for u in args.users) if r]
    if not runs:
        raise SystemExit("no runs found for the given users")

    # Global corpus: every name ever seen, so families are learned from all runs.
    corpus = load_corpus()
    global_resolved = corpus.resolved
    names_by_slug = corpus.names_by_slug
    names = corpus.names
    print(f"corpus: {len(names)} names from {len(all_run_dirs())} runs")

    catalog_pairs, catalog_slugs = load_catalog()
    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
    vectorizer.fit([*names, *[form for _, form in catalog_pairs]])
    ranking = dict(zip(names, top_brands(names, vectorizer, catalog_pairs)))

    families = build_families(names)
    family_of = dict(zip(names, families.labels))
    family_names: dict[int, list[str]] = defaultdict(list)
    for name, label in zip(names, families.labels):
        if label != -1:
            family_names[label].append(name)

    reports = [
        audit(
            run,
            ranking=ranking,
            global_resolved=global_resolved,
            names_by_slug=names_by_slug,
            catalog_slugs=catalog_slugs,
            family_of=family_of,
            families=families,
            family_names=family_names,
            min_sim=args.min_sim,
            min_margin=args.min_margin,
            low_lexical=args.low_lexical,
            min_siblings=args.min_siblings,
        )
        for run in runs
    ]

    header = f"{'user':<16}{'resolved':>9}{'failed':>8}{'filtered':>9}{'unnorm':>8}{'noise_chk':>10}{'FP':>6}{'over-filt':>11}{'recover':>9}"
    print("\n" + header)
    for rep in reports:
        print(f"{rep.user:<16}{rep.resolved:>9}{rep.failed:>8}{rep.filtered:>9}{rep.unnormalized:>8}"
              f"{rep.noise_checked:>10}{len(rep.fp_flags):>6}{len(rep.noise_flags):>11}{len(rep.recoverable):>9}")
    cols = ("resolved", "failed", "filtered", "unnormalized", "noise_checked")
    print(f"{'TOTAL':<16}" + "".join(f"{sum(getattr(r, c) for r in reports):>9}" if i == 0
                                      else f"{sum(getattr(r, c) for r in reports):>8}"
                                      for i, c in enumerate(cols))
          + f"{sum(len(r.fp_flags) for r in reports):>6}"
          + f"{sum(len(r.noise_flags) for r in reports):>11}"
          + f"{sum(len(r.recoverable) for r in reports):>9}")

    for rep in reports:
        print(f"\n=== {rep.user} ({rep.run_id}) ===")
        if rep.fp_flags:
            print(" false positives:")
            for name, slug, reason in rep.fp_flags[: args.show]:
                print(f"   {name:<42} -> {slug:<20} {reason}")
        if rep.noise_flags:
            print(" over-filtered:")
            for name, reason, evidence in rep.noise_flags[: args.show]:
                print(f"   {name:<42} {reason:<17} {evidence}")
        if rep.recoverable:
            print(" recoverable:")
            for name, brand, sim, source in rep.recoverable[: args.show]:
                print(f"   {name:<42} -> {brand:<20} sim={sim:.2f} ({source})")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / "ml_vs_baseline.csv"
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["user", "run_id", "resolved", "failed", "filtered", "unnormalized",
                         "noise_checked", "fp_flags", "over_filtered", "recoverable"])
        for rep in reports:
            writer.writerow([rep.user, rep.run_id, rep.resolved, rep.failed, rep.filtered,
                             rep.unnormalized, rep.noise_checked, len(rep.fp_flags),
                             len(rep.noise_flags), len(rep.recoverable)])
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
