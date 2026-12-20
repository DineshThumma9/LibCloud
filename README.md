# LibCloud

Turn your GitHub dependency graph into a shareable logo cloud.

LibCloud scans repositories you own, extracts dependencies from manifests, normalizes package names, resolves logos, and renders an interactive SVG/PNG cloud sized by usage. It includes a React frontend, a FastAPI backend, and a read-only ops dashboard for scan history.

## Highlights

- **Manifest coverage**: GitHub dependency graph plus clone fallback for `package.json`, `pyproject.toml`, `requirements*.txt`, `Pipfile`, `pom.xml`, Gradle (`build.gradle`, `build.gradle.kts`), `go.mod`, `Cargo.toml`, `Gemfile`, Docker files, and GitHub Actions workflows.
- **Noise & workspace filtering**: Drops test runners, linters, type stubs, low-level transport shims, and same-repo workspace packages while keeping branded tools like Pytest.
- **Normalization & wrapper introspection**: Groups aliases and family regexes (`boto3` → AWS SDK, `google-api-python-client` → Google, `axois` → Axios) and resolves wrapper packages (`langchain-nomic`, `@chat-adapter/slack`, `tokio-postgres`) to their target SDK via registry manifests with monorepo collision checks.
- **Icon resolution**: Cache → `tech_catalog` / icon CDNs (Devicon, SimpleIcons, Iconify) → registry metadata → GitHub assets (following moved-repo 301 redirects) → SSRF-hardened website favicons → GitHub org avatar, paced by per-host token-bucket rate limits.
- **Placeholder rejection**: Rejects the Sphinx/Read the Docs default "building" favicon and default GitHub identicons instead of caching them as real logos.
- **Presets**: Paper (default), Ink, Graph, Techy, and Space, with matching SVG/PNG export.
- **Sizes**: Web (1400×900), README card (920×540), and Social (1200×630).
- **Share snapshots**: Stores a theme-agnostic layout scene and renders any preset/size/sort on demand, with public pages, README Markdown, and cached SVG/PNG/OG images.
- **Ops dashboard**: Protected run history with resolved, failure, unnormalized, filtered, validation, and per-attempt log views plus CSV exports.

## Stack

| Layer | Technology |
| :--- | :--- |
| Backend | FastAPI, Uvicorn, httpx, BeautifulSoup, Motor |
| Frontend | React 19, Vite, D3, GSAP, Tailwind CSS, Zustand |
| Storage | MongoDB for icon/repo caches, run history, and shares; in-memory fallback |
| Sources | GitHub GraphQL/REST, Devicon, SimpleIcons, Iconify, package registries, site favicons |

## Quick start

### Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Node.js 22 LTS (Vite 8 requires Node 20.19+ or 22.12+)
- MongoDB 7+ (optional locally; the app falls back to memory)
- Docker + Docker Compose (optional)

### 1. Backend

```bash
git clone https://github.com/DineshThumma9/LibCloud.git
cd LibCloud/backend

cp .env.example .env
# Edit .env and set GITHUB_TOKEN. Set OPS_USER/OPS_PASSWORD to enable /ops.

uv sync
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The API is now at `http://localhost:8000`. Check `http://localhost:8000/health`.

> A GitHub token is strongly recommended. GitHub GraphQL requests are heavily rate-limited without one, and private repositories require a token with access.

### 2. Frontend

In a second terminal:

```bash
cd LibCloud/libcloud
npm ci
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/libcloud`, `/api`, and `/s/` to the backend on port 8000.

> Locally, you can also run `./start.sh` from the repo root to start the `my-mongodb` container and open both servers in a `tmux` session (`ENV=dev`).

### 3. Generate a cloud

1. Enter a GitHub username.
2. Optionally paste a GitHub PAT.
3. Click **Generate cloud**.
4. Pick a preset, size, sort order, and logo limit.
5. Export SVG/PNG or create a share link/README snippet.

## Configuration

