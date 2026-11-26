# Data Sources: What Sensor Tower Uses and Independent Alternatives

Status legend: ✅ verified (Sensor Tower's own public statements, evidence path given) · 🟡 hypothesis · ❓ unknown

> **Compliance first.** Before using any source in production, check its terms of service. Prefer official APIs and licensed feeds. Throttle collectors and respect robots.txt. Never collect personal data without informed consent.

## 1. Sensor Tower's sources, as stated publicly (✅)
From `evidence/pages/responsibly-sourced-data.txt`, `product_digital-advertising_pathmatics.txt`, `product_mobile-app_app-performance-insights.txt` and `product_live-ops.txt`:
1. **A proprietary first-party panel of more than 10M consumers.** Data comes from Sensor Tower-owned apps and browser plugins. The page names a file manager, a casual game, VPN, adblock, "Friendly" social and streaming browsers, a shopping assistant, Phone Guardian and a data manager. It says data is de-identified on device and protected with differential privacy.
2. **The data.ai panel.** Merged after the 2024 acquisition. A combined pipeline launched in 2025.
3. **App store APIs and public data,** including earnings releases used for validation.
4. **Ad intelligence:** the panel, automated crawlers that detect creatives, placements and ad paths, partnerships and platform integrations, and ML models for spend and impressions.
5. **AI tagging** of apps and creatives at scale.
6. **Manual analyst capture** for Live Ops (Playliner).
7. **Customer-connected data:** Steam credentials (`/users/edit/steam-credentials`) and Firebase metrics (🟡).

## 2. Dataset-by-dataset alternatives

| Dataset | Sensor Tower origin | Independent alternatives for Eshvyn | Legal notes | Quality vs Sensor Tower |
|---|---|---|---|---|
| **iOS top charts and rank history** | 🟡 Store chart endpoints polled several times a day | (a) **Apple RSS / Marketing Tools feeds** (`rss.applemarketingtools.com`, top free/paid per country, limited to 100–200 and no grossing list); (b) **iTunes Search & Lookup API** for metadata; (c) licensed chart data (AppFigures, 42matters, AppMagic API) | Official feeds are fine. Scraping the App Store web or app endpoints may break Apple's terms | Feeds lack the grossing chart and deep category depth, so license the rest |
| **Google Play charts** | 🟡 Collected from Play | Licensed providers (42matters, AppFigures, SerpApi Google Play), or a careful collector within the terms | Google has no official public chart API | Licensing is cheapest at the start |
| **App metadata** (title, publisher, size, versions, languages, rating) | ✅ Shown on the overview page; 🟡 from store APIs | iTunes Lookup (`/lookup?id=`), Play listing via a licensed provider, App Store Connect for your own apps | Lookup is official | Equal |
| **Ratings and reviews** | 🟡 Store review feeds | App Store **customer reviews RSS** (`/rss/customerreviews/id=…/json`) per country (latest ~500); Google Play Developer API (own apps only); licensed provider for competitors | OK | Equal for iOS recent reviews |
| **Download estimates** | ✅ Proprietary models plus panel | Rank→downloads model (see `ESTIMATION_MODELS.md`) calibrated with **ground truth from opted-in developers** (an App Store Connect Analytics/Sales Reports API connector and a Play Console reporting connector, in exchange for free benchmarks). That is the AppFigures/Appmagic-style approach | Needs explicit consent and a DPA with contributing developers | ±30–50% early on, improving as the calibration set grows |
| **Revenue estimates** | ✅ Proprietary models | Grossing-rank→revenue model plus price and IAP priors, calibrated with the same connectors; public company earnings for top-down checks | Same | Similar approach |
| **DAU/MAU, sessions, retention, time spent** | ✅ Panel | (a) **Your own opt-in panel app** (e.g. a privacy-respecting screen-time or wellbeing app with Android `UsageStatsManager` permission and clear consent); (b) analytics-SDK partnerships with aggregated data sharing; (c) model DAU from downloads × a retention-curve prior (low quality) | Panels need GDPR/CCPA consent, a DPIA, de-identification, k-anonymity thresholds and differential privacy | Hard. This is the biggest moat |
| **Demographics and personas** | ✅ Panel | Opt-in panel with self-reported demographics, raked to census marginals; Google/Meta audience-size APIs (coarse) | Consent required | Hard |
| **Keyword popularity** | ❓ (historically its own 0–10 "Traffic Score") | **Apple Search Ads** popularity (5–100) from an ASA account (ASA API keyword recommendations / Search Ads UI); App Store **autocomplete** order and length; Google Trends for brand terms; Play autocomplete | ASA access needs an advertiser account. Use autocomplete endpoints moderately | Good |
| **Keyword ranks** | 🟡 Search result snapshots | Daily search-result snapshots for tracked keywords per country (iTunes Search API `term=` approximates store search but isn't identical; licensed SERP providers) | Check terms | Good |
| **Publisher country** | ✅ Field exists; 🟡 method | EU **DSA trader status** disclosures on App Store and Play listings (address, e-mail, phone); Google Play developer address; WHOIS of the developer website; OpenCorporates/GLEIF/Companies House registries; currency and language heuristics | Public data | Good |
| **App and game classification** | ✅ AI tagging, Game IQ taxonomy (70+ sub-genres), VGI (13/50+/500+) | Store categories plus an **original taxonomy**; tag with a vision+text LLM over description and screenshots, then human QA; Steam user tags for PC; IGDB API (Twitch) for game genres and themes | Don't copy Sensor Tower's taxonomy labels. Design your own | Good |
| **SDK detection** | ✅ `/app-analysis/sdk-analysis` | Analyze public APKs for class-package signatures (an open signature list like Exodus Privacy's trackers DB); `app-ads.txt` from developer domains; iOS privacy manifests | APK download terms vary. Exodus data is open licensed | Good on Android, weaker on iOS |
| **Mobile ad creatives** | ✅ Panel and crawlers | **Meta Ad Library API**, **Google Ads Transparency Center**, **TikTok Commercial Content Library API**, **LinkedIn Ad Library**, Snapchat Political & EU ads library, **EU DSA ad repositories** (Art. 39) on VLOPs | Use the official APIs. Libraries are complete mainly for EU/political ads | Good for creatives. Spend isn't covered |
| **Ad network share of voice and impressions** | ✅ Panel and ML | Opt-in panel devices with on-device ad-view logging (hard); otherwise SOV ≈ active creatives × days × format weight from ad libraries | — | Low without a panel |
| **Digital ad spend (web/social/OTT)** | ✅ Panel, crawlers, ML | Modeled impressions × CPM priors per channel and country (public CPM benchmarks); Meta Ad Library spend ranges (political/EU); a display crawler with a fixed site panel | Crawling publisher sites must respect their terms | Directional |
| **Retail media** | 🟡 Sponsored-listing capture | A fixed query panel on retailer search pages (only where allowed) or partnerships with RMN agencies | Retailer terms often forbid scraping, so partnerships are safer | Hard |
| **Web traffic** | ✅ Panel (and likely the extension) | **Tranco** list (research rank), **Chrome UX Report (CrUX)** BigQuery (origin popularity rank buckets), **Cloudflare Radar** domain rankings, Common Crawl host graph, an opt-in browser-extension panel for paths and channels | CrUX and Tranco are open | Rank-level only without a panel |
| **Gen-AI mentions and citations** | ✅ Product exists | Run a fixed **prompt panel** daily across LLM APIs (OpenAI, Anthropic, Google, Perplexity) and parse brand mentions and cited URLs | Follow each API's terms | Good (it's your own measurement) |
| **Steam (PC)** | ✅ VGI | **Steam Web API** (`ISteamApps/GetAppList`, `appdetails` store API, `appreviews`, `ISteamUserStats/GetNumberOfCurrentPlayers`), SteamDB-style CCU history (collect it yourself), SteamSpy (legacy), wishlist/follower counts from the community | Steam Web API terms | Good with a review→units model |
| **PlayStation / Xbox** | ✅ VGI, 🟡 method | PlayStation Store and Microsoft Store catalog/rank pages (check terms), PSN/Xbox trophy and achievement rarity as a player-count proxy (TrueTrophies/Exophase-style), publisher earnings | Terms vary | Weak to moderate |
| **Live Ops events** | ✅ Manual analysts | Your own analysts playing top games, App Store **In-App Events** metadata (public on listings), Google Play LiveOps cards, patch notes, social channels | OK | Requires headcount |
| **Featured placements** | 🟡 Store editorial capture | App Store Today-tab and editorial collections via public pages per country | Check terms | Good |
| **Corporate hierarchy** | ✅ `/api/company_tree` | Wikidata (P749 parent organization), GLEIF Level-2 relationships, OpenCorporates, SEC EDGAR exhibits | Open data | Good |
| **Earnings validation** | ✅ Stated | SEC EDGAR full-text search, company IR pages | Public | Good |

## 3. Which datasets need proprietary panels or partnerships
**Must have a panel:** DAU/WAU/MAU, retention, session metrics, demographics and personas, app overlap, install-base penetration, metro insights, audience ad exposure, web paths and traffic flow, mobile ad network SOV, deduplicated web+app users.
**Better with partners:** download and revenue calibration (developer connectors), retail media (agency or RMN data), console sales.
**Achievable from open or licensed data:** charts, metadata, reviews, keyword ranks, keyword popularity (ASA), creative libraries, SDK detection, Steam metrics, Gen-AI mentions, publisher info, taxonomy.

## 4. Suggested phased sourcing for Eshvyn
1. **Phase 1 (months 0–3):** Apple feeds and Lookup, a licensed Google Play chart feed, iOS reviews RSS, ad libraries (Meta, Google, TikTok), Steam API, ASA popularity, LLM prompt panel.
2. **Phase 2 (months 3–9):** Free "Connect your App Store Connect / Play Console" benchmarking program for ground-truth calibration; SDK scanner; original taxonomy tagging.
3. **Phase 3 (months 9–18):** Consented panel app or extension with privacy engineering (on-device aggregation, DP noise, k ≥ 50 thresholds), and audience and usage products.
