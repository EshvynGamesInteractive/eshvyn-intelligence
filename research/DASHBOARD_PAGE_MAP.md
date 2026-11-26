# Dashboard Pages Inventory: app.sensortower.com

**Source:** 241 path strings pulled from the 40 public JS bundles loaded on `/top-charts` (`evidence/app_all_paths.txt`), plus pages opened in the browser.
**Access legend:** 🟢 opened publicly (screenshot) · 🔒 redirected to `/users/sign_in` when tested · ⚪ route string only (gated, not opened) · ⛔ internal/admin, not accessed by design

> This bundle set is only the chunks the Top Charts page loads, so other lazy-loaded chunks may hold more routes. ❓ The full route count is unknown.

## 1. Global shell (observed 🟢)
- **Top nav:** product switcher ("Sensor Tower ▾"), **App Analysis**, **Market Analysis**, **Store Marketing**, global search, help (?), Request a Demo, Sign In.
- **Logged-out conversion pattern:** pages render partly. Restricted KPI tiles show "Sign in to access this metric" over blurred values. Estimates are bucketed (e.g. "100K-500K", "< $5k").
- **Filters live in the URL query string.** Example: `/top-charts?category=0&country=US&date=2026-11-26&device=iphone&os=ios`.
- **Footer:** locale switcher (EN/日本語/한국어/中文简体), Privacy, Cookies, Terms, API, Blog, Help.

## 2. Public pages (🟢)
| Route | Content | Screenshot |
|---|---|---|
| `/` (`?app_tab=trending`) | "7-Day Trending Apps": rank-delta list, selected app card, category-ranking 7-day low/high, sign-up CTA | `screenshots/06_app_home_logged_out.jpg` |
| `/top-charts` | Store/date/country/category/IAP/device filters; Free, Paid and Grossing columns of app cards | `screenshots/02_app_top_charts_public.png` |
| `/overview/:appId?country=` | App profile: categories, price, top countries, ad activity, support/developer URLs, content rating; KPI tiles (Downloads, Revenue, RPD, Avg DAU, Time Spent, Session Count, Category Ranking, Top Personas); tabs (About, Category Rankings, Organic User Acquisition, Ratings and Reviews); release details (version, updated, **publisher country**, release dates, min OS, size, languages); auto-generated text summary; description | `screenshots/03_app_overview_public.jpg` |
| `/publisher/ios/:publisherId/?page=1&page_size=25` | Publisher: top categories, total apps (active/inactive), top countries, downloads tile, most downloaded app, paginated app grid (Downloads, Price, Release Date, Last Update) | `screenshots/05_publisher_overview_public.jpg` |
| `/users/sign_in`, `/users/sign_up` | Email-first login, Google, Okta | `screenshots/04_sign_in_gate_api.jpg` |

## 3. Gated pages by module

### App Analysis (single and multi-app)
`/app-analysis` · `/app-analysis/downloads` · `/app-analysis/revenue` · `/app-analysis/active-users` · `/app-analysis/retention` · `/app-analysis/time-spent` · `/app-analysis/session-count` · `/app-analysis/demographics` · `/app-analysis/app-overlap` · `/app-analysis/install-base-penetration` · `/app-analysis/metro-insights` · `/app-analysis/download-channels` · `/app-analysis/iap-insights` · `/app-analysis/ad-monetization` · `/app-analysis/impression-share` · `/app-analysis/creative-gallery` · `/app-analysis/creative-gallery/creative-analysis` · `/app-analysis/sdk-analysis` · `/app-analysis/web-store-revenue` (also `/webstore-revenue`) · `/app-analysis/category-rankings` · `/app-analysis/compare` · `/app-analysis/csv-builder` (`/new`) ⚪
Legacy and aliases: `/dau-and-mau` · `/units-and-revenue` · `/sales-metrics` · `/ratings-and-reviews` · `/update-timeline` · `/firebase-metrics` · `/app-store-analytics` · `/v3/overview` · `/overview` ⚪

### Market Analysis
`/market-analysis` · `/market-analysis/top-apps` 🔒 · `/market-analysis/market-size` · `/market-analysis/top-advertisers` · `/market-analysis/top-creatives` · `/market-analysis/top-sdks` · `/market-analysis/iq-explorer` (Game IQ) ⚪
`/store-intel/top-publishers` · `/store-intel/publisher-breakdown` ⚪ · `/featured/today` · `/featured/apps` · `/featured/games` ⚪ · `/docs/taxonomy` ⚪

### Store Marketing (ASO, Paid Search, Reviews)
`/store-marketing/aso` · `/store-marketing/aso/keyword-ideas` 🔒 · `/store-marketing/aso/keyword-management` · `/store-marketing/aso/performance-tracking` · `/store-marketing/aso/competitor-analysis` · `/store-marketing/paid-search` · `/store-marketing/paid-search/keyword-research` · `/store-marketing/reviews` (`/non-enterprise-users`) · `/store-marketing/ratings` (`/pro-and-business-users`) ⚪

