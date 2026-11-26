# System Architecture: Eshvyn Intelligence (as built, session 2)

```
 Browser ──► Vite dev server :5173 (React SPA) ──/api proxy──► FastAPI :8000
                                                              │
         ┌────────────────────────────────────────────────────┼─────────────────────────────┐
         │ routers: auth · apps · charts(+trending, pakistan) · publishers · workspace · admin│
         │ security: argon2id passwords, HS256 JWT in httpOnly SameSite=Lax cookie,          │
         │           tokens invalidated on password change, API keys (sha256, prefix lookup) │
         │ serializers: every metric → {value, provenance, source|reason}                    │
         └───────────────┬────────────────────────────────────┬──────────────────────────────┘
                         │ SQLAlchemy 2                       │ BackgroundTasks (native) / Celery (docker)
                 SQLite (native) / Postgres+Timescale         ▼
                         ▲                         app.ingest ── collectors.registry
                         │                                       ├─ AppleChartsProvider   (iTunes RSS)
                         └──── upserts, snapshots, jobs ─────────├─ AppleLookupProvider   (Lookup/Search)
                                                                 ├─ AppleReviewsProvider  (reviews RSS)
                                                                 └─ 9 awaiting providers (contracts only)
```

## Key design decisions
| Decision | Why |
|---|---|
| Same-origin `/api` proxy in dev, Nginx in docker | httpOnly cookies work without CORS credential issues |
| SQLite natively, Postgres/Timescale in compose | The Mac mini has no Postgres or running Docker; models stay portable (no PG-only types in M1) |
| Provider framework with `AccessDenied` on 401/403 and no retry | Respects access controls by construction |
| Rank snapshots keyed by hour, idempotent per list | Re-runs within an hour replace rather than duplicate |
| Sub-genre derivation (`genreIds` 70xx) and chart-genre authority | Apple reports every game's primary genre as "Games" |
| Estimates as a separate versioned table with bounds, confidence, sources and validation status | Required contract for Milestone 3; experimental Apple ratings-ratio estimates are explicitly unvalidated; Play install brackets live separately in play_listings |
| Feature matrix generated from one Python file → JSON for the API and the sidebar | Navigation and status can't drift apart |
| Unbuilt features route to a status page, not mock screens | Avoids disconnected placeholders and fake numbers |

## Scaling path
1. Postgres + Timescale hypertables for `rank_snapshots` / `estimates` (compose already provisions them).
2. Redis cache keyed by canonical query string. Celery beat schedules.
3. ClickHouse for market-wide aggregations once estimates exist.
4. S3-compatible storage (MinIO locally) for ad creatives in Milestone 4.

Google Play public collection uses `collectors/google_play.py` → bounded Node subprocess → pinned `google-play-scraper`. `app/play_ingest.py` stores Android entities/ranks separately, and `play_listings` holds observed worldwide install lower bounds. No Android ratings enter the Apple estimation engine.
