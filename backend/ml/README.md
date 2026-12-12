# ml/ — offline experiments

Throwaway-but-committed experiments for learning logo families from run data
instead of hand-writing regex. Nothing in here is imported by `app/`; it reads
the per-run CSVs and writes reports.

## Setup

`scikit-learn` lives in an optional dependency group, so it is **not** installed
for the runtime/Docker image:

```bash
uv sync --group ml
```

## Run

```bash
cd backend
.venv/bin/python ml/family_finder.py                      # default: resolved + failed names
.venv/bin/python ml/family_finder.py --compare            # vectorizer / granularity sweep
.venv/bin/python ml/family_finder.py --include unnormalized --min-size 3 \
    --min-cohesion 0.22 --min-key-share 0.5 --top 30
```

Outputs `data/ml/families.csv` and `data/ml/assignments.csv` (gitignored).

## What it does

1. Collects every package name seen in `data/runs/*/*/*.csv`.
2. Vectorizes names with char 3–5-gram TF-IDF (`sublinear_tf`), so shared
   prefixes like `@opentelemetry/` or `spring-` dominate the similarity.
3. Runs `sklearn.cluster.HDBSCAN` with `metric="cosine"`, `min_samples=1` and
   `cluster_selection_method="leaf"`. `-1` is HDBSCAN's "no family" bucket,
   which is what we want for the long tail of one-off names.

## How to read the columns

- `cohesion` — mean pairwise cosine inside the cluster. A real family sits
  around 0.3–0.7; chimeras (merged unrelated names) drop below ~0.2.
- `key_share` — fraction of members sharing the same `family_key` (npm scope,
  `owner/…`, or first hyphenated segment). Purely a reading aid.
- `noise` — share of names HDBSCAN refused to cluster (~48% at mcs=4).

## Findings from the first pass

Works well (no regex was ever written for these):

| cluster | size | cohesion | key_share |
|---|---|---|---|
| `@opentelemetry/*` | 44 | 0.66 | 95% |
| `tree-sitter-*` | 20 | 0.56 | 90% |
| `@commitlint/*` | 19 | 0.43 | 89% |
| `@aws-cdk/*` | 13 | 0.42 | 92% |
| `@earendil-works/*` | 12 | 0.56 | 92% |
| `metalsmith-*` | 15 | 0.37 | 87% |
| `@feathersjs/*` | 14 | 0.33 | 79% |
| `spring-*` | 16 | 0.24 | 62% |

Failure modes worth remembering:

- **Chimeras in sparse areas** — `buffer` swallowed `Protocol Buffers`,
  `circular-buffer`, `safer-buffer` (cohesion 0.19). `ast`/`hyper`/`types`
  merged into a 0.13-cohesion blob. Filtering on `--min-cohesion 0.22` removes
  these without touching the good families.
- **`eom` merges everything** — at `mcs=12 eom` the biggest cluster is 124
  names at cohesion 0.13. Use `leaf`.
- **`min_samples=None` is a trap** — it defaults to `min_cluster_size` and
  produces one giant cluster at mcs>=5. Always set `min_samples=1`.
- Prefix families absorb neighbours (`prosemirror` pulled in `sigstore/cosign`).

Slug is **not** usable as ground truth: `langchain-cerebras -> langchain-cerebras`,
i.e. the resolver picks a package-specific icon when it can. Judge by eye.

## ML vs baseline per user (`compare_runs.py`)

```bash
.venv/bin/python ml/compare_runs.py --users Wei-Shaw koala73 ccch1mneyyy jamiepine nwparker
```

Builds the family graph once over every name in every run, then projects the
current run's CSVs onto it:

| column | meaning |
|---|---|
| `FP` | resolved name whose icon came from another catalog brand's domain, or whose brand icon has no lexical relation to the name |
| `over-filt` | `noise_blocklist` name inside a cohesive family that contains >=2 resolved names |
| `recover` | failed/unnormalized name with top1 catalog cosine >= 0.55 and margin >= 0.10 |

These are **review candidates**, not labels. Measured on the 5-user run
(Wei-Shaw, koala73, ccch1mneyyy, jamiepine, nwparker): 7 unique FP flags, of
which 2 were genuine (`Requests -> pypi`, `Bcrypt -> javascript`); the rest were
parent-brand / abbreviation cases (`JWT -> JSON Web Tokens`, `GSAP -> GreenSock`,
`Oxlint -> Oxc`, `hf-xet` served by huggingface.co, `path` as a Node builtin).
Name-based FP detection tops out around here -- catching wrong *images* needs
perceptual hashing, not text.
