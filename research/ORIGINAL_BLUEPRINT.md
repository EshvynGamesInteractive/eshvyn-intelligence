# Eshvyn Intelligence: Implementation Blueprint
**Stack:** React 19 + TypeScript + Vite · Tailwind CSS v4 · shadcn/ui (Radix) · Apache ECharts · TanStack Query/Table/Router · Python FastAPI · PostgreSQL 16 (+Timescale optional) · Redis · Python data pipelines (Dagster) · statistical and ML models (PyMC, LightGBM, scikit-learn).
**Branding:** original. Name "Eshvyn Intelligence", own logo, color system, copy and taxonomy. Don't reuse Sensor Tower names, layouts, icons or labels.

---

## 1. System architecture

```
                    ┌────────────── Marketing (Astro/Next static) on CDN ───────────────┐
Users ─► CDN ─►     │  eshvyn.com  (headless CMS: Payload/Strapi)                       │
                    └───────────────────────────────────────────────────────────────────┘
                    ┌────────────── App SPA (Vite build) on CDN ────────────────────────┐
                    │  app.eshvyn.com  React + TS + Tailwind + shadcn + ECharts         │
                    └───────────────┬───────────────────────────────────────────────────┘
                                    │ HTTPS JSON (cookie session for web, bearer token for API/MCP)
                    ┌───────────────▼────────────────────┐      ┌──────────────────────┐
                    │ FastAPI (uvicorn/gunicorn, k8s)    │◄────►│ Redis (cache, RL,    │
                    │  /v1/apps /v1/charts /v1/ads ...   │      │ sessions, queues)    │
                    │  entitlement + bucketing middleware│      └──────────────────────┘
                    └───────┬───────────────┬────────────┘
                            │               │
                 ┌──────────▼───┐   ┌───────▼────────┐   ┌────────────────────┐
                 │ PostgreSQL   │   │ OpenSearch /   │   │ S3 + CDN (creatives│
                 │ (facts+dims) │   │ Meilisearch    │   │ exports, parquet)  │
                 └──────▲───────┘   └───────▲────────┘   └─────────▲──────────┘
                        │                   │                      │
             ┌──────────┴───────────────────┴──────────────────────┴───────────┐
             │ Dagster pipelines: collectors → validation → models → loaders   │
             │  charts · metadata · reviews · keywords · ad libraries · steam  │
             │  sdk scanner · genai prompt runner · panel ingest (phase 3)     │
             └─────────────────────────────────────────────────────────────────┘
             Workers: Arq (async Redis queue) for exports, alerts, PDF reports
             MCP server (Python `mcp` SDK) wrapping the public /v1 API
```

## 2. Repository layout (monorepo)
```
eshvyn/
  apps/
    web/                 # React SPA
    marketing/           # Astro site
  services/
    api/                 # FastAPI
    workers/             # Arq workers (exports, alerts, reports)
    mcp/                 # MCP server
  pipelines/             # Dagster code locations
    collectors/  models/  loaders/
  packages/
    ui/                  # shadcn-based component library + ECharts wrappers
    api-client/          # generated TS client from OpenAPI (openapi-typescript + orval)
    taxonomy/            # original taxonomy definitions (YAML)
  infra/                 # Terraform, Helm charts, docker-compose for dev
  db/migrations/         # Alembic
```

## 3. Frontend

### 3.1 Key libraries
| Concern | Choice |
|---|---|
| Routing | TanStack Router (type-safe search params, so the URL is the source of filter state) |
| Server state | TanStack Query (cache key = route + canonical filters) |
| Tables | TanStack Table + shadcn `DataTable` (virtualized with `@tanstack/react-virtual`) |
| Charts | Apache ECharts via `echarts-for-react` or a thin `useECharts` hook; tree-shaken `echarts/core` imports |
| Forms | react-hook-form + zod |
| Dates | date-fns + shadcn `Calendar`/`DateRangePicker` |
| i18n | i18next (en, ja, ko, zh-Hans, plus Urdu/Arabic RTL-ready) |
| Auth | Cookie session (HttpOnly, SameSite=Lax) plus CSRF token header |
| Telemetry | PostHog (self-hostable) + Sentry |