Copy `backend/.env.example` to `backend/.env` (do not create `backend/app/.env`). When `ENV=dev`, the backend loads `backend/.env.dev` if present; otherwise it prefers `backend/.env` and falls back to `backend/.env.dev`, without overriding real process environment variables.

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `ENV` | empty | Set to `dev` to prefer `backend/.env.dev` over `backend/.env`. |
| `GITHUB_TOKEN` | empty | GitHub PAT used by the CLI and as the server default for web scans. Strongly recommended. |
| `GITHUB_USERNAME` | empty | Default username for `scripts/pipeline_demo.py`; the web UI asks for the username. |
| `MONGO_URI` | built from `MONGO_HOST`/`MONGO_PORT` | MongoDB connection string. If unreachable, stores fall back to memory with a 30s retry cooldown. |
| `MONGO_DB_NAME` | `my_mongodb` | Database name. |
| `OPS_USER` / `OPS_PASSWORD` | empty | Enable the `/ops` dashboard. If either is empty, `/api/ops/*` returns `503`. |
| `FRONTEND_URL` | empty | Extra allowed CORS origin and post-OAuth redirect target. Falls back to `APP_PUBLIC_URL` when unset. |
| `APP_PUBLIC_URL` | empty | Browser-facing base URL for share links, README Markdown, and GitHub OAuth callbacks (no trailing slash). Set to your public domain in production. |
| `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET` | empty | GitHub OAuth app credentials for the Connect GitHub button. Whitespace is trimmed on load. |
| `OAUTH_SESSION_SECRET` | empty | Long random secret used to encrypt the OAuth session cookie. Required to enable GitHub OAuth. |
| `MAX_CONCURRENT_REPO_SCANS` | `5` | Parallel repository scans. |
| `MAX_CONCURRENT_ICON_RESOLVES` | `10` | Shared-access icon lookup pool. |
| `GITHUB_GRAPHQL_BATCH_SIZE` | `5` | Shared-access repositories per dependency query. |
| `PERSONAL_MAX_CONCURRENT_REPO_SCANS` / `PERSONAL_MAX_CONCURRENT_ICON_RESOLVES` | `10` / `20` | Separate, globally bounded worker pools for PAT and OAuth scans. |
| `PERSONAL_GITHUB_GRAPHQL_BATCH_SIZE` | `10` | Repositories per authenticated dependency query. |
| `PERSONAL_GITHUB_RPS` / `PERSONAL_GITHUB_BURST` | `4.0` / `10` | GitHub API pacing per verified GitHub account. |
| `GITHUB_MAX_CONCURRENT_REQUESTS` | `30` | Global GitHub API request concurrency cap across both pools. |
| `REQUEST_TIMEOUT_SECONDS` | `10.0` | HTTP timeout for icon/registry requests. |
| `CRATES_CONTACT_EMAIL` / `APP_REPO_URL` | author / repo defaults | Identity strings sent in `User-Agent` (required by Crates.io crawler policy). |
| `RATE_LIMITS` / `RATE_LIMIT_OVERRIDES` | built-in host map | JSON map of `host -> [requests_per_second, burst]`; overrides merge into defaults. |
| `RATE_LIMIT_DEFAULT_RPS` / `RATE_LIMIT_DEFAULT_BURST` | `10.0` / `10` | Fallback per-host token-bucket limits for hosts not in `RATE_LIMITS`. |
| `RATE_LIMIT_MAX_RETRIES` / `RATE_LIMIT_BACKOFF_*` | `3` / `1.0s`–`30.0s` | Retry count and exponential backoff caps for `429`/`403` rate limits and `5xx` errors. |
| `RUNS_DIR` | `backend/data/runs` | Run report and CLI artifact directory. |
| `PERSIST_RUN_REPORTS` | `false` | When true, web runs also write the `/ops` detail CSVs plus `summary.json` under `RUNS_DIR/<username>/<run_id>/`. Leave false on ephemeral managed filesystems; MongoDB stores the runs. |
| `ICON_CACHE_READ` | `true` | Set to `false` for a cold benchmark: icon-cache reads are skipped, but successful lookups are still written. |
| `LOG_FILE` | `backend/run.log` | Local log file destination, written only when `ENV` is `dev`/`development`/`local`/`test`. Production logs to stdout only. |

