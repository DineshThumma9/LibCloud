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

## Wrong images: perceptual hashing (`icon_phash.py`)

Name similarity cannot separate `JWT -> JSON Web Tokens` (fine) from
`Bcrypt -> javascript` (wrong) -- both look unrelated as text. Pixels can.
Every cached raster icon is reduced to a 64-bit dHash (9x8 grayscale, one bit
per horizontal neighbour), and icons within a Hamming distance of 6 are grouped:

```bash
.venv/bin/python ml/icon_phash.py                 # threshold 6, top 20
.venv/bin/python ml/icon_phash.py --only suspicious --threshold 4
```

Outputs `data/ml/icon_duplicates.csv`. Transparency is flattened onto white
before hashing; without that every transparent PNG collapses to an all-zero
hash and produces fake "duplicates".

Each group is then gated by the family graph: members that share a brand token
(`dsh`, `fortawesome`, `webpack`) or live in one cohesive family are
`likely-ok`; groups spanning two unrelated cohesive families with no shared
token are `suspicious`.

First pass over 473 raster icons (210 SVGs skipped): 47 groups covering 248
icons, 4 suspicious. The clearest true positive is the
`github/explore/topics/react/react.png` image reused for
`@monaco-editor/react, @phosphor-icons/react, tabler icons,
@stripe/react-stripe-js, @pulsejs/react, @propelauth/react` -- six unrelated
brands wearing the React logo. `deepseek-ai/dsh-*` (97 icons) and
`@fortawesome/*` are correctly kept as one family by the shared-token gate.

Limits: a unique wrong image has no duplicate to match (still needs
name↔brand similarity), and SVGs need `path d=` normalization, which is not
implemented yet.

## Feature table (`features.py`)

The 2026-12-12 pipeline change added `raw_name`, `language`, `dep_origin`
(manifest filename) and `origin_path` to `resolved.csv`; old runs have them
blank. `features.py` joins every run CSV, the catalog and the family graph into
one row per `(run, package)`:

```bash
.venv/bin/python ml/features.py                 # all runs
.venv/bin/python ml/features.py --users koala73 # subset
```

Outputs `data/ml/features.csv` with ~37 columns:

| group | columns | use |
|---|---|---|
| status | `status`, `resolved/failed/unnormalized/filtered`, `reason` | target |
| provenance | `raw_name`, `language`, `dep_origin`, `origin_path`, `mentions` | noise |
| frequency | `n_runs`, `n_users`, `slug_reuse` | noise |
| resolution | `method`, `source_host`, `is_generic_host`, `host_brand`, `slug_in_catalog` | FP |
| name↔brand | `brand_top`, `brand_sim`, `brand_margin` | FP / recovery |
| family | `family_size`, `family_cohesion`, `family_key_share`, `family_key` | both |
| pixels | `phash_group`, `phash_verdict` (from `icon_duplicates.csv`) | FP |
| shape | `name_len`, `n_segments`, `scope` | weak |

Coverage today: 65% of resolved rows carry provenance (86 of 174 runs post-date
the schema change). On the full corpus, 8% of resolved rows have
`brand_sim < 0.15` (fallback-looking), and 108 resolved rows sit in a
`suspicious` phash group.

`dep_origin` and `language` are deliberately separate: `language` is the code
(`ts`, `py`, `rust`, `docker`), `dep_origin` is the manifest filename
(`package.json`, `requirements.txt`, `.github/workflows/ci.yml`). Older CSVs
mixed the two meanings, which is why they were unusable as a feature before.

These features are evidence, not a classifier. There are still ~0 reviewed
labels; fit logistic regression only after labelling ~100 rows, and never use
`method`/`source_url` to predict noise (they exist only for resolved rows).
