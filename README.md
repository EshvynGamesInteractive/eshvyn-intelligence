# Eshvyn Intelligence

An independent app and game market-intelligence platform, built clean-room for **Eshvyn Games**. Sensor Tower, AppMagic and VGI were studied only as functional references. The research is in `research/`.

> **Honesty rule.** Every metric carries a provenance label: *Observed*, *Estimated*, *First-party*, *Licensed*, *Synthetic demo* or *Unavailable*. When we lack legitimate data, the UI says **"Insufficient data"** instead of showing a number.

## What works today (verified in the running app, 2026-11-26)
- **Find and track apps yourself:** live search on Google Play and the App Store by name, package ID or store link → app/publisher profile → **Add as my app / Track competitor** (buttons on every app page) → **Refresh all tracked** → daily **History** (ratings, install brackets, versions, change log, 7/30-day growth) → **Compare** → **Export CSV/Excel**, with observed, estimated and imported-actual columns kept separate.
- **Executive Dashboard** (`/dashboard`), **Market Analysis** with chart share and breakouts (`/market`), **printable report** (`/reports`, Print → PDF).
- **Alerts** (`/alerts`): rules on rank moves, rating drops, new versions, install-bracket increases, ratings growth and keyword moves; in-app notifications with an unread bell; optional Slack webhook.
- **ASO:** live keyword research (`/aso`) and **Keyword Tracking** (`/aso/tracking`): saved keywords re-checked daily, position history, competitor gaps, listing keyword coverage.
- **Game IQ** (`/game-iq`): original taxonomy auto-tagged from public descriptions (matched phrases shown as evidence), mechanic/theme/mode/monetization performance (chart demand vs supply), and up to 30 evidence-ranked **non-puzzle concepts** slotted over 6 months.
- **Steam** (`/steam`): live search, concurrent players, positive reviews, price/discount history, upcoming/new/top-seller lists. Unit sales and revenue are not public and not estimated.
- **Publishers:** explorer, profile, full portfolio fetch, compare (2–6), competing publishers, launch cadence. **Pakistan Games:** PK charts with an exclude-puzzle filter, genre mix, emerging studios.
- **Private actuals:** validated daily-download CSV import for your own apps (idempotent, org-private, never zero-filled).
- **MCP server** (`services/mcp`) so Claude can query Eshvyn. **Admin:** providers, jobs, users, flags, audit, model monitoring.
- **Honesty:** every metric is labelled Observed / Estimated / First-party / Unavailable. The only estimate is the experimental Apple ratings-ratio model (iOS only, uncalibrated). The full audit of all 328 features is in `docs/FEATURE_AUDIT.md`.

## Quick start (native, Mac mini; no Docker needed)
```bash
scripts/dev-api.sh      # FastAPI on http://localhost:8000 (docs: /docs); creates .venv on first run; ESHVYN_RELOAD=1 for auto-reload
```
```bash
scripts/dev-web.sh      # React on http://localhost:5173 (proxies /api to :8000)
```
```bash
scripts/collect.sh us pk   # collect Apple charts + enrich metadata (~2 min per 2 countries)
```
Open http://localhost:5173 and register. The first account owns the workspace. A local test login, if one was created for you, is in `database/seeds/dev_login.local.env` (gitignored).

Requirements: Python ≥ 3.9 and Node ≥ 20. SQLite is used natively (`data/eshvyn.db`).

## Scheduled collection
The API server runs a daily collection at **09:15 local** (US + Pakistan; configure `ESHVYN_SCHEDULE_*` in `.env`). It also catches up when the server starts after a missed run. Status and a **Run now** button are in Admin → Overview. Collection only happens while `scripts/dev-api.sh` is running. If you want it to run with no server, move the project out of `~/Desktop` (macOS blocks background agents from Desktop) and load `infrastructure/com.eshvyn.intelligence.collect.plist`.

## Full stack with Docker
```bash
cp .env.example .env && docker compose up --build
```
This runs TimescaleDB/Postgres, Redis, the API (Alembic migrations run on start), a Celery worker with beat (the same daily full pipeline as native) and the Nginx-served web build.

