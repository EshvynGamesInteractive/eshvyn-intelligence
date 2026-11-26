# Complete Feature Map

Generated from the same source as `FEATURE_MATRIX.json`. **Evidence status:** `verified-observed` = seen in a browser or REA capture. `verified-route` = the route or API string exists in the public JS bundles, but the page is gated and wasn't opened. `hypothesis` = inferred.
All app URLs are relative to `https://app.sensortower.com` unless written in full. Difficulty runs from 1 (trivial) to 5 (needs a proprietary panel or a large crawler fleet).

## Summary table

| # | Feature | Module | Access | Difficulty | Evidence |
|---|---|---|---|---|---|
| 1 | [Top Charts](#top_charts) | App Performance Insights (Store Intelligence) | Public (logged-out, partial) | 2 | verified-observed |
| 2 | [7-Day Trending Apps](#trending) | App Performance Insights | Public (logged-out, partial) | 1 | verified-observed |
| 3 | [App Overview](#app_overview) | App Performance Insights | Public (logged-out, partial) / full when gated | 2 | verified-observed |
| 4 | [Downloads](#downloads) | App Performance Insights (Download Estimates) | Gated (login + entitlement) | 4 | verified-route |
| 5 | [Revenue](#revenue) | App Performance Insights (Revenue Estimates) | Gated (login + entitlement) | 4 | verified-route |
| 6 | [Units & Revenue / Sales Metrics](#units_revenue_overview) | App Performance Insights | Gated (login + entitlement) | 2 | verified-route |
| 7 | [Category Rankings (history)](#category_rankings) | App Performance Insights | Gated (login + entitlement) (1-week public preview) | 1 | verified-observed |
| 8 | [Active Users (DAU/WAU/MAU)](#active_users) | Usage Intelligence | Gated (login + entitlement) | 5 | verified-route |
| 9 | [Retention](#retention) | Usage Intelligence | Gated (login + entitlement) | 5 | verified-route |
| 10 | [Time Spent / Session Count / Session Duration](#engagement) | Usage Intelligence | Gated (login + entitlement) | 5 | verified-route |
| 11 | [App Overlap / Cohort Overlap](#app_overlap) | Usage Intelligence | Gated (login + entitlement) | 5 | verified-route |
| 12 | [Demographics](#demographics) | Usage / Audience Intelligence | Gated (login + entitlement) | 5 | verified-route |
| 13 | [Install Base Penetration](#install_base) | Usage Intelligence | Gated (login + entitlement) | 5 | verified-route |
| 14 | [Metro Insights](#metro) | Usage Intelligence | Gated (login + entitlement) | 5 | verified-route |
| 15 | [Download Channels / Organic UA](#download_channels) | App Performance Insights | Gated (login + entitlement) | 4 | verified-route |
| 16 | [IAP Insights](#iap_insights) | App Performance Insights | Gated (login + entitlement) | 2 | verified-route |
| 17 | [Web-store (D2C) Revenue](#webstore_revenue) | App Performance Insights | Gated (login + entitlement) | 5 | verified-route |
| 18 | [Ad Monetization](#ad_monetization) | App Advertising Insights | Gated (login + entitlement) | 3 | verified-route |
| 19 | [SDK Analysis / Top SDKs](#sdk_analysis) | App Performance Insights | Gated (login + entitlement) | 3 | verified-route |
| 20 | [Firebase Metrics](#firebase_metrics) | App Performance Insights | Gated (login + entitlement) | 3 | hypothesis |
| 21 | [Compare Apps](#compare) | Competitive Analysis | Gated (login + entitlement) | 2 | verified-route |
| 22 | [Ratings & Reviews](#ratings_reviews) | Store Marketing | Gated (login + entitlement) (summary public) | 2 | verified-route |
| 23 | [Update Timeline & Annotations](#update_timeline) | App Performance Insights | Gated (login + entitlement) | 2 | verified-route |
| 24 | [Featured (Today/Apps/Games)](#featured) | Store Marketing | Gated (login + entitlement) | 3 | verified-route |
| 25 | [Publisher Overview](#publisher) | Publisher Intelligence | Public (logged-out, partial) / full when gated | 2 | verified-observed |
| 26 | [Top Publishers / Publisher Breakdown](#top_publishers) | Publisher Intelligence | Gated (login + entitlement) | 3 | verified-route |
| 27 | [Market Size](#market_size) | Market Intelligence | Gated (login + entitlement) | 3 | verified-route |
| 28 | [Top Apps (Market Analysis)](#top_apps) | Market Intelligence | Gated (login + entitlement) | 3 | verified-route |
| 29 | [Game IQ Explorer](#iq_explorer) | Game Intelligence (mobile) | Gated (login + entitlement) | 3 | verified-route |
| 30 | [Live Ops (Playliner)](#live_ops) | Game Intelligence (mobile) | Gated (login + entitlement) | 4 | verified-route |
| 31 | [Video Game Insights (PC/Console)](#vgi) | Game Intelligence (PC/console) | Gated (login + entitlement) | 3 | verified-route |
| 32 | [App Advertising: Network Analysis & Impression Share](#ad_intel_network) | Advertising Intelligence | Gated (login + entitlement) | 5 | verified-route |
| 33 | [Creative Gallery / Ad Creative Library](#creative_gallery) | Advertising Intelligence | Gated (login + entitlement) | 4 | verified-route |
| 34 | [Top Advertisers](#top_advertisers) | Advertising Intelligence | Gated (login + entitlement) | 4 | verified-route |
| 35 | [ASO: Keyword Management / Rank Tracking](#aso_keywords) | ASO Intelligence | Gated (login + entitlement) | 3 | verified-route |
| 36 | [ASO: Keyword Ideas / Research](#aso_ideas) | Keyword Research | Gated (login + entitlement) | 3 | verified-route |
| 37 | [ASO: Competitor Analysis](#aso_competitors) | ASO Intelligence | Gated (login + entitlement) | 2 | verified-route |
| 38 | [Paid Search (Apple Search Ads) Intelligence](#paid_search) | ASO Intelligence | Gated (login + entitlement) | 3 | verified-route |
| 39 | [Pathmatics Digital Advertising](#pathmatics) | Pathmatics | Gated (login + entitlement) | 5 | verified-route |
| 40 | [Retail Media Insights](#retail_media) | Retail Media Intelligence | Gated (login + entitlement) | 5 | verified-route |
| 41 | [Audience Insights](#audience) | Audience Intelligence | Gated (login + entitlement) | 5 | verified-route |
| 42 | [Web Insights](#web_insights) | Web Intelligence | Gated (login + entitlement) | 5 | verified-route |
| 43 | [Gen-AI: Brand Mentions, Citations, LLM Market Share](#gen_ai) | Web Intelligence (additional) | Gated (login + entitlement) | 3 | verified-route |
| 44 | [Sense AI Assistant](#sense_ai) | Platform (additional) | Gated (login + entitlement) | 3 | verified-route |
| 45 | [Dashboards / Saved Reports / Data Studio](#dashboards) | Reports | Gated (login + entitlement) | 3 | verified-route |
| 46 | [CSV Builder / Custom CSV](#csv_builder) | Reports | Gated (login + entitlement) | 2 | verified-route |
| 47 | [Pathmatics Report Builder](#report_builder) | Reports | Gated (login + entitlement) | 3 | verified-route |
| 48 | [Alerts (email/Slack)](#alerts) | Alerts | Gated (login + entitlement) | 2 | verified-route |
| 49 | [Watchlists / My Apps / Tags / Custom Fields / Entity Groups](#watchlists) | Watchlists | Gated (login + entitlement) | 1 | verified-route |
| 50 | [Connect: API, Scheduled Data Feed, Snowflake, Salesforce, MCP](#connect_api) | Connect | Gated (login + entitlement) | 3 | verified-route |
| 51 | [Account, Org, Billing, Security, Data Credits](#account) | Platform | Gated (login + entitlement) | 2 | verified-route |
| 52 | [Global Search / Advanced Search](#search) | Platform | Public (logged-out, partial) (autocomplete) / Gated (login + entitlement) | 2 | verified-route |
| 53 | [Browser Extension (Web Insights in browser)](#chrome_ext) | Web Intelligence (additional) | Public (logged-out, partial) | 3 | verified-observed |

## <a id="top_charts"></a>Top Charts

- **Module:** App Performance Insights (Store Intelligence)
- **Page URL:** `app.sensortower.com/top-charts`
- **Access:** Public (logged-out, partial)
- **Purpose:** Daily ranked lists of Free / Paid / Grossing apps per store, country, category, device.
- **UI components:** store toggle, date picker, country select w/ flags, category select, IAP filter, device select, 3-column ranked card list, pagination (offset/limit)
- **Filters:** store (iOS/Google Play/unified), date (single day), country, category, in-app purchases (All/Yes/No), device (iPhone/iPad/Android)
- **Input parameters:** `os`, `device`, `country`, `category`, `date`, `offset`, `limit`
- **Output metrics:** rank, app name, publisher, rating, rating count, price, IAP flag, rank change
- **Chart types:** ranked card list
- **Required data:** daily chart snapshots per store×country×category×device×chart
- **Backend requirements:** chart collector (hourly/daily), rank_snapshots table partitioned by date, Redis cache by query string
- **Independent implementation:** iOS: Apple RSS/Marketing Tools generator feeds (top free/paid per country/genre) + iTunes Lookup for metadata; Google Play: licensed data provider or ToS-compliant collector. Store hourly snapshots.
- **Difficulty:** 2/5
- **Infrastructure estimate:** 1 collector worker, ~155 countries × ~60 categories × 3 charts × 2 stores ≈ 56k lists/day; Postgres partitioned (~5 GB/yr compressed)
- **Evidence:** evidence/topcharts_requests.tsv (GET /api/ios/category_rankings), screenshots/02_app_top_charts_public.png (verified-observed)

## <a id="trending"></a>7-Day Trending Apps

- **Module:** App Performance Insights
- **Page URL:** `app.sensortower.com/?app_tab=trending`
- **Access:** Public (logged-out, partial)
- **Purpose:** Logged-out homepage showing apps with biggest 7-day rank gains.
- **UI components:** rank-delta list (↑N), app detail side panel, 7-day low/high rank
- **Filters:** category, store (iOS/Google Play/unified), country
- **Input parameters:** `app_tab`, `category`, `app_id`
- **Output metrics:** rank change (7d), 7d low, 7d high
- **Chart types:** list, mini rank card
- **Required data:** rank history
- **Backend requirements:** window function over rank history
- **Independent implementation:** Compute rank deltas from own rank_snapshots.
- **Difficulty:** 1/5
- **Infrastructure estimate:** trivial on top of top_charts
- **Evidence:** screenshots/06_app_home_logged_out.jpg; get_page_text (verified-observed)

## <a id="app_overview"></a>App Overview

- **Module:** App Performance Insights
- **Page URL:** `app.sensortower.com/overview/:app_id`
- **Access:** Public (logged-out, partial) / full when gated
- **Purpose:** Single-app profile: metadata, downloads/revenue (bucketed when logged out), RPD, DAU, time spent, sessions, category rank, personas, release details, description.
- **UI components:** header w/ icon & IDs, country select, KPI tiles (blurred when not entitled), tabs: About, Category Rankings, Organic UA, Ratings & Reviews, release details table, auto-generated summary paragraph
- **Filters:** country
- **Input parameters:** `app_id`, `country`
- **Output metrics:** downloads (last month, WW), revenue (last month, WW), RPD, avg DAU, time spent, session count, category rank, top personas, top countries, publisher country, release dates, min OS, file size, languages, content rating, ad activity flag
- **Chart types:** KPI tiles, sparkline/rank chart
- **Required data:** app metadata, estimates, usage, rank history
- **Backend requirements:** app entity service, estimate store, entitlement middleware (bucketed values for anonymous)
- **Independent implementation:** iTunes Lookup / Play metadata + own estimates; bucket values for free tier.
- **Difficulty:** 2/5
- **Infrastructure estimate:** API + cache
- **Evidence:** screenshots/03_app_overview_public.jpg (verified-observed)

## <a id="downloads"></a>Downloads

- **Module:** App Performance Insights (Download Estimates)
- **Page URL:** `/app-analysis/downloads`
- **Access:** Gated (login + entitlement)
- **Purpose:** Daily/weekly/monthly download estimates per app & country.
- **UI components:** entity picker (multi-app), date range, granularity, country multi-select, line/stacked charts, data grid, CSV export
- **Filters:** store (iOS/Google Play/unified), country, date range, granularity (day/week/month/quarter), device (iPhone/iPad/Android)
- **Input parameters:** `app_ids[]`, `countries[]`, `start_date`, `end_date`, `date_granularity`, `device`
- **Output metrics:** downloads, share %, growth %
- **Chart types:** line, stacked area, bar, table
- **Required data:** download estimates time series
- **Backend requirements:** estimates fact table (app×country×day), aggregations, export service
- **Independent implementation:** Rank→downloads power-law model calibrated with opted-in developer ground truth (see ESTIMATION_MODELS.md §1).
- **Difficulty:** 4/5
- **Infrastructure estimate:** model training (weekly) + daily inference ~2M app-country-days
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="revenue"></a>Revenue

- **Module:** App Performance Insights (Revenue Estimates)
- **Page URL:** `/app-analysis/revenue`
- **Access:** Gated (login + entitlement)
- **Purpose:** Net/gross IAP revenue estimates.
- **UI components:** same as downloads, currency/net-gross toggle
- **Filters:** store (iOS/Google Play/unified), country, date range, granularity
- **Input parameters:** `app_ids[]`, `countries[]`, `start_date`, `end_date`
- **Output metrics:** revenue (USD), RPD, ARPDAU (derived)
- **Chart types:** line, bar, table
- **Required data:** revenue estimates
- **Backend requirements:** same as downloads
- **Independent implementation:** Grossing-rank→revenue model + price-tier priors + calibration (§2).
- **Difficulty:** 4/5
- **Infrastructure estimate:** same pipeline
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="units_revenue_overview"></a>Units & Revenue / Sales Metrics

- **Module:** App Performance Insights
- **Page URL:** `/units-and-revenue, /sales-metrics`
- **Access:** Gated (login + entitlement)
- **Purpose:** Combined downloads+revenue summaries.
- **UI components:** KPI tiles, charts
- **Filters:** store (iOS/Google Play/unified), country, date range
- **Input parameters:** `entity`, `dates`
- **Output metrics:** units, revenue
- **Chart types:** line, bar
- **Required data:** estimates
- **Backend requirements:** aggregation API
- **Independent implementation:** Derived from estimate tables.
- **Difficulty:** 2/5
- **Infrastructure estimate:** API
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="category_rankings"></a>Category Rankings (history)

- **Module:** App Performance Insights
- **Page URL:** `/app-analysis/category-rankings`
- **Access:** Gated (login + entitlement) (1-week public preview)
- **Purpose:** Historical rank chart per app/category/chart type.
- **UI components:** rank line chart (inverted y), chart_type tabs
- **Filters:** store (iOS/Google Play/unified), country, category, device (iPhone/iPad/Android), date range, chart_type (free/paid/grossing)
- **Input parameters:** `app_id`, `category`, `country`, `device`, `start_date`, `end_date`, `os`, `chart_type`
- **Output metrics:** rank by day/hour
- **Chart types:** inverted line
- **Required data:** rank snapshots
- **Backend requirements:** rank history query
- **Independent implementation:** Own rank snapshots.
- **Difficulty:** 1/5
- **Infrastructure estimate:** see top_charts
- **Evidence:** browser link on trending page (verified-observed)

## <a id="active_users"></a>Active Users (DAU/WAU/MAU)

- **Module:** Usage Intelligence
- **Page URL:** `/app-analysis/active-users, /dau-and-mau, /usage-intel/legacy-active-users`
- **Access:** Gated (login + entitlement)
- **Purpose:** Estimated active users and stickiness.
- **UI components:** metric toggle DAU/WAU/MAU, line chart, comparison
- **Filters:** country, date range, device (iPhone/iPad/Android), granularity
- **Input parameters:** `app_ids[]`, `countries[]`, `dates`
- **Output metrics:** DAU, WAU, MAU, DAU/MAU
- **Chart types:** line, bar
- **Required data:** panel usage events
- **Backend requirements:** panel ingestion, weighting, projection
- **Independent implementation:** Requires consented panel; otherwise downloads-retention model (§3).
- **Difficulty:** 5/5
- **Infrastructure estimate:** panel infra (event ingest ~10k ev/s), Spark/DuckDB batch
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="retention"></a>Retention

- **Module:** Usage Intelligence
- **Page URL:** `/app-analysis/retention, /usage-intel/retention, /consumer-intel/retention`
- **Access:** Gated (login + entitlement)
- **Purpose:** D1–D90 / week-over-week retention curves & cohorts.
- **UI components:** cohort heatmap, retention curve
- **Filters:** country, date range, cohort period
- **Input parameters:** `app_ids[]`, `cohort_start`, `cohort_end`
- **Output metrics:** Dn retention %, churn
- **Chart types:** line, heatmap
- **Required data:** panel user-level installs + sessions
- **Backend requirements:** cohort engine
- **Independent implementation:** Panel or partner SDK data.
- **Difficulty:** 5/5
- **Infrastructure estimate:** panel
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="engagement"></a>Time Spent / Session Count / Session Duration

- **Module:** Usage Intelligence
- **Page URL:** `/app-analysis/time-spent, /app-analysis/session-count, /usage-intel/{time-spent,session-count,session-duration,total-*}`
- **Access:** Gated (login + entitlement)
- **Purpose:** Engagement depth, hourly/daily usage patterns.
- **UI components:** line/bar, hour-of-day heatmap
- **Filters:** country, date range, device (iPhone/iPad/Android)
- **Input parameters:** `app_ids[]`, `dates`
- **Output metrics:** avg time per user, sessions per user, session length, total time
- **Chart types:** line, bar, heatmap
- **Required data:** panel sessions
- **Backend requirements:** panel aggregation
- **Independent implementation:** Panel only.
- **Difficulty:** 5/5
- **Infrastructure estimate:** panel
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="app_overlap"></a>App Overlap / Cohort Overlap

- **Module:** Usage Intelligence
- **Page URL:** `/app-analysis/app-overlap, /usage-intel/app-overlap, /consumer-intel/cohort-overlap`
- **Access:** Gated (login + entitlement)
- **Purpose:** Cross-app usage affinity.
- **UI components:** overlap table, Venn/bar
- **Filters:** country, date range
- **Input parameters:** `app_id`
- **Output metrics:** overlap %, affinity index
- **Chart types:** bar, table, venn
- **Required data:** panel app co-usage
- **Backend requirements:** co-occurrence matrices
- **Independent implementation:** Panel only; index = P(B|A)/P(B).
- **Difficulty:** 5/5
- **Infrastructure estimate:** panel
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="demographics"></a>Demographics

- **Module:** Usage / Audience Intelligence
- **Page URL:** `/app-analysis/demographics, /usage-intel/demographics, /audience-insights/demographics`
- **Access:** Gated (login + entitlement)
- **Purpose:** Age/gender split of app users.
- **UI components:** bar/pie
- **Filters:** country, date range
- **Input parameters:** `app_id`
- **Output metrics:** age buckets, gender %
- **Chart types:** bar, donut
- **Required data:** panel self-reported demographics
- **Backend requirements:** weighting/raking
- **Independent implementation:** Panel with consented demographics; raking to census.
- **Difficulty:** 5/5
- **Infrastructure estimate:** panel
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="install_base"></a>Install Base Penetration

- **Module:** Usage Intelligence
- **Page URL:** `/app-analysis/install-base-penetration`
- **Access:** Gated (login + entitlement)
- **Purpose:** % of devices with app installed.
- **UI components:** line
- **Filters:** country, date range
- **Input parameters:** `app_id`
- **Output metrics:** penetration %
- **Chart types:** line
- **Required data:** panel installed-apps lists
- **Backend requirements:** projection
- **Independent implementation:** Panel only.
- **Difficulty:** 5/5
- **Infrastructure estimate:** panel
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="metro"></a>Metro Insights

- **Module:** Usage Intelligence
- **Page URL:** `/app-analysis/metro-insights`
- **Access:** Gated (login + entitlement)
- **Purpose:** Usage by metro area (US DMAs).
- **UI components:** choropleth/table
- **Filters:** metro, date range
- **Input parameters:** `app_id`
- **Output metrics:** users by metro
- **Chart types:** map, table
- **Required data:** panel geo
- **Backend requirements:** geo aggregation w/ k-anonymity
- **Independent implementation:** Panel only.
- **Difficulty:** 5/5
- **Infrastructure estimate:** panel
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="download_channels"></a>Download Channels / Organic UA

- **Module:** App Performance Insights
- **Page URL:** `/app-analysis/download-channels; overview tab 'Organic User Acquisition'`
- **Access:** Gated (login + entitlement)
- **Purpose:** Split downloads into organic search, browse, paid, referral.
- **UI components:** stacked bar
- **Filters:** country, date range
- **Input parameters:** `app_id`
- **Output metrics:** % organic search, % paid, % browse
- **Chart types:** stacked area
- **Required data:** keyword ranks × popularity, ad activity, featured
- **Backend requirements:** attribution model
- **Independent implementation:** Model: organic search share = Σ keyword traffic×CTR(rank); paid from ad-intel; remainder browse.
- **Difficulty:** 4/5
- **Infrastructure estimate:** batch
- **Evidence:** app_all_paths.txt; overview tabs (verified-route)

## <a id="iap_insights"></a>IAP Insights

- **Module:** App Performance Insights
- **Page URL:** `/app-analysis/iap-insights`
- **Access:** Gated (login + entitlement)
- **Purpose:** In-app purchase SKU catalog & price points.
- **UI components:** table
- **Filters:** country
- **Input parameters:** `app_id`
- **Output metrics:** IAP names, prices, rank of SKU
- **Chart types:** table
- **Required data:** store listing IAP lists
- **Backend requirements:** metadata crawler
- **Independent implementation:** App Store product page 'Top In-App Purchases' via lookup/listing data.
- **Difficulty:** 2/5
- **Infrastructure estimate:** crawler
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="webstore_revenue"></a>Web-store (D2C) Revenue

- **Module:** App Performance Insights
- **Page URL:** `/app-analysis/web-store-revenue`
- **Access:** Gated (login + entitlement)
- **Purpose:** Revenue from off-store web shops (post-DMA/Epic ruling).
- **UI components:** line
- **Filters:** country, date range
- **Input parameters:** `app_id`
- **Output metrics:** web revenue
- **Chart types:** line
- **Required data:** panel purchase receipts / partner data
- **Backend requirements:** model
- **Independent implementation:** Hard; partner data or panel e-receipts.
- **Difficulty:** 5/5
- **Infrastructure estimate:** panel
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="ad_monetization"></a>Ad Monetization

- **Module:** App Advertising Insights
- **Page URL:** `/app-analysis/ad-monetization`
- **Access:** Gated (login + entitlement)
- **Purpose:** Which ad networks an app monetizes with; est. ad revenue.
- **UI components:** network table
- **Filters:** country, date range
- **Input parameters:** `app_id`
- **Output metrics:** networks present, impression share as publisher
- **Chart types:** bar, table
- **Required data:** SDK detection + panel ad observations
- **Backend requirements:** SDK scanner
- **Independent implementation:** Static SDK detection from APKs + app-ads.txt.
- **Difficulty:** 3/5
- **Infrastructure estimate:** APK fetch + scanner
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="sdk_analysis"></a>SDK Analysis / Top SDKs

- **Module:** App Performance Insights
- **Page URL:** `/app-analysis/sdk-analysis, /market-analysis/top-sdks, /sdk/:id`
- **Access:** Gated (login + entitlement)
- **Purpose:** SDKs installed in apps; adoption trends.
- **UI components:** SDK list, adoption chart
- **Filters:** store (iOS/Google Play/unified), category, date range
- **Input parameters:** `app_id or sdk_id`
- **Output metrics:** SDKs, install/uninstall dates, market share
- **Chart types:** line, table
- **Required data:** binary/APK analysis
- **Backend requirements:** APK/IPA scanner, SDK signature DB
- **Independent implementation:** Decompile public APKs (where ToS permits) and match class-prefix signatures; app-ads.txt; privacy manifests.
- **Difficulty:** 3/5
- **Infrastructure estimate:** scanner workers, object storage for APKs
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="firebase_metrics"></a>Firebase Metrics

- **Module:** App Performance Insights
- **Page URL:** `/firebase-metrics`
- **Access:** Gated (login + entitlement)
- **Purpose:** (Inferred) Connected first-party Firebase metrics.
- **UI components:** charts
- **Filters:** date range
- **Input parameters:** `app_id`
- **Output metrics:** first-party metrics
- **Chart types:** line
- **Required data:** customer OAuth to Firebase/GA4
- **Backend requirements:** OAuth connector
- **Independent implementation:** GA4/Firebase Data API connector for own apps.
- **Difficulty:** 3/5
- **Infrastructure estimate:** connector
- **Evidence:** app_all_paths.txt (hypothesis)

## <a id="compare"></a>Compare Apps

- **Module:** Competitive Analysis
- **Page URL:** `/app-analysis/compare`
- **Access:** Gated (login + entitlement)
- **Purpose:** Side-by-side comparison of apps across metrics.
- **UI components:** multi-entity picker, metric selector, grid + charts
- **Filters:** store (iOS/Google Play/unified), country, date range
- **Input parameters:** `app_ids[]`, `metrics[]`
- **Output metrics:** all app metrics
- **Chart types:** multi-line, bar, table
- **Required data:** all estimates
- **Backend requirements:** aggregation API
- **Independent implementation:** Compose from metric APIs.
- **Difficulty:** 2/5
- **Infrastructure estimate:** API
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="ratings_reviews"></a>Ratings & Reviews

- **Module:** Store Marketing
- **Page URL:** `/store-marketing/reviews, /store-marketing/ratings, /ratings-and-reviews`
- **Access:** Gated (login + entitlement) (summary public)
- **Purpose:** Review feed, rating histogram, sentiment, tagging.
- **UI components:** review list, rating histogram, sentiment chart, filters by star/version/keyword
- **Filters:** country, stars, version, language, date range
- **Input parameters:** `app_id`
- **Output metrics:** avg rating, rating count, review text, sentiment
- **Chart types:** histogram, line, table
- **Required data:** store reviews
- **Backend requirements:** review collector + NLP
- **Independent implementation:** App Store customer-reviews RSS (JSON) per country; Play via licensed provider; sentiment with a small transformer/LLM.
- **Difficulty:** 2/5
- **Infrastructure estimate:** collector + NLP worker
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="update_timeline"></a>Update Timeline & Annotations

- **Module:** App Performance Insights
- **Page URL:** `/update-timeline, /api/insights/{timeline,official_annotations,custom_annotations}`
- **Access:** Gated (login + entitlement)
- **Purpose:** Version history, metadata changes, events overlaid on charts.
- **UI components:** timeline, chart annotations
- **Filters:** country, date range
- **Input parameters:** `app_id`
- **Output metrics:** versions, release notes, screenshot/title changes
- **Chart types:** timeline, annotated line
- **Required data:** metadata diffs
- **Backend requirements:** metadata snapshotter + diff
- **Independent implementation:** Daily metadata snapshots, diff fields.
- **Difficulty:** 2/5
- **Infrastructure estimate:** crawler
- **Evidence:** app_api_paths.txt (verified-route)

## <a id="featured"></a>Featured (Today/Apps/Games)

- **Module:** Store Marketing
- **Page URL:** `/featured/today, /featured/apps, /featured/games`
- **Access:** Gated (login + entitlement)
- **Purpose:** Store editorial featuring history.
- **UI components:** calendar, list
- **Filters:** country, date range
- **Input parameters:** `country`, `date`
- **Output metrics:** featured placements
- **Chart types:** calendar, table
- **Required data:** Today tab & editorial collections
- **Backend requirements:** collector
- **Independent implementation:** Collect App Store editorial/Today stories per country.
- **Difficulty:** 3/5
- **Infrastructure estimate:** collector
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="publisher"></a>Publisher Overview

- **Module:** Publisher Intelligence
- **Page URL:** `/publisher/{ios,android,unified}/:id`
- **Access:** Public (logged-out, partial) / full when gated
- **Purpose:** Publisher portfolio with downloads per app, top categories, top countries.
- **UI components:** header KPIs, data grid (page/page_size), most downloaded app
- **Filters:** country, page, page_size
- **Input parameters:** `publisher_id`, `page`, `page_size`
- **Output metrics:** total apps (active/inactive), downloads (last month), per-app downloads, price, release date, last update
- **Chart types:** table, KPI tiles
- **Required data:** publisher→apps mapping, estimates
- **Backend requirements:** publisher entity, unified mapping
- **Independent implementation:** iTunes Lookup by artistId; Play developer page; unify publishers across stores via name/website/domain matching.
- **Difficulty:** 2/5
- **Infrastructure estimate:** API
- **Evidence:** screenshots/05_publisher_overview_public.jpg (verified-observed)

## <a id="top_publishers"></a>Top Publishers / Publisher Breakdown

- **Module:** Publisher Intelligence
- **Page URL:** `/store-intel/top-publishers, /store-intel/publisher-breakdown, /api/company_tree`
- **Access:** Gated (login + entitlement)
- **Purpose:** Rank publishers by downloads/revenue; parent-company roll-ups.
- **UI components:** ranked grid, company tree
- **Filters:** store (iOS/Google Play/unified), country, category, date range
- **Input parameters:** `filters`
- **Output metrics:** publisher downloads/revenue, share
- **Chart types:** table, treemap
- **Required data:** estimates + company hierarchy
- **Backend requirements:** company tree (parent/subsidiary)
- **Independent implementation:** Wikidata/OpenCorporates/GLEIF for corporate hierarchy.
- **Difficulty:** 3/5
- **Infrastructure estimate:** API
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="market_size"></a>Market Size

- **Module:** Market Intelligence
- **Page URL:** `/market-analysis/market-size, /api/alerts/estimate_app_market_size`
- **Access:** Gated (login + entitlement)
- **Purpose:** Category/country totals over time.
- **UI components:** stacked area, table
- **Filters:** store (iOS/Google Play/unified), country, category, date range, granularity
- **Input parameters:** `filters`
- **Output metrics:** total downloads, total revenue, growth
- **Chart types:** stacked area, bar
- **Required data:** estimates
- **Backend requirements:** OLAP rollups
- **Independent implementation:** Sum of app estimates + long-tail correction.
- **Difficulty:** 3/5
- **Infrastructure estimate:** ClickHouse/Timescale rollups
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="top_apps"></a>Top Apps (Market Analysis)

- **Module:** Market Intelligence
- **Page URL:** `/market-analysis/top-apps`
- **Access:** Gated (login + entitlement)
- **Purpose:** Rank apps by estimated downloads/revenue/DAU over any period.
- **UI components:** advanced filter panel, data grid premium, CSV
- **Filters:** store (iOS/Google Play/unified), country, category, date range, metric, Game IQ facets, custom fields
- **Input parameters:** `filters`
- **Output metrics:** downloads, revenue, growth, DAU
- **Chart types:** table, bar
- **Required data:** estimates
- **Backend requirements:** filtered aggregation
- **Independent implementation:** Own estimates.
- **Difficulty:** 3/5
- **Infrastructure estimate:** OLAP
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="iq_explorer"></a>Game IQ Explorer

- **Module:** Game Intelligence (mobile)
- **Page URL:** `/market-analysis/iq-explorer, /api/game_taxonomy/{stats,ip_media_type_hierarchy}, /docs/taxonomy`
- **Access:** Gated (login + entitlement)
- **Purpose:** Analyze mobile games by sub-genre, theme, art style, monetization, meta features, IP.
- **UI components:** faceted taxonomy tree, treemap, table
- **Filters:** genre, sub-genre (70+), theme, art style, monetization, IP/media type, country, date range
- **Input parameters:** `taxonomy filters`
- **Output metrics:** downloads, revenue by taxonomy node
- **Chart types:** treemap, stacked bar, table
- **Required data:** game taxonomy labels
- **Backend requirements:** taxonomy store + labeling workflow
- **Independent implementation:** LLM-assisted tagging from store text+screenshots with human QA; original taxonomy.
- **Difficulty:** 3/5
- **Infrastructure estimate:** labeling tool, GPU/LLM API
- **Evidence:** pages/product_mobile-app_game-iq.txt; app_api_paths.txt (verified-route)

## <a id="live_ops"></a>Live Ops (Playliner)

- **Module:** Game Intelligence (mobile)
- **Page URL:** `/playliner/beta/{articles,calendar}`
- **Access:** Gated (login + entitlement)
- **Purpose:** Event calendar & deconstruction articles for 400+ top games.
- **UI components:** calendar, article library, screenshot gallery
- **Filters:** game, event type, date range
- **Input parameters:** `game_id`
- **Output metrics:** events, offers, updates
- **Chart types:** calendar/timeline
- **Required data:** manual analyst capture
- **Backend requirements:** CMS for analyst content
- **Independent implementation:** Analyst team + in-game capture; CMS (e.g., Payload/Strapi).
- **Difficulty:** 4/5
- **Infrastructure estimate:** editorial team
- **Evidence:** pages/product_live-ops.txt (verified-route)

## <a id="vgi"></a>Video Game Insights (PC/Console)

- **Module:** Game Intelligence (PC/console)
- **Page URL:** `/vgi/beta/{top-games,games-database,game/:id,publishers-database,developers-database,compare,market-size,ratings-and-reviews}, /wishlists-and-followers, /player-insights, /player-overlap`
- **Access:** Gated (login + entitlement)
- **Purpose:** Steam/PlayStation/Xbox units, revenue, CCU/active players, wishlists, reviews, playtime.
- **UI components:** database grids, game page, compare, XLSX export
- **Filters:** platform, genre/sub-genre/tags, country, date range, price
- **Input parameters:** `filters`
- **Output metrics:** units sold, revenue (premium vs add-on), active players, wishlists/followers, reviews, playtime, demographics
- **Chart types:** line, bar, table
- **Required data:** Steam API, review counts, CCU, panel
- **Backend requirements:** separate service /vgi/api/v1, v4 OpenAPI docs
- **Independent implementation:** Steam Web API (app list, reviews, CCU via ISteamUserStats GetNumberOfCurrentPlayers), store prices; review→units Boxleiter-style model (§6). Console: limited; use store rank + trophies proxies.
- **Difficulty:** 3/5
- **Infrastructure estimate:** collector + model
- **Evidence:** app_all_paths.txt; pages/product-video-game-insights.txt (verified-route)

## <a id="ad_intel_network"></a>App Advertising: Network Analysis & Impression Share

- **Module:** Advertising Intelligence
- **Page URL:** `/app-analysis/impression-share, /api/ads/ad_platforms/timeseries`
- **Access:** Gated (login + entitlement)
- **Purpose:** Share of voice by ad network/DSP for mobile advertisers.
- **UI components:** SOV stacked chart, network table
- **Filters:** store (iOS/Google Play/unified), country, network, date range
- **Input parameters:** `app_id or category`
- **Output metrics:** impression share %, SOV, active networks
- **Chart types:** stacked area, bar
- **Required data:** observed ad impressions (panel)
- **Backend requirements:** impression attribution pipeline
- **Independent implementation:** Hard without panel; partial via public ad libraries (Meta/TikTok/Google).
- **Difficulty:** 5/5
- **Infrastructure estimate:** panel/ad-capture
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="creative_gallery"></a>Creative Gallery / Ad Creative Library

- **Module:** Advertising Intelligence
- **Page URL:** `/app-analysis/creative-gallery(/creative-analysis), /ad-intel/advertisers/gallery, /market-analysis/top-creatives, /api/creatives/facets`
- **Access:** Gated (login + entitlement)
- **Purpose:** Browse ad creatives (video/image/playable) with first/last seen, networks, share.
- **UI components:** masonry gallery, video player, facet sidebar, creative detail drawer
- **Filters:** network, format, country, advertiser, date range, language, theme
- **Input parameters:** `facets`
- **Output metrics:** creative, first seen, last seen, impression share, networks
- **Chart types:** gallery, timeline
- **Required data:** captured creatives
- **Backend requirements:** object storage + CDN, perceptual hashing, facet search
- **Independent implementation:** Meta Ad Library API, Google Ads Transparency Center, TikTok Commercial Content Library, LinkedIn Ad Library; dedupe with pHash; tag with vision LLM.
- **Difficulty:** 4/5
- **Infrastructure estimate:** S3 + CDN (TBs of video), OpenSearch
- **Evidence:** app_api_paths.txt (verified-route)

## <a id="top_advertisers"></a>Top Advertisers

- **Module:** Advertising Intelligence
- **Page URL:** `/market-analysis/top-advertisers, /api/ads/top/games, /api/ads/timeseries/games`
- **Access:** Gated (login + entitlement)
- **Purpose:** Rank advertisers by SOV/impressions.
- **UI components:** ranked grid
- **Filters:** store (iOS/Google Play/unified), country, category, network, date range
- **Input parameters:** `filters`
- **Output metrics:** SOV, impressions, creatives count
- **Chart types:** table, bar
- **Required data:** ad observations
- **Backend requirements:** aggregation
- **Independent implementation:** Creative counts × run-days proxy until panel exists.
- **Difficulty:** 4/5
- **Infrastructure estimate:** batch
- **Evidence:** app_api_paths.txt (verified-route)

## <a id="aso_keywords"></a>ASO: Keyword Management / Rank Tracking

- **Module:** ASO Intelligence
- **Page URL:** `/store-marketing/aso/keyword-management, /store-marketing/aso/performance-tracking`
- **Access:** Gated (login + entitlement)
- **Purpose:** Track app keyword rankings & popularity per country.
- **UI components:** keyword grid, rank history chart, add-keyword dialog
- **Filters:** store (iOS/Google Play/unified), country, device (iPhone/iPad/Android), date range
- **Input parameters:** `app_id`, `keywords[]`
- **Output metrics:** rank, popularity/traffic, difficulty, # apps, est. downloads from keyword
- **Chart types:** line, table
- **Required data:** search result snapshots, popularity
- **Backend requirements:** search crawler (daily)
- **Independent implementation:** Daily search-result snapshots via store search endpoints within ToS; popularity from Apple Search Ads (own account).
- **Difficulty:** 3/5
- **Infrastructure estimate:** crawler (rate-limited)
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="aso_ideas"></a>ASO: Keyword Ideas / Research

- **Module:** Keyword Research
- **Page URL:** `/store-marketing/aso/keyword-ideas, /api/ios/keywords/translate_text`
- **Access:** Gated (login + entitlement)
- **Purpose:** Suggest keywords from competitors, autocomplete, translations.
- **UI components:** suggestion table, translate tool
- **Filters:** store (iOS/Google Play/unified), country
- **Input parameters:** `seed keyword or app`
- **Output metrics:** suggested keywords, popularity, difficulty
- **Chart types:** table
- **Required data:** autocomplete, competitor ranks
- **Backend requirements:** suggest service
- **Independent implementation:** Store autocomplete + competitor keyword ranks + embeddings similarity.
- **Difficulty:** 3/5
- **Infrastructure estimate:** API
- **Evidence:** app_api_paths.txt (verified-route)

## <a id="aso_competitors"></a>ASO: Competitor Analysis

- **Module:** ASO Intelligence
- **Page URL:** `/store-marketing/aso/competitor-analysis`
- **Access:** Gated (login + entitlement)
- **Purpose:** Keyword overlap/gap vs competitors.
- **UI components:** matrix table
- **Filters:** store (iOS/Google Play/unified), country
- **Input parameters:** `app_id`, `competitor_ids[]`
- **Output metrics:** shared keywords, gap
- **Chart types:** table, heatmap
- **Required data:** keyword ranks
- **Backend requirements:** set ops
- **Independent implementation:** From own rank snapshots.
- **Difficulty:** 2/5
- **Infrastructure estimate:** API
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="paid_search"></a>Paid Search (Apple Search Ads) Intelligence

- **Module:** ASO Intelligence
- **Page URL:** `/store-marketing/paid-search/keyword-research, /api/paid_search/{competitors,available_countries}`
- **Access:** Gated (login + entitlement)
- **Purpose:** Which apps bid on which keywords; share of ads.
- **UI components:** keyword table, competitor table
- **Filters:** country, keyword
- **Input parameters:** `keyword or app`
- **Output metrics:** ad share, bidders
- **Chart types:** bar, table
- **Required data:** observed search ads
- **Backend requirements:** search-ad capture
- **Independent implementation:** Observe sponsored result on search snapshots.
- **Difficulty:** 3/5
- **Infrastructure estimate:** crawler
- **Evidence:** app_api_paths.txt (verified-route)

## <a id="pathmatics"></a>Pathmatics Digital Advertising

- **Module:** Pathmatics
- **Page URL:** `/pathmatics/{overview,brand,category,publisher,top-advertisers,top-categories,compare/*,report-builder}`
- **Access:** Gated (login + entitlement)
- **Purpose:** Web/social/OTT ad spend, impressions, creatives across brands, categories, publishers.
- **UI components:** overview dashboards, brand page, creative grid, compare, report builder
- **Filters:** channel (social/display/video/OTT/RMN), platform, country, brand category, date range, device
- **Input parameters:** `brand_id/category/publisher`
- **Output metrics:** spend, impressions, SOV, creatives, placements, flighting
- **Chart types:** stacked area, bar, donut, table, gallery
- **Required data:** panel + crawlers + partnerships
- **Backend requirements:** /api/ads/* services
- **Independent implementation:** Public ad libraries for creatives; spend modeled with CPM priors × estimated impressions; crawlers for display placements where permitted.
- **Difficulty:** 5/5
- **Infrastructure estimate:** crawler fleet + model + TBs storage
- **Evidence:** app_all_paths.txt; pages/product_digital-advertising_pathmatics.txt (verified-route)

## <a id="retail_media"></a>Retail Media Insights

- **Module:** Retail Media Intelligence
- **Page URL:** `/pathmatics/retail-media-network(/creatives), /pathmatics/top-retail-media-advertisers, /api/ads/retail_media/top/{advertisers,brands}, /api/ads/categories/retail_media/stats`
- **Access:** Gated (login + entitlement)
- **Purpose:** Onsite/offsite retail media (Walmart, Target, Instacart…) SOV, top brands/advertisers.
- **UI components:** top lists, timeseries, creatives
- **Filters:** retailer/RMN, channel (onsite/offsite), category, date range
- **Input parameters:** `filters`
- **Output metrics:** impressions share, top brands, sponsored product counts
- **Chart types:** line, bar, table
- **Required data:** sponsored search result captures
- **Backend requirements:** RMN crawler
- **Independent implementation:** Capture sponsored listings on retailer search pages (ToS-permitting) for a fixed query panel.
- **Difficulty:** 5/5
- **Infrastructure estimate:** crawler + storage
- **Evidence:** app_api_paths.txt (verified-route)

## <a id="audience"></a>Audience Insights

- **Module:** Audience Intelligence
- **Page URL:** `/audience-insights/{overview,demographics,persona-overlap,top-apps,top-app-categories,top-advertisers,top-ad-categories,top-social-ad-channels}`
- **Access:** Gated (login + entitlement)
- **Purpose:** Who uses an app: personas, other apps used, ads seen, social channels.
- **UI components:** persona cards, overlap charts, top lists
- **Filters:** entity, country, date range, persona
- **Input parameters:** `entity_id`
- **Output metrics:** persona overlap, top apps, top advertisers seen, top social ad channels
- **Chart types:** bar, timeseries, table
- **Required data:** panel app usage + ad exposure
- **Backend requirements:** /api/audience/* averages & timeseries
- **Independent implementation:** Panel only.
- **Difficulty:** 5/5
- **Infrastructure estimate:** panel
- **Evidence:** app_api_paths.txt; pages/product_audiences_audience-insights.txt (verified-route)

## <a id="web_insights"></a>Web Insights

- **Module:** Web Intelligence
- **Page URL:** `/web-insights/{overview,top-websites,traffic-channels,traffic-flow,paths,paths-journey,top-paths,overlap,website-overlap,compare,seo/*,sense-ai}`
- **Access:** Gated (login + entitlement)
- **Purpose:** Website traffic, channels (paid/organic/referral/social/GenAI), paths, overlap with apps, SEO keywords.
- **UI components:** overview KPIs, sankey traffic flow, channel stacked area, path tables
- **Filters:** domain, country, device (desktop/mobile web), date range
- **Input parameters:** `domain`
- **Output metrics:** visits, unique visitors (deduped w/ app), duration, bounce, channel mix, referrers, keywords
- **Chart types:** line, stacked area, sankey, table
- **Required data:** panel browser/extension clickstream
- **Backend requirements:** /api/web_insights/*
- **Independent implementation:** Opt-in browser extension panel; public proxies: Tranco, CrUX, Cloudflare Radar.
- **Difficulty:** 5/5
- **Infrastructure estimate:** extension panel + clickstream pipeline
- **Evidence:** app_all_paths.txt; pages/product_website_web-insights.txt (verified-route)

## <a id="gen_ai"></a>Gen-AI: Brand Mentions, Citations, LLM Market Share

- **Module:** Web Intelligence (additional)
- **Page URL:** `/gen-ai/{brand-mentions,llm-market-share}, /web-insights/gen-ai/{citations,referral-traffic}, /api/gen_ai/*`
- **Access:** Gated (login + entitlement)
- **Purpose:** How LLMs cite/mention brands; AI referral traffic; LLM app/web share.
- **UI components:** mention trend, citation table
- **Filters:** brand, LLM, country, date range
- **Input parameters:** `brand`
- **Output metrics:** mention rate, citation share, AI referral visits
- **Chart types:** line, bar, table
- **Required data:** LLM prompt panels, referral clickstream
- **Backend requirements:** prompt runner + parser
- **Independent implementation:** Schedule a fixed prompt panel across LLM APIs; parse mentions/citations.
- **Difficulty:** 3/5
- **Infrastructure estimate:** LLM API budget
- **Evidence:** app_api_paths.txt (verified-route)

## <a id="sense_ai"></a>Sense AI Assistant

- **Module:** Platform (additional)
- **Page URL:** `/sense-ai, /api/chatbot/{assistant,sessions,insights,navigation,export,tool_result}`
- **Access:** Gated (login + entitlement)
- **Purpose:** Natural-language Q&A over datasets with tool calls and navigation.
- **UI components:** chat panel, tool result cards
- **Filters:** —
- **Input parameters:** `prompt`
- **Output metrics:** answers, charts, deep links
- **Chart types:** inline charts
- **Required data:** all datasets
- **Backend requirements:** LLM orchestration w/ tools
- **Independent implementation:** LLM w/ function-calling over own API.
- **Difficulty:** 3/5
- **Infrastructure estimate:** LLM API
- **Evidence:** app_api_paths.txt (verified-route)

## <a id="dashboards"></a>Dashboards / Saved Reports / Data Studio

- **Module:** Reports
- **Page URL:** `/dashboards, /workspace/saved-reports, /data-studio`
- **Access:** Gated (login + entitlement)
- **Purpose:** Custom dashboards of widgets; saved report views.
- **UI components:** widget grid, drag/drop, share
- **Filters:** per widget
- **Input parameters:** `dashboard config`
- **Output metrics:** any metric
- **Chart types:** all
- **Required data:** saved views
- **Backend requirements:** dashboards table JSON configs
- **Independent implementation:** react-grid-layout + saved query configs.
- **Difficulty:** 3/5
- **Infrastructure estimate:** API
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="csv_builder"></a>CSV Builder / Custom CSV

- **Module:** Reports
- **Page URL:** `/app-analysis/csv-builder(/new), /api/custom_csv, /api/apps/timeseries/csv_report`
- **Access:** Gated (login + entitlement)
- **Purpose:** Build bulk exports.
- **UI components:** wizard
- **Filters:** all
- **Input parameters:** `entities, metrics, dates`
- **Output metrics:** CSV/XLSX
- **Chart types:** —
- **Required data:** estimates
- **Backend requirements:** async export jobs
- **Independent implementation:** Celery/Arq jobs → S3 signed URL.
- **Difficulty:** 2/5
- **Infrastructure estimate:** workers + S3
- **Evidence:** app_api_paths.txt (verified-route)

## <a id="report_builder"></a>Pathmatics Report Builder

- **Module:** Reports
- **Page URL:** `/pathmatics/report-builder(/my-reports), /api/ads/reports/{templates,preview}`
- **Access:** Gated (login + entitlement)
- **Purpose:** Templated ad reports (PDF/CSV).
- **UI components:** template picker, preview
- **Filters:** template params
- **Input parameters:** `template_id`
- **Output metrics:** PDF/CSV
- **Chart types:** charts in PDF
- **Required data:** ad data
- **Backend requirements:** report renderer
- **Independent implementation:** Server-side render with Playwright→PDF.
- **Difficulty:** 3/5
- **Infrastructure estimate:** workers
- **Evidence:** app_api_paths.txt (verified-route)

## <a id="alerts"></a>Alerts (email/Slack)

- **Module:** Alerts
- **Page URL:** `/alerts/configurations(/new|/edit/:id), /alerts/notifications, /api/alerts/*`
- **Access:** Gated (login + entitlement)
- **Purpose:** Rule-based alerts on downloads spikes, rating drops, price changes, new releases.
- **UI components:** rule builder, notification inbox, Slack connect
- **Filters:** entity, metric, threshold, frequency
- **Input parameters:** `configuration JSON`
- **Output metrics:** notifications
- **Chart types:** —
- **Required data:** metric deltas
- **Backend requirements:** rule engine + scheduler + Slack/email senders
- **Independent implementation:** Cron rule evaluation after daily load; Slack webhook/OAuth.
- **Difficulty:** 2/5
- **Infrastructure estimate:** scheduler + workers
- **Evidence:** app_api_paths.txt (verified-route)

## <a id="watchlists"></a>Watchlists / My Apps / Tags / Custom Fields / Entity Groups

- **Module:** Watchlists
- **Page URL:** `/api/app_intel/user_apps, /api/app_tag/*, /api/custom_field/*, /api/entity_groups, /bookmark`
- **Access:** Gated (login + entitlement)
- **Purpose:** Track sets of apps, tag them, add custom attributes for filtering.
- **UI components:** lists, tag editor
- **Filters:** —
- **Input parameters:** `entity ids`
- **Output metrics:** lists
- **Chart types:** —
- **Required data:** user data
- **Backend requirements:** CRUD
- **Independent implementation:** Standard CRUD.
- **Difficulty:** 1/5
- **Infrastructure estimate:** API
- **Evidence:** app_api_paths.txt (verified-route)

## <a id="connect_api"></a>Connect: API, Scheduled Data Feed, Snowflake, Salesforce, MCP

- **Module:** Connect
- **Page URL:** `/api/docs, /users/edit/{api-mcp-settings,snowflake-settings,salesforce-app}`
- **Access:** Gated (login + entitlement)
- **Purpose:** Programmatic data delivery.
- **UI components:** token settings, docs
- **Filters:** —
- **Input parameters:** `API token`
- **Output metrics:** JSON/CSV/Parquet
- **Chart types:** —
- **Required data:** all
- **Backend requirements:** public API gateway, rate limits, data credits
- **Independent implementation:** FastAPI public API + OpenAPI docs; Parquet exports to S3; Snowflake/BigQuery shares; MCP server wrapping API.
- **Difficulty:** 3/5
- **Infrastructure estimate:** gateway + workers
- **Evidence:** pages/product_connect.txt; pages/mcp-server-demo.txt (verified-route)

## <a id="account"></a>Account, Org, Billing, Security, Data Credits

- **Module:** Platform
- **Page URL:** `/users/edit/{profile,security,credentials,company-users,invoices,payment-info,saml-settings,ui-settings,cookies,data-credits,custom-fields,pathmatics-defaults,steam-credentials}`
- **Access:** Gated (login + entitlement)
- **Purpose:** Account & org admin.
- **UI components:** settings tabs
- **Filters:** —
- **Input parameters:** —
- **Output metrics:** —
- **Chart types:** —
- **Required data:** users/orgs
- **Backend requirements:** auth, billing (Stripe), SSO
- **Independent implementation:** FastAPI + Postgres; Stripe; SAML via python3-saml; OIDC.
- **Difficulty:** 2/5
- **Infrastructure estimate:** API
- **Evidence:** app_all_paths.txt (verified-route)

## <a id="search"></a>Global Search / Advanced Search

- **Module:** Platform
- **Page URL:** `/search, /api/autocomplete_search, /api/advanced_search, /api/v2/apps/facets`
- **Access:** Public (logged-out, partial) (autocomplete) / Gated (login + entitlement)
- **Purpose:** Find apps, publishers, brands, websites.
- **UI components:** typeahead, results page with facets
- **Filters:** entity type, store (iOS/Google Play/unified), country
- **Input parameters:** `q`
- **Output metrics:** entities
- **Chart types:** —
- **Required data:** entity index
- **Backend requirements:** search engine
- **Independent implementation:** Postgres pg_trgm or OpenSearch/Meilisearch.
- **Difficulty:** 2/5
- **Infrastructure estimate:** search cluster
- **Evidence:** app_api_paths.txt (verified-route)

## <a id="chrome_ext"></a>Browser Extension (Web Insights in browser)

- **Module:** Web Intelligence (additional)
- **Page URL:** `sensortower.com banner 'Add to Chrome'`
- **Access:** Public (logged-out, partial)
- **Purpose:** Shows web metrics for current site; (hypothesis) also a data-collection surface.
- **UI components:** popup
- **Filters:** —
- **Input parameters:** `current domain`
- **Output metrics:** traffic metrics
- **Chart types:** —
- **Required data:** web insights
- **Backend requirements:** extension API
- **Independent implementation:** Original extension; if collecting data, strict opt-in.
- **Difficulty:** 3/5
- **Infrastructure estimate:** extension store
- **Evidence:** screenshots/01_homepage.png (verified-observed)
