# Sensor Tower: Technical and Functional Analysis
**Prepared for:** Eshvyn Intelligence (independent competitor build)
**Date of examination:** 2026-11-26
**Targets:** `https://sensortower.com` (marketing site) and `https://app.sensortower.com` (product app)

---

## 0. Scope, method and access limits

| Item | Status |
|---|---|
| REA MCP `capture_browser_scenario` run against the homepage and public Top Charts | ✅ Done. Evidence in `evidence/homepage_scenario.json` and `evidence/topcharts_scenario.json` |
| REA evidence bundle exported | ✅ `evidence/rea_evidence_bundle.json` |
| Public marketing pages (20 product, solution and trust pages) read from Next.js page-data JSON | ✅ `evidence/pages/*.json` and `*.txt` |
| Public app pages (Top Charts, Trending, App Overview, Publisher Overview) explored in a browser | ✅ Screenshots in `screenshots/` |
| Public JS bundles fingerprinted for libraries, routes and API paths (strings only; no code reproduced) | ✅ `evidence/app_all_paths.txt` and `evidence/app_api_paths.txt` |
| **Authenticated session** | ❌ **None.** The browser pane was logged out. I did not sign in (entering passwords isn't allowed). Every gated route redirected to `/users/sign_in` |
| Direct calls to the app's JSON API from the shell | ❌ **Blocked by the session's permission classifier.** I didn't retry or work around it. API shapes below come from request metadata and the rendered UI |
| Internal or admin routes found in bundles (`/overlord`, `/internal-admin-tools`, `/api/internal/playground`) | ⚠️ Listed for completeness only. **Not accessed** |

Legend used across all documents:
- ✅ **Verified**: directly observed, with an evidence file.
- 🟡 **Hypothesis**: reasonable inference from evidence or industry practice.
- ❓ **Unknown**: could not be determined without authenticated or proprietary access.

---

## 1. Executive summary

Sensor Tower is a **multi-product digital market-intelligence suite**. It runs on two separate web stacks:

1. **Marketing site (`sensortower.com`)**: ✅ Next.js (Pages Router, Turbopack build), hosted on **Netlify** (edge-cached), with **Contentful** as the headless CMS. Available in 4 locales (en-US, zh-CN, ja, ko).
2. **Product app (`app.sensortower.com`)**: ✅ a **Ruby on Rails** monolith with Webpacker/Shakapacker `/packs/` bundles served from **CloudFront**, and a **React** SPA layer. It uses **MUI** (Material, X Data Grid Pro/Premium, X Date Pickers Pro), **Highcharts 13.1.1** for charting, Emotion CSS-in-JS, Redux and Immutable.js. Login uses **Devise** with email-first sign-in plus Google OAuth, Okta and SAML SSO.

The product families seen in routes and marketing are:

| Product family (current branding) | App route prefix | Legacy name in the request |
|---|---|---|
| App Performance Insights | `/app-analysis/*`, `/overview/:id`, `/top-charts`, `/market-analysis/*`, `/store-intel/*` | Store Intelligence, App Intelligence, Download and Revenue Estimates |
| Advanced Usage / Consumer Intel | `/usage-intel/*`, `/consumer-intel/*`, `/dau-and-mau` | Usage Intelligence |
| App Advertising Insights | `/ad-intel/*`, `/app-analysis/creative-gallery`, `/app-analysis/impression-share`, `/market-analysis/top-advertisers|top-creatives` | Advertising Intelligence, Ad Creative Library |
| Store Marketing (ASO and Paid Search) | `/store-marketing/aso/*`, `/store-marketing/paid-search/*`, `/store-marketing/reviews|ratings` | ASO Intelligence, Keyword Research |
| Game IQ | `/market-analysis/iq-explorer`, `/api/game_taxonomy/*` | Game Intelligence (mobile) |
| Video Game Insights (VGI: Steam, PlayStation, Xbox) | `/vgi/*`, `/vgi/beta/*`, `/wishlists-and-followers`, `/units-and-revenue`, `/player-insights` | Game Intelligence (PC and console) |
| Live Ops (Playliner, acquired 2025) | `/playliner/beta/{articles,calendar}` | — |
| Publisher pages | `/publisher/{ios,android,unified}/:id`, `/store-intel/top-publishers`, `/store-intel/publisher-breakdown` | Publisher Intelligence |
| Web Insights (with Gen-AI and SEO) | `/web-insights/*`, `/gen-ai/*` | Web Intelligence |
| Audience Insights | `/audience-insights/*` | Audience Intelligence |
| Pathmatics Digital Advertising | `/pathmatics/*` | Pathmatics |
| Retail Media Insights | `/pathmatics/retail-media-network*`, `/api/ads/retail_media/*` | Retail Media Intelligence |
| Market Analysis | `/market-analysis/{market-size,top-apps,top-advertisers,top-creatives,top-sdks,iq-explorer}` | Market Intelligence, Competitive Analysis |
| Workspace | `/dashboards`, `/workspace/saved-reports`, `/alerts/*`, `/app-analysis/csv-builder`, `/pathmatics/report-builder`, `/data-studio` | Reports, Watchlists and Alerts |
| Connect | API (`/api/docs`), Scheduled Data Feed (Parquet/CSV), Snowflake share, Salesforce app, Slack and e-mail alerts, **MCP Server** | — |
| Sense AI (LLM assistant) | `/sense-ai`, `/web-insights/sense-ai`, `/pathmatics/sense-ai`, `/api/chatbot/*` | *(additional)* |

**Features beyond your list:** Sense AI chatbot; MCP Server; SDK Analysis (`/app-analysis/sdk-analysis`, `/market-analysis/top-sdks`); Install-Base Penetration; Metro Insights; Download Channels; Web-store (D2C) revenue; IAP Insights; Ad Monetization; Firebase Metrics; Featured placements (`/featured/{today,apps,games}`); Update Timeline with official and custom annotations; Custom Fields and App Tags; Data Credits; Entity Groups; Gen-AI brand mentions and LLM market share; SEO keyword performance; Steam credentials linking; Snowflake and Salesforce settings; Chrome extension ("Get Web Insights Right in Your Browser").

---

## 2. Data provenance: key findings

Each finding has a status tag. Details are in `ESTIMATION_MODELS.md` and `DATA_SOURCE_ALTERNATIVES.md`.

| Question | Finding | Status | Evidence |
|---|---|---|---|
| Where do the core estimates come from? | "data from our proprietary panel, first party data, and publicly available data, like earnings releases … we model our data to estimate how the global population engages online" | ✅ | `evidence/pages/responsibly-sourced-data.txt` |
| Panel size and how it's built | A panel of more than 10M consumers using Sensor Tower-owned apps and browser plugins. The page names a file manager, a game, VPN, adblock, "Friendly" social and streaming browsers, a shopping assistant and Phone Guardian | ✅ | same file |
| Privacy | De-identified on device, differential privacy, IDFA/GAID never used deterministically, SOC 2 | ✅ (self-reported) | same file |
| data.ai merger | Acquired data.ai in 2024. A new combined panel and model pipeline launched in 2025 | ✅ | `evidence/pages/product_mobile-app_app-performance-insights.txt` |
| Download and revenue estimates | Proprietary modeling plus panel methods. Store rank and public-API signals are 🟡 almost certainly model inputs | ✅ / 🟡 | same |
| Historical rankings | The public Top Charts UI calls `GET /api/ios/category_rankings?offset&limit&category&country&date&device`, so ranks are stored daily per country, category, device and chart. 🟡 Collected by polling store chart endpoints | ✅ / 🟡 | `evidence/topcharts_requests.tsv` |
| Ad creatives (Pathmatics) | "First-party panel data … automated web crawlers that detect creatives, placements, and ad paths … partnerships and platform integrations … ML models to estimate spend and impressions" | ✅ | `evidence/pages/product_digital-advertising_pathmatics.txt` |
| Mobile ad intelligence | 🟡 Panel devices observe in-app ad impressions and attribute them to ad networks. The `/api/ads/page_capture` endpoint suggests creative capture | 🟡 | `evidence/app_api_paths.txt` |
| DAU and MAU | Panel-derived. Advanced Usage is "free of additional filtering" (unmodeled), while standard usage is modeled | ✅ | `product_mobile-app_advanced-usage-insights.txt` |
| Keyword popularity | ❓ Current formula not public. Historically a 0–10 "Traffic Score" from Sensor Tower's own algorithm. 🟡 Today likely blends Apple Search Ads popularity (5–100), autocomplete position and panel search behavior | ❓ / 🟡 | web search (see `REA_FINDINGS.md`) |
| Publisher country | The App Overview shows a "Publisher Country" field. 🟡 Taken from store developer addresses (EU DSA trader disclosures, Google Play developer address) and enriched | ✅ field / 🟡 method | `screenshots/03_app_overview_public.jpg` |
| App and game classification | Store categories plus "We use AI to tag ad creatives and apps at scale". Game IQ has 70+ sub-genres; VGI has 13 genres, 50+ sub-genres and 500+ tags. Live Ops data is "manually and systematically captured" | ✅ | page texts |
| Update frequency | API and Snowflake "updated daily" / "refreshed daily". Game IQ has daily alerts. VGI holds 10+ years of daily time series | ✅ | `product_connect.txt`, `product-video-game-insights.txt` |
| Requires proprietary panel | Usage, retention, demographics, audience personas, cross-app overlap, web traffic paths, mobile ad impressions, and download/revenue calibration | 🟡 (strong) | — |

---

## 3. What Eshvyn Intelligence can realistically replicate

| Capability | Can be built from open or licensed data | Needs your own consented panel or partnerships |
|---|---|---|
| Top charts and rank history (iOS) | ✅ Apple RSS/Marketing Tools feeds plus iTunes Search/Lookup API | — |
| Top charts (Google Play) | ⚠️ No official chart API. Use a licensed provider or a ToS-compliant collector | — |
| App metadata, ratings, reviews, versions | ✅ Official lookup APIs and RSS review feeds | — |
| Download and revenue estimates | 🟡 Rank→volume models calibrated with ground truth from opted-in developers (App Store Connect / Play Console sharing) | Calibration partners |
| DAU/MAU, retention, session time | ❌ Without a panel. Proxies: SDK partnerships, opt-in analytics sharing | ✅ Panel |
| Keyword research | ✅ Apple Search Ads popularity (with your own ASA account), autocomplete, keyword rank tracking via search APIs | — |
| Ad creative library | ✅ Meta Ad Library API, Google Ads Transparency Center, TikTok Commercial Content Library, LinkedIn Ad Library, EU DSA ad repositories | — |
| Ad spend and impressions | 🟡 Modeled from creative counts × run-days × CPM priors | Panel improves this |
| PC and console (Steam) | ✅ Steam Web API, store and review data. Review-count→owners model | — |
| Web traffic | 🟡 Tranco, CrUX, Cloudflare Radar ranks, Common Crawl links | Panel or extension for paths |
| Gen-AI brand mentions | ✅ Query LLM APIs with prompt panels and log citations (your own measurement) | — |

The full plan is in `REACT_IMPLEMENTATION_PLAN.md`, `DATABASE_SCHEMA.md` and `ESTIMATION_MODELS.md`.

---

## 4. Document index

| File | Contents |
|---|---|
| `COMPLETE_FEATURE_MAP.md` | Every feature with URL, filters, metrics, charts, backend, build method, difficulty and infrastructure |
| `WEBSITE_ARCHITECTURE.md` | Both stacks, hosting, caching, auth, third parties, route structure |
| `DASHBOARD_PAGES.md` | Page-by-page inventory of the app (~200 routes) |
| `API_AND_DATA_ANALYSIS.md` | Observed endpoints (98 API paths), parameters, pagination, inferred schemas |
| `DATA_SOURCE_ALTERNATIVES.md` | Independent and legal data sources for every dataset |
| `DATABASE_SCHEMA.md` | PostgreSQL DDL for Eshvyn Intelligence |
| `ESTIMATION_MODELS.md` | Statistical and ML models for downloads, revenue, DAU/MAU, keywords, ad spend, Steam |
| `REACT_IMPLEMENTATION_PLAN.md` | React + TS + Tailwind + shadcn + ECharts + FastAPI blueprint |
| `FEATURE_MATRIX.json` | Machine-readable feature matrix |
| `REA_FINDINGS.md` | REA tool log, evidence index, limitations |
| `screenshots/` | 6 screenshots of public pages |
| `evidence/` | Raw REA captures, page JSON, manifests, request lists |

## 5. Legal and ethical guardrails for the build
- Use **original** branding, UI, copy and code. Don't reuse Sensor Tower names, taxonomy labels or visual design.
- Only collect data under each source's terms. Prefer official APIs and licensed feeds. Respect robots.txt and rate limits.
- Any panel needs **informed opt-in consent**, a clear value exchange, on-device de-identification, and GDPR/CCPA compliance. Get legal review before launch.
- Never present modeled estimates as actual figures. Publish your methodology and error bands.
