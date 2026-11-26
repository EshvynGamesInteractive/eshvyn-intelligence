# TASKS — Eshvyn Intelligence

_Last updated: 2026-11-26 (session 3). Source of truth: `FEATURE_MATRIX.json` and `docs/FEATURE_AUDIT.md`. Buckets: 87 working & verified · 21 working, needs end-to-end verification · 19 implementable with public data · 181 require external inputs · 20 redefined/unsupported._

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


## Session 3: reliable free-first product (2026-11-26)
Evidence: 58 backend tests + 4 live-provider tests (`ESHVYN_LIVE=1`) + 13 frontend tests + 2 MCP tests passing; browser-verified flows listed below.

### Done and verified in the running app
- [x] Core journey: live search (Hill Climb Racing, Play PK) → profile → **Track competitor / Add as my app** buttons → **Refresh all tracked** (1/1 updated) → **History tab** (ratings, install brackets, change log, 7/30d growth) → Compare → Export CSV/Excel (observed / estimated / actual columns separate)
- [x] Fixed: Apple ratings-ratio estimates leaked onto Google Play apps (stale rows showed "~517M EST"). Read paths and the explorer sort now restrict to iOS; regression test added. 41 stale rows are left in place but ignored.
- [x] Fixed: 7-day growth ignored snapshots just over 7 days old
- [x] Safe native schema reconcile (adds missing columns, stamps Alembic head; DB backed up first) + migration `6a1b2c3d4e50`
- [x] Tracked apps refreshed daily even when not in charts (both stores); Steam tracked games; tracked keywords; Game IQ tagging; alerts evaluation, all in the daily pipeline (native scheduler and Celery)
- [x] Executive Dashboard, Market Analysis (chart share, concentration, new entrants), printable report
- [x] Alerts: 6 rule types, dedupe, unread bell, Slack webhook restricted to hooks.slack.com
- [x] Keyword tracking: daily checks, history chart, gap analysis, listing coverage
- [x] Game IQ rules-v1: 4,892 games tagged; performance by mechanic/theme/mode/monetization; 30 evidence-ranked non-puzzle concepts
- [x] Steam: search, details, current players, recommendations, price/discount history, DLC labelled, store lists (upcoming price not shown as 0)
- [x] Publisher compare, competing publishers, launch cadence; competitor launch feed; PK emerging studios (origin caveat); App Store localization gaps; model monitoring
- [x] MCP server (11 tools), live stdio handshake verified
- [x] Docker and native pipeline aligned (Celery beat → `full_refresh`); API image copies workspace manifests

### Not done / blocked (exact blockers)
- [ ] **Docker untested:** the Docker daemon isn't running on this Mac. Start Docker Desktop, then run `docker compose up --build`
- [ ] Breakout Apps / Fastest Growing / Trending: logic tested, but they need ≥2 daily chart snapshots before they show real results (they will after tomorrow's 09:15 run)
- [ ] Download/revenue calibration: needs an **App Store Connect API key** (Issuer ID, Key ID, .p8) or imported daily actuals for an **iOS** app
- [ ] Google Play country downloads/revenue: needs a paid licensed provider (approval required)
- [ ] AI assistant / Generative AI module: needs an LLM API key (`ESHVYN_ANTHROPIC_API_KEY` or `ESHVYN_OPENAI_API_KEY`)
- [ ] Ad intelligence: needs a Meta Ad Library token (verified developer) and/or a TikTok Commercial Content API application
- [ ] SDK intelligence: needs a lawful APK/IPA source; Play doesn't permit APK download
- [ ] Email alerts: needs SMTP settings
- [ ] Pakistani studio origin: no public field; needs a manual verification workflow (implementable, not built)
- [ ] Implementable with public data but not built: Custom Dashboards, Custom Market Segments, Store Featuring Analysis, Organic Visibility summary, Game Genres/Subgenres views, Game Features, Trending Mechanics (needs history), Emerging Genres, Steam developer/publisher rankings, genre trends, Webhooks (needs SSRF-safe design), Data Feeds, API usage dashboard, Organization/Subscription management, Worker monitoring
- [ ] Playwright automation of the browser flows (manually verified this session)

### Next executable tasks
1. After 2+ daily runs: verify Breakouts / Trending / alert firing on real changes, then promote them in `tools/gen_feature_matrix.py`
2. Build Custom Market Segments (saved filter + chart-share view) and Organic Visibility (keyword position summary per app)
3. Add Playwright e2e for the core journey


## Installs, revenue and history (2026-11-26, later)
- [x] Google Play **installs per day / 7d / 30d / month** for any app (own or competitor) from the public page install counter (`maxInstalls`), stored daily. Partial windows are labelled; decreases are never shown as negative installs. Counters started 2026-11-26, so day/7d/30d values appear after the next daily run
- [x] Own apps: CSV import accepts optional `revenue,currency`; **Actuals** tab shows downloads and revenue per day / ISO week / month for any past period you import
- [x] Install and revenue columns in My Apps, Competitors, Dashboard and exports
- [ ] Competitor revenue: not published by any free source → requires a licensed provider (not implemented, not estimated)
- [ ] Publisher country: Google Play's public data returned no developer address for every sampled app; Apple's API has none → remains Blocked
- [ ] Months before Eshvyn started collecting: not available from free public sources (stores don't publish history); own apps can import past console exports


## Appfigures licensed estimates (2026-11-26)
- Revert point: git tag `revert-point-before-appfigures` (+ DB backup `data/eshvyn.backup-before-appfigures-*.db`)
- [x] Appfigures API v2 provider (PAT bearer auth, product lookup by store id, daily + country estimates, 420 quota / 403 access handling), 24h cache, `licensed_estimates` table kept separate from observed data, Eshvyn estimates and imports
- [x] App page panel: downloads + revenue for last day / 7d / 30d, monthly (90 days), top countries; Revenue card uses Appfigures when connected
- [ ] **Blocked on you:** Appfigures account with API access and the Estimates license → put a Personal Access Token in `.env` as `ESHVYN_APPFIGURES_TOKEN`, restart the API. Not verified against the live Appfigures API yet (mocked tests only)