PNG/OG rendering uses the vendored `resvg-py` wheel (no system libraries required), so share images work on managed platforms without `librsvg2-bin`; if `rsvg-convert` is installed it is kept as a local fallback.

The frontend uses relative paths, so the simplest production setup serves it from the same origin as the API (or rewrites `/libcloud`, `/api`, and `/s/` via `libcloud/vercel.json`). `FRONTEND_URL` configures CORS and the destination after a successful OAuth connection, falling back to `APP_PUBLIC_URL` and then `/`. API requests use the configured proxy or rewrites.

For GitHub OAuth behind a reverse proxy, set `APP_PUBLIC_URL` to the public frontend origin and register `<APP_PUBLIC_URL>/api/auth/github/callback` in the GitHub OAuth app. Start the connection from that same origin so the browser sends its OAuth state cookie on the callback.

## Docker (full stack + MongoDB)

The included `docker-compose.yml` starts three services: `backend` (FastAPI), `frontend` (Vite dev server proxying to `backend:8000`), and `db` (MongoDB).

```bash
cp backend/.env.example backend/.env
# Edit backend/.env (or backend/.env.dev, which Compose passes to the backend service)
docker compose --env-file backend/.env up --build
```

- Frontend: `http://127.0.0.1:5173`
- Backend: `http://127.0.0.1:8000`
- MongoDB: `127.0.0.1:27017` (loopback only)
- Compose overrides `MONGO_URI` so the backend talks to the `db` service.
- `--env-file backend/.env` keeps the Compose interpolation and container credentials in sync.
- `backend/.env` and `backend/.env.*` are excluded from the backend Docker image by `backend/.dockerignore`.

For a production deployment, build the frontend (`npm run build` in `libcloud/`), put Caddy or Nginx in front, and keep ports 8000 and 27017 private. If you use MongoDB Atlas instead of the local `db` service, point `MONGO_URI` at Atlas and remove the `db` dependency/override.

## CLI & scripts

The CLI runs the full scan, resolves icons, writes SVGs, and exports audit CSVs:

```bash
cd backend
uv run python scripts/pipeline_demo.py
```

Artifacts are written to `backend/data/runs/<username>/<run_id>/`:

| File | Contents |
| :--- | :--- |
| `output.svg` | Web preset, 1400×900 |
| `output_readme.svg` | README card, 920×540 |
| `resolved.csv` | Resolved technologies, counts, methods, and source URLs |
| `resolution_metrics.csv` | Resolution method breakdown |
| `failed_icons.csv` | Real icon misses, classified by failure reason |
| `no_logo_expected.csv` | Curated packages not expected to have a logo (separate from failures) |
| `icon_attempts.csv` | Per-package attempt log: source, URL, status, validation verdict, elapsed, fallback |
| `validation_failures.csv` | Rejected image URLs and reasons |
| `filtered.csv` | Noise/unsupported manifest records |
| `unnormalized.csv` | Packages that could not be normalized |

Web runs store summaries and detail rows in MongoDB (`runs`, `run_resolved`, `run_failures`, `run_no_logo`, `run_unnormalized`, `run_filtered`, `run_validation`, `run_attempts`). Setting `PERSIST_RUN_REPORTS=true` (off by default) additionally writes the detail CSVs plus `summary.json` under `RUNS_DIR/<username>/<run_id>/`; leave it disabled on managed platforms with ephemeral or read-only filesystems.

### Failure taxonomy

`failed_icons.csv` no longer reports every miss as `no_icon_found`. Each row gets one reason from the per-attempt evidence:

