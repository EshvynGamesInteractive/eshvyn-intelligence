# Website Architecture

Status legend: ✅ verified with evidence · 🟡 hypothesis · ❓ unknown

## 1. Two distinct properties

```
                       ┌──────────────────────────────┐
 Browser ─────────────►│ sensortower.com (marketing)  │  Netlify Edge → Next.js (Pages Router, Turbopack)
                       │  CMS: Contentful             │  images: images.ctfassets.net
                       └──────────────┬───────────────┘
                                      │ links: /users/sign_in, /users/sign_up, /top-charts
                       ┌──────────────▼───────────────┐
 Browser ─────────────►│ app.sensortower.com (product)│  Rails monolith (Devise auth, /packs/ Webpacker)
                       │  React + MUI + Highcharts    │  static JS: d1exy62jh2w365.cloudfront.net/packs/js/*
                       │  JSON API under /api/*       │  app icons: is1-ssl.mzstatic.com (Apple CDN)
                       └──────────────────────────────┘
 Side services: help.sensortower.com (Zendesk Help Center), uptime.com/s/sensortower (status),
                ok.sensortower.com (Oktopost social-attribution ping), Chrome extension (Web Insights)
```

## 2. Marketing site: `sensortower.com`

| Aspect | Finding | Status | Evidence |
|---|---|---|---|
| Framework | Next.js. `x-powered-by: Next.js` header, `/_next/static`, `/_next/data/<buildId>/…json` | ✅ | `evidence/homepage_headers.txt`, `homepage_requests.tsv` |
| Router | Pages Router with a single catch-all page `/[[...slug]]`, plus `/preview`, `/_error`, and API routes `/api/collection-items` and `/api/job-openings` | ✅ | `evidence/_buildManifest.js` |
| Bundler | Turbopack (`__TURBOPACK_PAGE_BOOTSTRAP`, `turbopack-*.js` chunk) | ✅ | `_buildManifest.js` |
| Rendering | SSG/ISR. HTML cached at the edge (`cache-status: "Netlify Edge"; hit`, `age: 21422`). Client-side navigation fetches `_next/data/<build>/<locale>/<slug>.json` | ✅ | headers |
| Hosting/CDN | Netlify (`server: Netlify`, `x-nf-request-id`, `/.netlify/scripts/rum` for real-user monitoring) | ✅ | headers, requests |
| Cache variation | `netlify-vary: query=__nextDataReq|_rsc, header=x-nextjs-data|…, language=en-US|zh-CN|ja|ko, cookie=__prerender_bypass|__next_preview_data|NEXT_LOCALE` | ✅ | headers |
| CMS | Contentful. Assets on `images.ctfassets.net/<space>`. CSP `frame-ancestors 'self' https://app.contentful.com` allows Contentful live preview. Page JSON contains Contentful entry titles such as "[Rebranding] Product Page - … - Hero with side image" | ✅ | headers, page JSON |
| Content model | One `pageData.page` object of modular blocks: Hero, LogoWall, FeatureTriplet, TabbedFeatures, Testimonial, FAQ, BlogCards, SEO (title, keywords, description, OG image), "Download PDF" asset | ✅ | `evidence/pages/*.json` |
| i18n | Locales en-US, zh-CN, ja, ko (Next i18n plus a `NEXT_LOCALE` cookie) | ✅ | headers |
| Security headers | HSTS (1y), X-Frame-Options SAMEORIGIN, nosniff, Referrer-Policy strict-origin-when-cross-origin, Permissions-Policy (mic/camera off), X-XSS-Protection | ✅ | headers |
| robots.txt | `User-agent: * / Disallow:` (nothing disallowed), `Clean-param: ref` | ✅ | `evidence/robots.txt` |

### Marketing route map (from CMS link graph) ✅
```
/                         /about /careers /press /customer-stories /security /legal /privacy /cookie-policy
/demo  /newsletter-sign-up  /mcp-server-demo  /responsibly-sourced-data  /resources  /blog /blog/<slug>
/product/mobile-app/{app-performance-insights, app-advertising-insights, advanced-usage-insights, game-iq}
/product/live-ops   /product-video-game-insights   /product/connect
/product/digital-advertising/{pathmatics, retail-media-insights}
/product/website/web-insights   /product/audiences/audience-insights
/solutions/{brands, corporate-development, cpg, finance, gaming, growth-and-user-acquisition, marketing,
            product-management, publishers-and-ad-tech, social-media, travel-and-transportation}
```

## 3. Product app: `app.sensortower.com`

