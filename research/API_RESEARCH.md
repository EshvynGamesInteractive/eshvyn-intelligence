# API and Data Analysis

## 0. Method and limits
- ✅ Network metadata (URL, method, resource type, query parameter **names**, status) was captured with REA `capture_browser_scenario` on two pages. Bodies and header values were **not** captured, per REA defaults.
- ✅ API path strings were pulled from public JS bundles (`evidence/app_api_paths.txt`, 98 paths; `evidence/app_all_paths.txt`, 241 paths).
- ❌ A direct `curl` to `/api/ios/category_rankings` was **denied by this session's permission classifier**. I didn't try to get around it. So **no response bodies were collected**. Schemas below are inferred from the UI fields shown on public pages (🟡).
- ❌ `/api` (the docs entry) redirects to sign-in, so the official external API docs weren't viewable.

## 1. Observed live requests (✅)

### 1.1 Public Top Charts (`evidence/topcharts_requests.tsv`)
```
GET https://app.sensortower.com/api/ios/category_rankings
    ?offset=0&limit=25&category=0&country=US&date=2026-11-26&device=iphone
POST https://app.sensortower.com/amplitude          (first-party analytics proxy)
```
- **Pagination:** `offset` and `limit` (limit 25, loaded in pages as you scroll).
- **Path pattern:** `/api/{os}/…`, where `os ∈ {ios, android, unified}`. The `unified` prefix is confirmed by `/api/unified/apps`.
- **Category `0`** means "Overall" (Apple genre IDs are 6000–6026 and 7001+ for game sub-genres. 🟡 Sensor Tower uses Apple's genre IDs).

### 1.2 Publisher page
```
/publisher/ios/327228458/?page=1&page_size=25
```
- **Pagination:** `page` and `page_size` (25 rows by default; the UI offers a rows-per-page selector).

### 1.3 Marketing site
```
GET /_next/data/<buildId>/en-US.json                 page props (Contentful content)
GET /_next/data/<buildId>/en-US/<slug>.json          per-page props
GET /api/collection-items, /api/job-openings         Next API routes (blog listings, careers)
```

## 2. API surface inventory (from bundle strings ✅; behavior 🟡)

| Domain | Endpoints |
|---|---|
| **Apps/search** | `/api/unified/apps`, `/api/v2/apps/facets`, `/api/autocomplete_search`, `/api/advanced_search`, `/api/apps/timeseries/csv_report`, `/api/custom_csv`, `/api/ios/category_rankings`, `/api/ios/keywords/translate_text` |
| **Taxonomy** | `/api/game_taxonomy/stats`, `/api/game_taxonomy/ip_media_type_hierarchy`, `/api/brand_categories`, `/api/brands`, `/api/company_tree`, `/api/entity_groups` |
| **Insights/timeline** | `/api/insights/timeline`, `/api/insights/official_annotations`, `/api/insights/custom_annotations` |
| **Ads (mobile + Pathmatics)** | `/api/ads/search`, `/api/ads/entities`, `/api/ads/entity_request`, `/api/ads/page_capture`, `/api/ads/creative_issue`, `/api/ads/top/games`, `/api/ads/timeseries/games`, `/api/ads/ad_platforms/timeseries`, `/api/ads/categories/stats`, `/api/ads/compare/{summary,timeseries,export,common_brand_categories}`, `/api/ads/reports/{templates,preview}`, `/api/creatives/facets` |
| **Retail media** | `/api/ads/retail_media/top/{advertisers,brands}` (+`/export`), `/api/ads/retail_media/top/timeseries/{advertisers,brands}`, `/api/ads/categories/retail_media/stats` |
| **Audience** | `/api/audience/entity_eligibilities`, `/api/audience/persona_overlap/{averages,timeseries}`, `/api/audience/top_apps/{averages,timeseries}`, `/api/audience/top_app_categories/averages`, `/api/audience/top_advertisers/averages`, `/api/audience/top_ad_categories/averages`, `/api/audience/top_social_ad_channels/{averages,timeseries}` |
| **Web/Gen-AI** | `/api/web_insights/websites/metadata`, `/api/web_insights/brands/taxonomy`, `/api/gen_ai/brands`, `/api/gen_ai/brand_mention_insights` |
| **Paid search** | `/api/paid_search/competitors`, `/api/paid_search/available_countries` |
| **VGI** | `/vgi/api/v1/{st-games,st-search,st-top-games,stats,games/selected-columns,games/xlsx,publishers-genres(/xlsx),developers-genres(/xlsx)}`, `/vgi/api/v4/api-docs/` (OpenAPI) |
| **Alerts** | `/api/alerts/{configurations,notifications,notifications/samples,user_preferences,integrations/slack,estimate_app_market_size}`, `/api/alerts/testing/notifications/*` (internal) |
| **User data** | `/api/app_intel/user_apps` (+`/delete_all`), `/api/app_tag/{tags_for_apps,batch_update,edit_tag,remove_tag_for_app}`, `/api/custom_field/*` (8 ops), `/api/custom_fields_filter` (+`/lookup`), `/api/product/user_submissions` |
| **AI** | `/api/chatbot/assistant` (+`/cancel`, `/sessions`, `/tool_result`), `/api/chatbot/{insights,navigation,export}` |
| **Org/auth** | `/api/authentication_token`, `/api/authorized_applications`, `/api/two_factor_authentication/status`, `/api/organization/organization_info`, `/api/data_credits/{organization,usage,members,members/update}` |
| **Docs** | `/api/docs` |

### Design observations (🟡)
- **REST style with snake_case resources** under `/api/…`, with sub-resources split into `averages` vs `timeseries`. Each widget has its own endpoint (backend-for-frontend).
- **Export endpoints are separate** (`…/export`, `…/xlsx`, `csv_report`). They likely run as async jobs for large exports.
- **Data Credits** suggest metered API and export usage per organization.
- **The `/api/chatbot/assistant/tool_result` round-trip** suggests client-side tool execution in the Sense AI agent loop.

## 3. Inferred data schemas (🟡 from UI fields)

```jsonc
// category_rankings item (fields shown on Top Charts cards)
{ "rank": 1, "app_id": 1234567890, "name": "…", "publisher_name": "…", "publisher_id": 0,
  "icon_url": "https://is1-ssl.mzstatic.com/…", "rating": 4.8, "rating_count": 116355,
  "price": 0.0, "has_iap": true, "chart": "free|paid|grossing", "rank_change": null }

// app overview (fields shown on /overview/:id)
{ "app_id": 327228455, "os": "ios", "name": "…", "publisher": {"id": 327228458, "name": "…", "country": "US"},
  "categories": ["Food & Drink","Lifestyle"], "price": 0, "content_rating": "13+",
  "top_countries": ["US","CA","GB"], "advertised_any_network": true,
  "support_url": "…", "developer_website": "…",
  "current_version": "11.22.1", "last_updated": "2026-11-10", "release_date_country": "2009-08-25",
  "release_date_worldwide": "2015-10-27", "min_os": "16.4", "file_size_mb": 165.6, "languages": ["English"],
  "estimates": { "downloads_last_month_ww": "100K-500K", "revenue_last_month_ww": "< $5k",  // bucketed for anonymous users
                 "rpd": null, "avg_dau": null, "time_spent": null, "session_count": null },
  "category_ranking": { "country": "US", "rank": 1, "category": "Food & Drink", "chart": "downloads" },
  "subtitle": "…", "description": "…" }

// publisher overview row
{ "app_id": 0, "name": "…", "downloads_last_month": "100K-500K", "price": 0, "release_date": "2015-10-27", "last_update": "16 days ago" }
```

## 4. Pagination, caching and loading

| Mechanism | Where | Status |
|---|---|---|
| `offset`/`limit` | `category_rankings` | ✅ |
| `page`/`page_size` | publisher grid (URL) | ✅ |
| URL-encoded filter state | all app pages | ✅ |
| Edge HTML cache plus build-scoped JSON | marketing | ✅ |
| Hashed immutable assets on CloudFront | app | ✅ |
| Server data cache | app API | ❓ (🟡 Redis, keyed by normalized query) |
| Client data cache | app | ❓ (Redux store; no react-query fingerprint found) |
| Loading pattern | Rails HTML shell → React mounts → parallel per-widget `fetch` | ✅ (top charts) / 🟡 others |

## 5. Data-shape lessons for Eshvyn
- Store estimates at **app × country × device × day** grain, with roll-ups by week, month and quarter. Bucket the values for free-tier responses on the server, never in the client.
- Return a **meta envelope** on every response (`{data, meta: {total, offset, limit, as_of, model_version}}`). Sensor Tower's UI shows "as of" dates and model notes, so keep the provenance.
- Separate `timeseries` and `summary/averages` endpoints per widget so each widget can be cached on its own.
