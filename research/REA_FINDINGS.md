# REA (Reverse Engineer Anything) Findings Log

## 1. Tool discovery
I loaded the REA MCP server's web-relevant tools: `capture_browser_scenario`, `inspect_web_page`, `analyze_web_bundle`, `capture_web_screenshot`, `observe_web_session`, `export_web_scripts`, `trace_web_module_imports`, `inspect_web_network_capture`, `analyze_javascript_application`, `export_evidence_bundle` and `close_binary`. The other ~250 REA tools target native binaries, Android/ADB, Frida, firmware and similar, and don't apply to a website.

`inspect_web_page`, `analyze_web_bundle` and `capture_web_screenshot` need a loopback CDP endpoint to an already-running browser. No such endpoint was available, so I used `capture_browser_scenario` in **launch** mode with the local Google Chrome binary. It drives its own temporary profile with empty storage, so it can't see any of your sessions.

## 2. REA invocations

| # | Tool | Target | Capture | Result | Evidence |
|---|---|---|---|---|---|
| 1 | `capture_browser_scenario` | `https://sensortower.com/` | 6 s wait; network, console and page-error events; final screenshot | ✅ 238 events retained, 0 dropped, completeness `complete`; 79 unique requests across 16 hosts | `evidence/homepage_scenario.json`, `evidence/homepage_requests.tsv`, `screenshots/01_homepage.png` |
| 2 | `capture_browser_scenario` | `https://app.sensortower.com/top-charts` | 9 s wait; same captures | ✅ Redirected to `/top-charts?category=0&country=US&date=2026-11-26&device=iphone&os=ios`; 1 first-party data API call seen | `evidence/topcharts_scenario.json`, `evidence/topcharts_requests.tsv`, `screenshots/02_app_top_charts_public.png` |
| 3 | `export_evidence_bundle` | session | — | ✅ 2 records, 0 unknowns, 846 KB | `evidence/rea_evidence_bundle.json` |

