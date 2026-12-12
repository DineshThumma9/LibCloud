# ml/ — offline experiments

Experiments for learning logo families from run data instead of hand-writing
regex. Scripts here read the per-run CSVs and write reports; only
`build_runtime_artifact.py` feeds the app, by writing the committed
`app/data/ml_runtime.json` that `app/services/ml_runtime.py` loads at runtime.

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
Raster icons are reduced to a 64-bit dHash (9x8 grayscale, one bit per
horizontal neighbour); SVGs are decoded and hashed by normalized `path d=`
data. Identical bytes are always grouped, and `--threshold N` adds near-copies:

```bash
.venv/bin/python ml/icon_phash.py                 # exact + Hamming <= 1
.venv/bin/python ml/icon_phash.py --only review
.venv/bin/python ml/icon_phash.py --top 40 --threshold 6   # looser, noisier
```

Outputs `data/ml/icon_duplicates.csv`. Two traps found while building it:

- **Transparency** must be flattened onto white first. Otherwise every
  transparent PNG hashes to zero and looks like a duplicate of every other one.
- **Threshold 6 is too loose.** `chai-as-promised` and `twilio` are different
  circular logos at distance 6; `starlette` and `vue-i18n` collide at 2. Default
  is now 1, which keeps re-encoded copies of the same asset without merging
  distinct logos. Exact bytes do most of the work.

Each group gets one of three verdicts:

| verdict | rule | meaning |
|---|---|---|
| `likely-ok` | members share a token (`dsh`, `fortawesome`, `webpack`) or one cohesive family | a real family reusing its own icon |
| `generic` | identical bytes under >=2 different owners | a fallback/placeholder image, not a logo at all |
| `review` | everything else | one image reused across names with no shared family -- inspect |

First pass over 678 icons (raster + 205 SVGs), 50 groups: 30 `likely-ok`
(192 icons), 1 `generic`, 19 `review` (55 icons).

The `generic` bucket matters: `just-bash`, `remend` and `agent-browser` have
byte-identical icons despite three different source domains -- gstatic served
the same default. Treating that as a logo reuse would flood every run.

The `review` bucket is where wrong images live. Confirmed on this cache:

- `image-size, pykakasi, hound` all carry the **Codeberg** favicon
  (`url=https://codeberg.org`) -- three unrelated packages, one wrong source.
- `ncrypto` carries the **Node.js** avatar (`github.com/nodejs.png`); the other
  three members are Node projects, `ncrypto` is not.
- `@ngrx/router-store` carries the **Angular** topic image; `@airwallex/components`
  and `zone.js` share an unrelated repo opengraph; `@fortawesome/vue-fontawesome`
  carries the Vue logo.
- The `github/explore/topics/react/react.png` group mixes React bindings (where
  the logo is defensible) with `tabler icons`, whose real source is
  `react.dev/safari-pinned-tab.svg`.

The single-owner groups (`microsoft`, `containerd`, `chalk`, `hashicorp`,
`expressjs`, ...) are usually correct org avatars; they stay in `review`
because pixels alone cannot prove ownership. The known FPs from the purge list
(`Requests -> pypi`, `Bcrypt -> javascript`) are already removed from the cache,
so they do not appear -- this detector is meant to run *before* purging or on
future scans.

Limits: a unique wrong image has no duplicate to match (still needs
name↔brand similarity), and SVG hashing matches shape data only -- rasterized
or restructured SVGs fall back to the raster pass.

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

## Runtime integration (`ML_MODE`)

`ml/build_runtime_artifact.py` learns once and writes
`app/data/ml_runtime.json` (committed, 675 aliases across 159 brands +
placeholder digests).
The pipeline loads it through `app/services/ml_runtime.py`; there is no
scikit-learn, training, or network in the request path.

```bash
.venv/bin/python ml/build_runtime_artifact.py     # regenerate the artifact
ML_MODE=shadow .venv/bin/libcloud scan <user>     # record, change nothing
ML_MODE=active .venv/bin/libcloud scan <user>     # apply
```

`ML_MODE` is read from the environment or `.env`:

| mode | behaviour |
|---|---|
| `off` (default) | artifact is never loaded |
| `shadow` | counts would-be alias hits / generic rejections in `summary.json`; output is unchanged |
| `active` | family alias is used for the icon lookup, and learned placeholder images are rejected |

Two decisions ship today:

1. **Family alias** — when a learned family has a confident canonical brand,
   the brand is tried before the package's own slug, e.g.
   `@fortawesome/vue-fontawesome -> fontawesome`,
   `@stripe/react-stripe-js -> stripe`, `angular-ui-bootstrap -> bootstrap`.
   Two signals must agree: HDBSCAN family consensus anchored by a member
   that *is* the brand in the catalog (sim ≥ 0.9), **or** npm scope
   structure (`@phosphor-icons/* -> phosphoricons`) corroborated by the
   TF-IDF top-1. Spelling-only clusters are rejected (`tiktoken` clusters
   with `tiktok`; `uvicorn` with `gunicorn` — neither is aliased), as are
   members that already resolve to their own repo icon in history
   (`markdown-it`). At runtime the shipped families also generalise:
   unseen `@scope/*` and `<token>-*` members of an agreeing family resolve
   to the family brand. Package-specific fallbacks are still saved under
   the package slug, never under the brand key.
2. **Generic-image rejection** — images whose bytes appear under unrelated
   source domains (the gstatic placeholder) are treated as missing instead of
   rendered. Active mode only.

`summary.json` records the mode, artifact version, and counters
(`alias_applied`, `generic_rejected`, or the `would_*` variants in shadow).
`resolved.csv` gained an `ml_alias` column naming the alias that produced the
icon, so a real scan can be diffed against a baseline.

Measured on a real `jamiepine` re-scan with `ML_MODE=active`:

| package | before | after |
|---|---|---|
| `@fortawesome/fontawesome-svg-core` | gstatic favicon | `cdn.simpleicons.org/fontawesome` |
| `@stripe/react-stripe-js` | github/explore `react.png` | `cdn.simpleicons.org/stripe` |
| `angular-ui-bootstrap` | `github.com/angular-ui.png` | `cdn.simpleicons.org/bootstrap` |

11 alias lookups fired and 2 placeholder icons were rejected in that run.

Measured on `lidge-jun` (`ENV=dev ML_MODE=active`, artifact v2): 17 alias
applications, 2 placeholder rejections. The v1 artifact had fired zero
aliases for this user — its thresholds (cohesion ≥ 0.45, key_share ≥ 0.70,
brand known confidently for ≥2 members) discarded almost every family.

| package | before | after |
|---|---|---|
| `@phosphor-icons/react` | github/explore `react.png` | `cdn.simpleicons.org/phosphoricons` |
| `@biomejs/biome` | gstatic favicon | `cdn.simpleicons.org/biome` |
| `@mermaid-js/layout-elk` | gstatic favicon | `cdn.simpleicons.org/mermaid` |
| `@vscode/vsce` | gstatic favicon | Devicon `vscode` (merged with `vscode-html-to-docx`) |
| `FastMCP` | gstatic placeholder globe | rejected (no icon) |

## Duplicate logos: family grouping + perceptual merging

Artifact v3 also ships `scope_families`: scopes whose cached icons are
visually one logo, validated at build time by fingerprint dominance
(≥3 members, ≥70% sharing one fingerprint, Hamming ≤1). `@remotion/*`
qualifies 11/11 identical; `@types/*` never can (each member is a
different brand). The builder unions both Mongo caches (Atlas + dev) and
corpus scopes, because runs are produced against both.

Two runtime mechanisms use this, plus the fingerprint itself:

1. **Family pre-grouping** (`icons.resolve`, ML active): learned-family
   entries (alias brand or validated scope family) collapse to one lookup
   and one `icon.resolved` before any fetching — `@remotion/*` resolves
   once, with counts summed.
2. **Post-resolution merging**: after resolution, badges are grouped by
   perceptual fingerprint (`app/services/icon_fingerprint.py`: PNG dHash
   + coarse colour bucket via the app's stdlib PNG decoder; SVG by
   normalised path data). Absorbed badges emit `icon.merged`
   (`winner_slug`, `absorbed[]`, `total_count`); the frontend deletes the
   absorbed slugs and folds the count into the winner.

This matters beyond the CSVs: backend dedup alone never reached the
cloud, because the frontend builds its logo map from per-slug
`icon.resolved` events. Before this, `lidge-jun` rendered the Remotion
logo ~12 times (one per `@remotion/*` package, backend CSV already
merged them into one row of count 12). Verified over the real SSE
stream after the fix: one family resolution (count 11) + one canonical
`remotion`, one merge event — exactly one Remotion logo, count 12, in
the cloud; 9 merges total, `family_merged=17` in `summary.json`.