### 3.2 Global filter model (URL-encoded)
```ts
// packages/api-client/src/filters.ts
export const FilterSchema = z.object({
  store: z.enum(['ios','google_play','unified']).default('unified'),
  device: z.enum(['all','iphone','ipad','android_phone','android_tablet']).default('all'),
  countries: z.array(z.string().length(2)).default(['WW']),
  start: z.string().date(), end: z.string().date(),
  granularity: z.enum(['day','week','month','quarter']).default('day'),
  category: z.number().optional(),
  taxonomy: z.array(z.string()).optional(),     // Eshvyn taxonomy slugs
  entities: z.array(z.string()).max(10).optional(), // 'app:123','pub:9','adv:44','web:example.com'
  metric: z.string().optional(),
  page: z.number().default(1), pageSize: z.number().default(25),
});
export type Filters = z.infer<typeof FilterSchema>;
```

### 3.3 Reusable components (original design)
- `AppShell`: left sidebar of modules (collapsible), top bar with `EntitySearch` (⌘K command palette built on shadcn `Command`), org switcher, "Ask Eshvyn" AI button.
- `FilterBar`: store segmented control, `CountryMultiSelect` (flag + search), `DateRangePicker` with presets (7D/30D/90D/YTD/12M/custom), `GranularityToggle`, `TaxonomyFacet`.
- `KpiCard`: value, delta badge, sparkline (ECharts mini line), confidence band tooltip, `LockedOverlay` for non-entitled metrics.
- `TimeSeriesChart`: ECharts line, area or stacked area with dataZoom, markLine annotations from `/v1/annotations`, P10–P90 band as a stacked transparent area, and PNG/CSV export.
- `RankChart`: inverted y-axis, step line.
- `ShareChart`: 100% stacked area or donut.
- `Treemap` (taxonomy), `Sankey` (traffic flow), `Heatmap` (retention cohorts, hour-of-day), `Map` (choropleth for countries and metros, using the ECharts geo world map).
- `DataGrid`: column picker, pinning, server-side sorting and pagination, export to CSV/XLSX via a job.
- `CreativeGallery`: masonry with lazy video preview, facet sidebar, detail `Sheet` with timeline of presence.
- `AlertRuleBuilder`: entity → metric → condition → channel (email/Slack).
- `DashboardCanvas`: react-grid-layout with widgets that serialize `{type, filters, metric}`.

### 3.4 ECharts wrapper example
```tsx
// packages/ui/src/charts/TimeSeriesChart.tsx
import * as echarts from 'echarts/core';
import { LineChart } from 'echarts/charts';
import { GridComponent, TooltipComponent, DataZoomComponent, LegendComponent, MarkLineComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import { useEffect, useRef } from 'react';
echarts.use([LineChart, GridComponent, TooltipComponent, DataZoomComponent, LegendComponent, MarkLineComponent, CanvasRenderer]);

type Series = { name: string; points: [string, number | null][]; p10?: number[]; p90?: number[] };
export function TimeSeriesChart({ series, annotations = [], stacked = false }:
  { series: Series[]; annotations?: { date: string; label: string }[]; stacked?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const chart = echarts.init(ref.current, undefined, { renderer: 'canvas' });
    chart.setOption({
      tooltip: { trigger: 'axis' },
      legend: { type: 'scroll', bottom: 0 },
      grid: { left: 48, right: 16, top: 24, bottom: 56 },
      xAxis: { type: 'time' },
      yAxis: { type: 'value', axisLabel: { formatter: (v: number) => Intl.NumberFormat('en', { notation: 'compact' }).format(v) } },
      dataZoom: [{ type: 'inside' }, { type: 'slider', height: 16, bottom: 28 }],
      series: series.map((s, i) => ({
        name: s.name, type: 'line', showSymbol: false, data: s.points,
        stack: stacked ? 'total' : undefined, areaStyle: stacked ? {} : undefined,
        markLine: i === 0 && annotations.length ? { symbol: 'none', label: { formatter: '{b}' },
          data: annotations.map(a => ({ name: a.label, xAxis: a.date })) } : undefined,
      })),
    });
    const ro = new ResizeObserver(() => chart.resize()); ro.observe(ref.current);
    return () => { ro.disconnect(); chart.dispose(); };
  }, [series, annotations, stacked]);
  return <div ref={ref} className="h-80 w-full" />;
}
```