| Reason | Meaning |
| :--- | :--- |
| `no_logo_expected` | Curated utility/CLI/helper with no brand mark; not requested at all, written to `no_logo_expected.csv`, counted separately, never in `failed_count`. |
| `identity_unmapped` | The lookup name is a scope/role word (`core`, `web`, `v1`) rather than a brand. |
| `identity_unverified` | A name-search identity could not be confirmed, or a source was rejected as an unrelated logo. |
| `brand_asset_missing` | A catalog identity was found, but its logo could not be retrieved. |
| `linked_asset_missing` | Registry project links were found, but no acceptable asset was discovered. |
| `provider_missing` | No acceptable image or stronger identity evidence was found. |
| `rejected_banner` | A candidate was fetched but rejected as a wide GitHub OpenGraph banner. |
| `rejected_placeholder` | A candidate was rejected as a default/placeholder favicon or learned generic icon. |
| `rate_limited` | GitHub returned 403/429, or any host returned 429. |
| `provider_error` | Timeout, empty response, invalid JSON, or 5xx. |
| `deferred` | Reserved for the deferred-resolution queue. |
| `wrong_icon` | Reserved for correctness audits; never emitted as a miss. |

`summary.json` carries `failed_count` (real misses only), `no_logo_expected_count`, `failure_reasons`, and `icon_attempt_count`. No-logo packages have their own count and CSV and are not part of any failure total or rate.

### Logo evaluation

Use saved regular and benchmark runs to build a reproducible review sample:

```bash
cd backend
uv run libcloud audit --date 20261219 --include-benchmarks
uv run libcloud evaluation-build --date 20261219 --limit 500 --out data/ml/evaluation-20261219.csv
uv run libcloud evaluation-score data/ml/evaluation-20261219.csv
```

The dataset deduplicates package/source/outcome pairs and samples across resolution methods and failure reasons. Exact catalog identity matches and existing curated no-logo records receive provenance-based seed labels. Unverified source identities remain pending review. Review the source image and package identity independently before setting `label_source` to `manual`. Supported labels are `correct`, `wrong_icon`, `valid_parent_brand`, `no_logo_expected`, `known_brand_missing`, and `uncertain`. Leave `label` empty for pending review. Rebuilding the same CSV preserves manual labels and notes. The scoring command reports precision and coverage using independent manual reviews.

Local maintenance scripts in `backend/scripts/` (ignored by `.gitignore` except `pipeline_demo.py`):
- `uv run python scripts/seed_catalog.py`: compiles `app/catalog/*.json` (Devicon, SimpleIcons, Iconify) into MongoDB `tech_catalog`.
- `uv run python scripts/sync_runs_to_db.py`: imports historical `RUNS_DIR` reports into MongoDB.
- `uv run python scripts/compare_runs.py [username...]`: benchmarks pipeline metrics against the latest saved run.
- `uv run python scripts/cold_benchmark.py`: runs a fixed user set with `ICON_CACHE_READ=false` and writes `baseline.json`/`baseline.csv` under `backend/data/benchmarks/`.
- `uv run python scripts/delete_target_icons.py`: clears cached Go/Kotlin/Rust icons and repos from MongoDB.