> **Docker status: untested.** The Docker daemon was not running on this Mac in any session, so `docker compose up --build` has never been run. The Dockerfiles were reviewed for consistency with the native setup (Node + parser in the API image, workspace manifests, the same pipeline).

## Tests
```bash
ESHVYN_LIVE=1 .venv/bin/pytest -q tests/live   # optional: hits real Apple/Google Play/Steam endpoints
```
```bash
node --test services/mcp/test.mjs
```
```bash
.venv/bin/pytest -q
```
```bash
npm run test -w @eshvyn/web
```

## Layout
```
apps/web            React 19 + TS + Vite + Tailwind v4 + Radix/shadcn-style UI + TanStack Query/Table + Zustand + ECharts
apps/admin          (admin is currently a protected section of apps/web)
services/api        FastAPI + SQLAlchemy 2 + Alembic + Pydantic 2
services/collectors Provider framework + Apple providers + provider registry (incl. awaiting providers)
services/estimation Estimation engine (Milestone 3)
services/workers    Celery app + beat schedule
packages/shared     Generated navigation + feature status
packages/charts     ECharts wrapper + chart option builders
database/migrations Alembic migrations     research/  REA research + evidence
```

## Data-source boundaries
Google Play public storefronts are collected through the open-source `google-play-scraper` parser (pinned npm dependency). Public install brackets are worldwide lifetime lower bounds, never exact or country downloads. No paid subscription or Google credentials are required. Parsing can break when Google changes pages; failed collections keep previous charts and report errors. Country/monthly downloads, revenue, usage/DAU, ad creatives, SDKs, Steam and web traffic are **not** invented. Each has a provider entry with status `awaiting_provider` and a documented lawful sourcing path (`research/DATA_SOURCE_RESEARCH.md`).


## Google Play collection

Run `npm install` once (Node.js 22 recommended). The native API launcher checks the parser dependency, and Docker includes Node and production parser dependencies.

```bash
PYTHONPATH=services/api:services/collectors:services/estimation .venv/bin/python -m app.cli collect-play --countries pk us --categories GAME APPLICATION --limit 50 --enrich-limit 50
```

Default collection captures the top 50 free, paid and grossing entries for Apps and Games in US and Pakistan. Up to 50 app listings are enriched per run, prioritizing missing/oldest details; remaining apps show “Refresh details” for their install bracket. Select a subcategory and **Fetch this Play chart** to expand coverage. Native daily collection and the main Fetch data button include Google Play; Docker runs the same full pipeline once a day via Celery beat (ESHVYN_SCHEDULE_HOUR/MINUTE, UTC). Reviews are fetched on app refresh (up to 50 recent entries).

Google Play app ratings and install brackets are not fed into the Apple ratings-ratio estimation model. Storefront charts can differ by device/account, and public listing data cannot reproduce Sensor Tower's proprietary country download/revenue estimates.


## Live discovery and My Applications

Use **Live App & Publisher Search** (also available inside Explorer, Publisher Explorer and My Applications). Enter an app/studio name, Android package ID, or Google Play/Apple app or developer URL. Results are fetched on submission, kept in provider order and shown directly; they are not re-filtered by a database name search. Global search now offers a live-store action and collected publisher matches.

Select **My app** or **Competitor** on a result to save it to your organization's tracking list. This requires no developer-console credentials and does not assert verified ownership. The legacy My Applications feature URL redirects to the working page.

My Applications accepts normalized daily-download CSV (`date,country,downloads`) with a validate/preview step. Imports are organization-private, upsert by app/date/country, reject invalid or duplicate rows atomically, and do not turn missing dates into zeros. A last-30-complete-days total is only shown for a country with all 30 rows; partial coverage is displayed explicitly. These values are labeled user-imported first-party reports, not store-verified metrics.

**Keyword Research** (`/aso`) supports live public keyword results, Play suggestions, observed search-result order and accumulated hourly history. App profiles have a **Similar apps** tab (public Play recommendations; Apple uses explicitly labeled same-category matches). Search volume, difficulty and keyword download estimates are not derived from positions.

Feature status is still explicit: 66 routed features out of 328 after this update; 116 not started, 143 awaiting providers and 3 blocked. Routing a public workflow does not complete proprietary advertising, audience, usage, revenue or other planned analytics modules.