## 4. Route tree (Eshvyn, original naming)
```
/                               Home: watchlist movers, alerts, recent reports
/charts                         Store Charts (free/paid/grossing; filters)  [public, limited]
/apps/:appId                    App profile  [public, bucketed]
  /performance                  downloads + revenue + RPD
  /ranks                        rank history
  /engagement                   DAU/MAU, sessions, time  (panel)
  /retention                    cohorts (panel)
  /audience                     demographics, overlap (panel)
  /keywords                     ASO ranks & opportunities
  /reviews                      ratings & reviews, sentiment
  /ads                          creatives + SOV
  /sdks                         SDK stack
  /timeline                     versions, metadata diffs, annotations
/publishers/:pubId              Publisher profile [public, bucketed]
/companies/:companyId           Parent company roll-up
/compare                        Multi-entity compare
/markets
  /overview                     market size (category × country)
  /top-apps  /top-publishers  /top-advertisers  /top-creatives  /top-sdks
  /games                        Game taxonomy explorer (original taxonomy)
/aso
  /tracker  /ideas  /gaps  /search-ads
/ads
  /creatives                    creative library
  /advertisers/:id  /networks   SOV by network
  /digital                      web/social/OTT spend (phase 2+)
  /retail                       retail media (phase 3)
/pc-console
  /top  /games/:id  /publishers/:id  /compare  /market
/web
  /sites/:domain  /top-sites  /channels  /ai-visibility
/liveops  /liveops/calendar  /liveops/articles
/workspace
  /dashboards/:id  /reports  /exports  /watchlists  /alerts  /alerts/new
/ask                            AI assistant
/settings
  /profile /security /team /api /integrations (Slack, Snowflake, BigQuery, Salesforce) /billing /sso
```

## 5. Backend (FastAPI)

### 5.1 Project structure
```
services/api/
  app/main.py            # create_app(), routers, middleware
  app/deps.py            # db session (asyncpg/SQLAlchemy 2.0 async), redis, current_user, entitlements
  app/routers/{charts,apps,publishers,markets,aso,ads,web,pc,workspace,alerts,auth,ai}.py
  app/services/          # query builders, bucketing, cache
  app/schemas/           # Pydantic v2 models (OpenAPI → TS client)
  app/security/          # sessions, API tokens (argon2-hashed), SAML (python3-saml), OIDC (authlib), TOTP
```

### 5.2 Example endpoint with caching and entitlement bucketing
```python
# app/routers/apps.py
from fastapi import APIRouter, Depends, Query
from app.deps import db, redis, current_principal
from app.services.cache import cached
from app.services.buckets import bucket_downloads, bucket_revenue
from app.schemas.apps import TimeseriesResponse

router = APIRouter(prefix="/v1/apps", tags=["apps"])

@router.get("/{app_id}/timeseries", response_model=TimeseriesResponse)
@cached(ttl_until_next_load=True)
async def app_timeseries(app_id: int,
                         metric: str = Query(pattern="^(downloads|revenue)$"),
                         countries: list[str] = Query(["WW"]),
                         start: str = Query(...), end: str = Query(...),
                         granularity: str = Query("day", pattern="^(day|week|month|quarter)$"),
                         principal=Depends(current_principal), conn=Depends(db)):
    rows = await conn.fetch(SQL_TIMESERIES[granularity], app_id, countries, start, end)
    data = [{"date": r["bucket"], "value": r[metric], "p10": r[f"{metric}_p10"], "p90": r[f"{metric}_p90"]} for r in rows]
    if not principal.entitled("app_performance", countries):
        fn = bucket_downloads if metric == "downloads" else bucket_revenue
        data = [{"date": d["date"], "value": fn(d["value"])} for d in data[-1:]]  # last period, bucketed
    return {"data": data, "meta": {"as_of": await latest_load(conn), "model_version": await mv(conn, metric)}}
```

### 5.3 API conventions
- `/v1/...` REST. Responses use `{data, meta:{total, page, page_size, as_of, model_version}}`.
- Pagination: `page`/`page_size` for grids, cursor (`after`) for feeds (reviews, creatives).
- Rate limits: Redis token bucket per token. Exports and API calls consume **credits**.
- OpenAPI is generated automatically. Publish public docs at `/docs` (Scalar or Redoc).
- Webhooks for alerts. Slack app via OAuth.