REA limitations it reported itself (from the evidence): event order is receipt order, not proven causality; bodies are kept only when requested (they weren't); Playwright doesn't expose initiator stacks; storage values are hashed.

## 3. Key evidence-backed findings

### 3.1 Marketing site (REA #1, plus a header fetch)
- ✅ **Next.js on Netlify.** Requests to `/_next/static/chunks/*.js`, `/_next/data/53ebd39a…/en-US.json`, `/.netlify/scripts/rum`. Headers `server: Netlify`, `x-powered-by: Next.js`, `cache-status: "Netlify Edge"; hit` (`evidence/homepage_headers.txt`).
- ✅ **Turbopack build with a single catch-all CMS page.** `_buildManifest.js` lists `/[[...slug]]`, `/preview`, `/api/collection-items` and `/api/job-openings` (`evidence/_buildManifest.js`).
- ✅ **Contentful CMS.** 13 requests to `images.ctfassets.net`, and a CSP that allows `app.contentful.com` to frame the site.
- ✅ **Third parties.** GTM, GA4, Google Ads and DoubleClick (`ad.doubleclick.net`, `googleads.g.doubleclick.net`, `stats.g.doubleclick.net`), Osano consent, Bugsnag, Oktopost, Ahrefs analytics.

### 3.2 Product app (REA #2)
- ✅ **Data API:** `GET /api/ios/category_rankings` with query params `offset, limit, category, country, date, device`. The page uses offset/limit pagination at 25 per page.
- ✅ **Rails Webpacker/Shakapacker assets:** `/packs/js/<id>-<hash>.chunk.js` and `/packs/css/*.css`, partly served from the CloudFront host `d1exy62jh2w365.cloudfront.net`.
- ✅ **Amplitude:** remote config (`sr-client-cfg.amplitude.com`), with events sent to a first-party proxy `POST /amplitude`. GA4, Bugsnag and Osano are also present.
- ✅ **App icons** are hotlinked from Apple's `is1-ssl.mzstatic.com` (31 requests).

### 3.3 Static strings from public bundles (follow-up to REA #2)
I downloaded the 40 JS chunks that REA recorded for the Top Charts page (5.4 MB). I only searched them for **library markers and path strings**. No code is reproduced in these deliverables, and I deleted the downloaded copies after extraction. Only the derived path lists are kept.
- ✅ Libraries: React DOM, `@mui/material`, `@mui/x-data-grid-pro`, `@mui/x-data-grid-premium`, `@mui/x-date-pickers(-pro)`, **Highcharts 13.1.1**, Emotion, Redux, Immutable, dayjs, moment, i18n, react-router, Bugsnag, Amplitude, Stripe, SAML, CSRF-token handling, jQuery and Turbo.
- ✅ 241 path strings (`evidence/app_all_paths.txt`) and 98 `/api/*` paths (`evidence/app_api_paths.txt`). They're catalogued in `DASHBOARD_PAGES.md` and `API_AND_DATA_ANALYSIS.md`.

## 4. Browser exploration (built-in browser pane, not REA)

| Page | Result | Evidence |
|---|---|---|
| `app.sensortower.com/` | Logged out. "7-Day Trending Apps" | `screenshots/06_app_home_logged_out.jpg` |
| `/overview/327228455?country=US` | Public app profile with bucketed downloads and revenue; usage tiles locked | `screenshots/03_app_overview_public.jpg` |
| `/publisher/ios/327228458/` | Public publisher grid, `page`/`page_size` pagination | `screenshots/05_publisher_overview_public.jpg` |
| `/api`, `/market-analysis/top-apps`, `/store-marketing/aso/keyword-ideas`, `/pathmatics/overview` | Each redirected to `/users/sign_in` with the Devise flash "You need to sign in or sign up before continuing." | `screenshots/04_sign_in_gate_api.jpg` |
| Sign-in page | Email-first login plus Google and Okta | same |

## 5. Things I couldn't access or verify

| Item | Why | Impact |
|---|---|---|
| Any authenticated dashboard | No signed-in session in the browser pane. I don't enter passwords | Gated pages are documented from route strings and marketing copy only. No screenshots of paid dashboards |
| Response bodies of `/api/*` | A direct shell request was **denied by this session's permission classifier**. I didn't attempt a workaround | Response schemas are inferred from the UI (🟡) |
| Official API docs (`/api/docs`, `/vgi/api/v4/api-docs/`) | Behind login | Endpoint behavior is unconfirmed |
| Lazy-loaded chunks for other modules | Only Top Charts chunks were captured | The route inventory may be incomplete |
| Proprietary model internals | Not public | Marked ❓. Eshvyn models are original designs |
| Help-center methodology articles | Not found in search results | Methodology comes from marketing pages and older blog posts |
| Internal routes (`/overlord`, `/internal-admin-tools`, `/api/internal/playground`) | Deliberately not accessed | Mentioned for architecture context only |

## 6. To extend coverage (your choice)
1. **Sign in yourself** in the browser pane (or launch Chrome with `--remote-debugging-port=9222` and sign in). Then ask me to rerun REA `inspect_web_page` / `observe_web_session` against that CDP target. That would capture the dashboards your plan is entitled to, with screenshots, request shapes and chart configurations, without me handling credentials.
2. If you want API response shapes, allow the relevant permission or use your own API token with the documented external API.

## 7. External sources consulted (web search)
- [Sensor Tower: App Performance Insights](https://sensortower.com/product/mobile-app/app-performance-insights)
- [Sensor Tower: Responsibly Sourced Data](https://sensortower.com/responsibly-sourced-data)
- [Sensor Tower blog: keyword optimization (Traffic Score 0–10)](https://sensortower.com/blog/app-store-keyword-optimization-not-confusing)
- [No Label Inc., "Sensor Tower — First Thoughts" (2015)](https://medium.com/no-label-inc/sensor-tower-first-thoughts-5e9abf8b3113)
- [MobileAction: popularity score from Apple Ads](https://helpcenter.mobileaction.co/what-is-popularity-score)
- [AppFollow: Keyword Popularity Score](https://support.appfollow.io/hc/en-us/articles/360020832897)
- [Appalize: download and revenue estimation accuracy](https://www.appalize.com/blog/mobile-trends/app-download-and-revenue-estimation-tools-methods-and-accuracy)
- [Apptopia: how estimates are calculated](https://help.apptopia.com/knowledge/how-do-you-calculate-your-downloads-and-revenue-estimates)
- Garg, R. and Telang, R. (2013). "Inferring App Demand from Publicly Available Data." *MIS Quarterly* 37(4). Literature reference for the rank→downloads power law.

---

## 8. Session 2 addendum (2026-11-26): more reference platforms

> In this folder, screenshots referenced as `screenshots/…` are in `evidence/screenshots/`.

| # | REA tool | Target | Result | Evidence |
|---|---|---|---|---|
| 4 | `capture_browser_scenario` | `https://app.sensortower.com/vgi/` | ✅ VGI is a **separate Angular SPA** (`?ngsw-bypass` means the Angular service worker is used) with its own API and auth: `GET /vgi/api/v1/games-lists-limits`, `GET /vgi/api/v1/ping`, `POST /vgi/api/v1/auth/email/login`. The left icon rail holds Top Games, Charts, Market, Tools, Compare, Games, Publishers, Genres/Themes, Pricing and Sign-up. The page advertises sales estimates, wishlists, prices, ratings and genres for 100,000+ Steam games | `evidence/vgi_scenario.json`, `evidence/screenshots/vgi.png` |
| 5 | `capture_browser_scenario` | `https://appmagic.rocks/top-charts/apps` | ✅ **Angular** frontend (`/assets/angular2/`), behind Cloudflare (`/cdn-cgi/rum`). Realtime via **Centrifugo** (`/api/v2/centrifugo/token`). Charts API: `GET /api/v2/top/united-apps?aggregation=month&topDepth=100&store=5&country=WW&date=2026-11-01`. UI shows Top Free (downloads bucket, e.g. "> 20,000,000"), Top Grossing (revenue bucket) and Top Featured (featuring score); filters for time period D/W/M/Q/Y, month, tags, geography, store and category, and 100/1000 results; CSV is locked | `evidence/appmagic_scenario.json`, `evidence/screenshots/appmagic.png` |

Design takeaways for Eshvyn: (1) a **unified cross-store app** entity ("united-apps") as the default view; (2) bucketed values for lower tiers; (3) a D/W/M/Q/Y aggregation switch on every chart; (4) a "featuring score" metric.

Not examined: `appstorespy.com` and `appbrain.com` (time-boxed; next session). Both are public Google Play-focused intelligence sites. Use them as feature references only.

## 9. Data provider probes (2026-11-26, from this Mac)

| Provider | Endpoint | Result |
|---|---|---|
| Apple legacy iTunes RSS | `itunes.apple.com/{cc}/rss/{topfreeapplications|toppaidapplications|topgrossingapplications}/limit=200/genre={id}/json` | ✅ 200, **max 100 entries**. Gives id, bundleId, name, artist (with developer id in href), category, price + currency, release date |
| Apple Marketing Tools RSS v2 | `rss.applemarketingtools.com/api/v2/{cc}/apps/top-free/{n}/apps.json` | ⚠️ 301 → `rss.marketingtools.apple.com`, then **504** at test time. Implemented as fallback |
| iTunes Lookup | `itunes.apple.com/lookup?id=…&country=…` | ✅ 200. Full metadata (rating, rating count, version, release notes, screenshots, size, languages, seller, genres) |
| iTunes Search | `itunes.apple.com/search?term=…&entity=software&country=pk` | ✅ 200 |
| Customer reviews RSS | `itunes.apple.com/{cc}/rss/customerreviews/page={1..10}/id={id}/sortby=mostrecent/json` | ✅ 50 per page (some apps return 0 in some countries) |
| Google Play | — | ❌ No official public listing/chart API. Status: **Awaiting Data Provider** (licensed feed). Not scraped |