## API

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` / `POST` | `/libcloud?username=<user>` | Scans up to 300 eligible repositories, most recently pushed first, and streams progress as Server-Sent Events (`text/event-stream`). Add `scan_all=true` for the full history. |
| `POST` | `/api/shares` | Stores an immutable layout scene (`username`, optional `title`, `defaults`, `scene`). Returns the share id, page/image URLs, README Markdown, and one URL per theme. |
| `GET` | `/s/{share_id}` | Public share page with theme/size/sort switcher. |
| `GET` | `/s/{share_id}/cloud.svg?theme=&size=&sort_by=&max=` | Themed SVG, cached and ETagged. |
| `GET` | `/s/{share_id}/cloud.png?theme=&size=&sort_by=&max=` | Themed PNG, rasterized on demand and cached. |
| `GET` | `/s/{share_id}/og.png` | Fixed social-size OpenGraph image. |
| `GET` | `/health` | Health check. |
| `GET` | `/api/ops/summary` | Ops overview. |
| `GET` | `/api/ops/runs` | Run history (`username`, `limit`). |
| `GET` | `/api/ops/runs/{run_id}` | Run summary and detail rows. |
| `GET` | `/api/ops/details/{kind}` | Detail rows by kind (`resolved`, `failures`, `unnormalized`, `filtered`, `validation`, `attempts`; optional `username`/`run_id`). |
| `GET` | `/api/ops/search?q=` | Search run details. |
| `GET` | `/api/ops/runs/{run_id}/{kind}.csv` | CSV export. |

The scan toolbar lets users select all repositories and manage GitHub access through OAuth (when configured) or a personal access token. The CLI supports `scan --scan-all`. Public GitHub OAuth sign-in requests `read:user public_repo` to enable dependency-graph scanning. The `public_repo` scope includes write permissions, while private repository access requires explicit opt-in. Existing OAuth sessions must reconnect to authorize the new scope. Authenticated scans use larger batches and dedicated worker pools, and their GitHub API and repository-search quotas are paced per verified GitHub account. Requests slow as the quota approaches exhaustion. Quota exhaustion is reported with the `github_rate_limit` event code.

For `/libcloud`, pass the token as `Authorization: Bearer <token>`. The `token` query parameter is not accepted so user PATs never end up in access logs or browser history.

SSE events include `job.accepted`, `repo.discovered`, `repo.page`, `repo.listed`, `repo.scan.start`, `repo.scan.done`, `package.found`, `icon.resolved`, `icon.failed`, `done`, and `error`. Each event is a JSON envelope with `job_id`, `type`, `ts`, `seq`, and `data`.

## Architecture

```mermaid
flowchart LR
    U[Browser] --> C[Caddy / static frontend]
    C -->|/libcloud /api /s| B[FastAPI]
    B --> G[GitHub GraphQL / REST]
    B --> M[(MongoDB)]
    B --> I[Icon CDNs, registries, favicons]
    B -->|SSE events| C
```

Data flow: GitHub → dependency parser → normalization/noise filter → icon resolver → frequency-weighted cloud layout → SVG/PNG/share snapshot.

## Project layout

```text
backend/
  app/
    catalog/         # Devicon, SimpleIcons, Iconify JSON catalogs
    constants/       # Per-ecosystem NORM/NOISE maps, regex rules, SLUG_MAP
    export/          # Standalone wordcloud SVG generator
    imaging/         # Image validation, placeholder checks, PNG pixel diff
    parsers/         # Manifest parsers and normalization coordinator
    reporting/       # Run context, CSV/JSON report persistence
    routes/          # /libcloud, shares, health, ops
    services/        # Scanning, icon resolution, pipeline, rate limiter
    sources/         # DB cache, icon libraries, registries, favicons, GitHub
    storage/         # MongoDB stores with cooldown recovery and LRU fallbacks
  scripts/           # CLI pipeline, catalog seeding, run sync & benchmarks
  tests/
libcloud/
  src/               # React app, presets, D3/GSAP canvas, ops dashboard
  tests/             # Frontend unit tests
docker-compose.yml   # backend + frontend + MongoDB
start.sh             # Local tmux dev launcher
```

## Development

```bash
# Backend tests
cd backend
uv run pytest

# Frontend lint, typecheck, tests, and production build
cd ../libcloud
npm run lint
npx tsc --noEmit
npm test
npm run build
```

## Troubleshooting

| Symptom | Likely cause |
| :--- | :--- |
| GitHub `401`/`403` or scans return no repos | Missing/invalid token or rate limit. Set `GITHUB_TOKEN` or paste a PAT in the UI. |
| `503` from `/api/ops/*` | `OPS_USER` or `OPS_PASSWORD` is empty. |
| SSE disconnects or progress arrives in bursts | Reverse proxy buffering or a short read timeout. Disable buffering and raise the timeout. |
| Ops page 404s on reload | The static server is not falling back to `index.html` for `/ops/*`. |
| Icons missing | Check the ops failures view or `failed_icons.csv`. Default/placeholder favicons are rejected intentionally. |
| Data disappears after restart | MongoDB is unreachable, so the app used its in-memory fallback. Check `MONGO_URI` and networking. |