### 5.4 Security
- Argon2id passwords, TOTP 2FA, WebAuthn passkeys, SAML/OIDC SSO, SCIM provisioning (enterprise).
- Postgres RLS for tenant data. Audit log on exports and API-token use.
- Secrets in a vault (AWS Secrets Manager / Doppler). No secrets in the frontend.

## 6. Data pipelines (Dagster)

| Asset | Schedule | Source | Output |
|---|---|---|---|
| `ios_charts_raw` | hourly | Apple RSS feeds | `rank_snapshot` |
| `gp_charts_raw` | daily | licensed provider | `rank_snapshot` |
| `app_metadata` | daily | iTunes Lookup, provider | `app`, `app_metadata_snapshot` |
| `reviews` | daily | iOS RSS reviews, provider | `review` (+ sentiment job) |
| `keyword_snapshots` | daily | search snapshots (within ToS), ASA | `keyword_rank_daily`, `keyword_metric_daily` |
| `dev_connectors` | daily | opted-in App Store Connect / Play Console | `calibration_truth` (private schema) |
| `downloads_model` | daily inference, weekly train | ranks + features + truth | `app_estimate_daily` |
| `ad_libraries` | daily | Meta/Google/TikTok/LinkedIn libraries | `creative`, `creative_presence_daily` |
| `ad_sov_model` | daily | creatives + priors | `advertiser_sov_daily` |
| `steam` | hourly CCU, daily rest | Steam Web API | `game_pc_daily` |
| `sdk_scan` | weekly | APKs (where allowed), app-ads.txt | `app_sdk` |
| `taxonomy_tagging` | on new app | LLM + human QA | `app_taxonomy` |
| `genai_panel` | daily | LLM APIs | `genai_answer` |
| `web_ranks` | monthly/daily | Tranco, CrUX, Radar | `website_rank_daily` |
| `rollups` | after loads | Postgres | materialized views, cache bust |

Data-quality checks: Great Expectations or Dagster asset checks (row counts per country, rank completeness 1..N, no gaps, distribution drift). A failed check blocks publishing and keeps the previous `as_of`.

## 7. Infrastructure (start lean, scale later)

| Stage | Setup | Est. monthly cost |
|---|---|---|
| MVP (charts, metadata, reviews, keywords, creatives, Steam) | 1× managed Postgres (4 vCPU/16 GB, 500 GB), 1× Redis (2 GB), 2× API pods, 2× worker pods, Dagster on 1 VM, S3 1 TB, CDN | US$700–1,500 + data licenses |
| Growth (estimates, SDKs, 10k users) | Postgres 16 vCPU/64 GB plus a read replica, or ClickHouse for facts; OpenSearch 3 nodes; autoscaling API; 10 TB S3 | US$4k–10k |
| Panel era | Event ingest (Kafka/Redpanda), Spark/DuckDB batch, privacy pipeline, 50+ TB | US$15k+ |

## 8. Delivery roadmap

| Sprint (2 wks) | Deliverable |
|---|---|
| 1–2 | Monorepo, auth, org/tenant model, design system (shadcn theme, ECharts theme), CI/CD |
| 3–4 | Charts collector + `/charts` + app and publisher profiles (metadata, ranks, reviews) |
| 5–6 | Search (⌘K), compare, watchlists, alerts (rank and rating changes), CSV exports |
| 7–8 | ASO: keyword tracker, ideas, gaps; ASA popularity ingest |
| 9–10 | Creative library from ad libraries; advertiser pages; tagging |
| 11–12 | Steam module (top games, game pages, units model v0) |
| 13–16 | Developer-connector program, downloads and revenue model v1, market size, top apps |
| 17–18 | Dashboards builder, saved reports, public API + docs, MCP server |
| 19–20 | AI assistant (tool-calling over /v1), Gen-AI visibility module |
| 21+ | SDK intelligence, web ranks, Live Ops editorial CMS, panel R&D (legal + privacy review first) |

## 9. Quality bar and differentiation ideas
- Show **confidence bands and methodology notes** on every modeled metric. This builds trust and differs from black-box competitors.
- **Revision transparency:** "estimate revised on …" chips.
- **Open methodology** pages plus accuracy reports by rank band.
- **Pricing wedge:** a generous free tier (charts, profiles, keyword tracker for 1 app), self-serve monthly plans, and regional pricing.
- **Developer program:** free benchmarks in exchange for anonymized ground truth. It improves models and builds a community.