| Aspect | Finding | Status | Evidence |
|---|---|---|---|
| Backend | Ruby on Rails. Devise paths (`/users/sign_in`, `/users/password/new`, `/users/unlock/new`, `/users/confirmation/new`), Devise flash text "You need to sign in or sign up before continuing.", `csrf-token` / `X-CSRF-Token` handling, Webpacker `/packs/` layout | ✅ | `screenshots/04_sign_in_gate_api.jpg`, `app_all_paths.txt` |
| Frontend | React (react-dom found in bundles) with react-router-style paths (`/alerts/configurations/edit/:id`). Server-rendered Rails shells mount React per page area | ✅ React / 🟡 per-page mounting | bundle fingerprint |
| UI kit | MUI: `@mui/material`, `@mui/x-data-grid-pro`, `@mui/x-data-grid-premium`, `@mui/x-date-pickers(-pro)`, plus Emotion | ✅ | bundle fingerprint |
| Charts | **Highcharts 13.1.1** (main). A chart.js string also appears in one chunk | ✅ | bundle fingerprint |
| State/utilities | Redux, Immutable.js, dayjs and moment, i18n (en, ja, ko, zh: `3-locale-en-*.chunk.js`), jQuery and Turbo remnants (legacy Rails views) | ✅ | bundle fingerprint |
| Static assets | `/packs/js/<id>-<hash>.chunk.js` and `/packs/css/…`, partly from CloudFront `d1exy62jh2w365.cloudfront.net` | ✅ | `topcharts_requests.tsv` |
| Data loading | Client-side `fetch` to same-origin JSON `/api/...` after the shell loads. Filters live in URL query strings (`?category=0&country=US&date=…&device=iphone&os=ios`) | ✅ | top-charts capture |
| Telemetry | Amplitude (remote config, with events proxied to first-party `POST /amplitude`), GA4, Bugsnag (errors and sessions) | ✅ | requests |
| Consent | Osano CMP (`cmp.osano.com`, `consent.api.osano.com/record`) on both properties | ✅ | requests |
| Payments | Stripe strings in bundles, `/users/edit/payment-info` and `/users/edit/invoices` (self-serve plans) | ✅ strings / 🟡 flow | `app_all_paths.txt` |
| Feature flags/entitlements | "Sign in to access this metric" placeholders, `/users/access-restricted`, `/api/audience/entity_eligibilities`, Data Credits (`/api/data_credits/*`) | ✅ | screenshots, paths |
| Separate VGI service | `/vgi/api/v1/*` and `/vgi/api/v4/api-docs/` (Swagger/OpenAPI). 🟡 A separate service (acquired VGI) proxied under `/vgi` | ✅ paths / 🟡 topology | `app_all_paths.txt` |

### 3.1 Authentication architecture (high level)
- ✅ Identifier-first login: e-mail first, then "Next" chooses password or SSO. Alternatives: **Google** and **Okta**. ✅ SAML settings at `/users/edit/saml-settings`.
- ✅ 2FA status endpoint: `/api/two_factor_authentication/status`. Account lock and unlock plus e-mail confirmation (Devise `:lockable`, `:confirmable`).
- ✅ API tokens: `/api/authentication_token`, `/users/edit/api-mcp-settings` (the API token is also used by the MCP server), `/api/authorized_applications` (🟡 Doorkeeper-style OAuth apps).
- 🟡 Session cookie (Rails cookie store) for the web UI. Token auth for `/api/v1`-style external API.
- ❓ Token format, rotation and scopes. These weren't inspected (out of scope by design).

### 3.2 Caching behavior
- Marketing: ✅ Netlify edge cache with long TTL (`ttl=31514578`) and `max-age=0, must-revalidate` for browsers, invalidated per build (build-ID-scoped `_next/data`).
- App static: ✅ content-hashed filenames on CloudFront (immutable caching).
- App API: ❓ Direct API inspection was blocked. 🟡 Daily-grain data suggests server-side caching keyed by the full query string (Redis/Memcached) with day-level expiry.

### 3.3 Search and filtering
- ✅ Global search box (header) → `/api/autocomplete_search`. Full results → `/search` and `/api/advanced_search`. Facets → `/api/v2/apps/facets` and `/api/creatives/facets`.
- ✅ Filters serialized into URL params: `os`, `device`, `country`, `category`, `date`, `start_date`, `end_date`, `chart_type`, `app_id`, `page`, `page_size`, `app_tab`.
- 🟡 Backend search engine is likely Elasticsearch/OpenSearch, given facets plus autocomplete over millions of apps and creatives. ❓ Not confirmed.

## 4. Third-party integrations (observed)

| Vendor | Purpose | Property | Status |
|---|---|---|---|
| Netlify | Hosting, edge cache, RUM | marketing | ✅ |
| Contentful | Headless CMS and image CDN | marketing | ✅ |
| AWS CloudFront | Static asset CDN | app | ✅ |
| Apple mzstatic CDN | App icons/artwork, hotlinked | app | ✅ |
| Google Tag Manager, GA4, Google Ads/DoubleClick (`ad.doubleclick.net`, `googleads.g.doubleclick.net`) | Analytics and ad conversion | both | ✅ |
| Amplitude | Product analytics (first-party proxy) | app | ✅ |
| Bugsnag | Error monitoring | both | ✅ |
| Osano | Cookie consent | both | ✅ |
| Oktopost (`static.oktopost.com`, `ok.sensortower.com`) | Social/employee-advocacy attribution | marketing | ✅ |
| Ahrefs Web Analytics | SEO analytics | marketing | ✅ |
| Google Fonts | Fonts | app | ✅ |
| Zendesk Help Center | Docs | help.sensortower.com | ✅ (link) |
| uptime.com | Status page | — | ✅ (link) |
| Stripe | Billing | app | ✅ strings |
| Slack, Salesforce, Snowflake, Okta, Google SSO | Product integrations | app | ✅ (routes/marketing) |

## 5. Implications for Eshvyn Intelligence
- Split marketing (static Next.js or Astro on a CDN with a headless CMS) from the app (SPA plus API) the same way. It lets marketing ship without app deploys.
- Put every filter in the URL. It makes views shareable and cacheable, and lets you key a Redis cache on a canonical query string.
- Build entitlements as a first-class layer. Sensor Tower renders a partial page and blurs metrics the user isn't entitled to ("Sign in to access this metric"), which is a strong free-tier conversion pattern.
