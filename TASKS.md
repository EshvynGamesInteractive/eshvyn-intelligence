# TASKS — Eshvyn Intelligence

_Last updated: 2026-11-26 (session 2). Feature-level status lives in `FEATURE_MATRIX.json` (41 Completed · 25 Testing · 143 Awaiting Data Provider · 116 Not Started · 3 Blocked)._

## Milestone 1: REA research and foundation ✅
- [x] REA tools discovered and run (5 browser-scenario captures: sensortower.com, app top charts, VGI, AppMagic, plus the earlier homepage). Evidence in `research/evidence/`
- [x] Research docs in `research/` (REA_FINDINGS, SENSOR_TOWER_RESEARCH, COMPLETE_FEATURE_MATRIX, DASHBOARD_PAGE_MAP, API_RESEARCH, DATA_SOURCE_RESEARCH, ESTIMATION_RESEARCH, DATABASE_ARCHITECTURE, SYSTEM_ARCHITECTURE, IMPLEMENTATION_TASKS)
- [x] Monorepo scaffold, git, npm workspaces, Python venv
- [x] DB models + Alembic initial migration (SQLite native / Postgres in compose)
- [x] FastAPI backend, auth (cookie JWT + API keys), roles, audit log
- [x] React app shell: collapsible nested sidebar (all 326 features), breadcrumbs, ⌘K palette, light/dark, notifications
- [x] Docker Compose (Timescale, Redis, API, Celery worker/beat, Nginx web), CI workflow

## Milestone 2: real app intelligence (mostly done)
- [x] Apple charts / Lookup / Search / Reviews providers (rate limit, retry, 403 respected, normalization, dedupe, provenance)
- [x] Historical snapshots: hourly rank snapshots, daily app metadata snapshots
- [x] App Explorer, App Details, Publisher Explorer/Profile, Charts, Compare, Watchlists, Saved Searches, exports
- [x] Pakistan Games (charting games, exclude puzzle, genre mix)
- [x] **Daily scheduled collection**: in-process scheduler in the API (`app/scheduler.py`) runs at 09:15 local for US+PK (charts + full metadata re-snapshot), catches up on start, marks interrupted runs failed and retries them, and has a *Run now* button in Admin. It runs only while the API server is running.
  - launchd was tried first and **blocked by macOS privacy protection** (bash can't read `~/Desktop`; exit 126). The plist is kept in `infrastructure/` for use if the project moves out of Desktop or bash gets Desktop access
- [ ] Widen coverage: add countries `in gb ae sa bd id tr` (≈ 54 requests per country)
- [x] Google Play public charts, search/import, metadata, global install brackets, reviews, store-aware UI, daily collection and exports (free npm parser). Licensed country download/revenue estimates remain unavailable.
- [ ] Publisher country: parse EU DSA trader info where available, plus a manual verification UI for Pakistani studios
- [ ] Playwright e2e suite (manual browser verification was done this session; automation pending)

## Download estimates v0 + Fetch button ✅ (2026-11-26)
- [x] **Fetch data** button in the top bar: runs charts → app details & rating counts (US + PK stores) → estimates, with live progress
- [x] Ratings-ratio model v0 (`services/estimation/estimation/downloads.py`): lifetime downloads = Apple rating count ÷ 2% (range ÷5% … ÷1%), per storefront. 30-day estimate once 7+ days of daily rating history exist
- [x] Every estimate stores value, low/high bounds, confidence, model version, input source, computed time and validation status (`unvalidated`)
- [x] Shown with an EST badge plus hover range in Explorer (sortable and filterable), Charts, App detail (Estimates tab), Publisher, Pakistan, Compare, CSV/Excel export
- [ ] Calibrate against App Store Connect ground truth (needs API key), then raise confidence and mark validated

## Milestone 3: market intelligence (next)
- [ ] **Next executable task:** connect App Store Connect API for Eshvyn Games' own apps (needs an API key from you) → `calibration_truth` table
- [ ] Rank→downloads model v0 (segmented power law, per country), with backtest, MAE/RMSE/MAPE and bias, stored in `model_versions`. Writes `estimates` with lower/upper bounds and confidence. Behind the `estimates` feature flag
- [ ] Revenue model v0 from grossing ranks
- [ ] Original Game IQ taxonomy (YAML) + LLM tagging pipeline + review UI
- [ ] Market size, category and country analysis, opportunity finder
- [ ] Six-month roadmap generator (up to 30 non-puzzle concepts), evidence-linked

## Milestones 4–7
See `research/IMPLEMENTATION_TASKS.md`.

## Known issues / decisions
- Docker daemon was not running on this Mac, so `docker compose up` is **untested**. The native path is verified.
- macOS privacy settings blocked the app's preview launcher from reading `~/Desktop`, so the servers were started from the shell.
- Apple's legacy RSS caps lists at 100. The newer Marketing Tools RSS returned 504 when tested.
- Apple's reviews RSS returns no entries for some apps and countries (e.g. Roblox US). Shown as an empty state.
- In-app purchase presence and developer country are not exposed by Apple's public APIs, so they're shown as Unknown.


## Live search and self-service app tracking (2026-11-26)
- [x] Unified live discovery for app/studio names, Android package IDs and validated app/developer links.
- [x] Preserve live result order; stop losing imported apps behind a local name filter.
- [x] Global live-search actions + actual publisher matches; Publisher Explorer live portfolio search.
- [x] My Applications and Tracked Competitors with organization-scoped add/remove and refresh.
- [x] Private owned-app daily-download CSV validation, preview, idempotent import and honest 30-day coverage.
- [x] Latest estimates selected per app (previous global-latest batch lookup hid valid older app estimates).
- [x] Public keyword research, suggestions, observed result positions/history; similar-app discovery.
- [x] Browser verified: package search → Ludo King result → competitor add → list → untrack; old My Applications link redirects correctly.
- [ ] Full product remains incomplete: the generated matrix preserves every unfinished feature. 66 routed features / 328 total; no blanket completion claims.