### Usage and Consumer Intelligence
`/usage-intel/{legacy-active-users, retention, session-count, session-duration, time-spent, total-session-count, total-time-spent, demographics, app-overlap}` ⚪
`/consumer-intel` · `/consumer-intel/engagement` · `/consumer-intel/retention` · `/consumer-intel/cohort-overlap` ⚪

### Advertising Intelligence (mobile)
`/ad-intel/advertisers/gallery` · `/ad-intel/advertisers/legacy-top-creatives` ⚪

### Pathmatics and Retail Media
`/pathmatics` · `/pathmatics/overview` 🔒 · `/pathmatics/brand` (`/creatives`) · `/pathmatics/category` (`/creatives`) · `/pathmatics/publisher` · `/pathmatics/top-advertisers` · `/pathmatics/top-categories` · `/pathmatics/top-retail-media-advertisers` · `/pathmatics/retail-media-network` (`/creatives`) · `/pathmatics/compare` (`/brands`, `/categories`, `/publishers`) · `/pathmatics/report-builder` (`/my-reports`) · `/pathmatics/sense-ai` · `/brand/:id` ⚪

### Audience Insights
`/audience-insights` · `/overview` · `/demographics` · `/persona-overlap` · `/top-apps` · `/top-app-categories` · `/top-advertisers` · `/top-ad-categories` · `/top-social-ad-channels` ⚪

### Web Insights and Gen-AI
`/web-insights` · `/web-insights/overview/:domain` · `/top-websites` · `/traffic-channels` · `/traffic-flow` · `/paths` · `/paths-journey` · `/top-paths` · `/overlap` · `/website-overlap` · `/compare` · `/seo` · `/seo/keyword-performance` · `/seo/website-keywords` · `/gen-ai` · `/gen-ai/citations` · `/gen-ai/referral-traffic` · `/sense-ai` ⚪
`/gen-ai` · `/gen-ai/brand-mentions` · `/gen-ai/llm-market-share` ⚪

### Gaming
- **VGI (PC/console):** `/vgi` · `/vgi/beta` · `/vgi/beta/top-games` · `/games-database` · `/game/:id` · `/publishers-database` · `/publisher/:id` · `/developers-database` · `/developer/:id` · `/compare` · `/market-size` · `/ratings-and-reviews` · `/wishlists-and-followers` · `/player-insights` · `/player-overlap` ⚪
- **Live Ops:** `/playliner` · `/playliner/beta` · `/playliner/beta/articles` · `/playliner/beta/calendar` ⚪

### Publisher
`/publisher/ios/:id` 🟢 · `/publisher/android/:id` · `/publisher/unified/:id` · `/android/publisher/` · `/ios/publisher/` ⚪ · `/sdk/:id` ⚪

### Workspace, reports and alerts
`/dashboards` (`/:id`) · `/workspace/saved-reports` · `/data-studio` · `/alerts` · `/alerts/configurations` · `/alerts/configurations/new` · `/alerts/configurations/edit/:id` · `/alerts/notifications` · `/bookmark` · `/search` · `/homepage` · `/features` · `/pricing/enterprise` ⚪

### Account (`/users/*`)
`/users/edit/{profile, security, credentials, company-users, custom-fields, data-credits, invoices, payment-info, saml-settings, snowflake-settings, salesforce-app, api-mcp-settings, pathmatics-defaults, steam-credentials, ui-settings, cookies}` · `/users/access-restricted` · `/users/password/new` · `/users/unlock/new` · `/users/confirmation(/new)` · `/users/registration-instructions` ⚪
`/api` → redirects to sign-in 🔒

### Internal (⛔ not accessed)
`/overlord` · `/overlord/alerts-testing` · `/overlord/alerts/samples/{card,email,payload,slack}` · `/overlord/unswitch` · `/internal-admin-tools` · `/api/internal/playground`. These appear to be staff tools (alert template previews, impersonation "unswitch"). Listed only to describe the architecture.

## 4. Common page template (from public pages plus bundle libraries)
1. **Header bar:** entity selector (app/publisher/brand/domain) and comparison chips.
2. **Filter bar:** OS/store, device, countries (multi-select with flags), date range (MUI X DateRangePicker Pro), granularity, category, plus module-specific facets.
3. **KPI tile row**, with entitlement-aware blur.
4. **Main chart:** Highcharts line, stacked area or bar, with an annotations overlay (`/api/insights/*_annotations`).
5. **Data grid:** MUI X DataGrid Pro/Premium with sorting, column chooser, pagination (`page`, `page_size`) and CSV/XLSX export.
6. **Side drawers:** creative detail, app detail.
7. **Sense AI** chat entry point.

## 5. Eshvyn page plan (original design)
See `REACT_IMPLEMENTATION_PLAN.md §4` for the route tree that maps each module above to an original Eshvyn page.
