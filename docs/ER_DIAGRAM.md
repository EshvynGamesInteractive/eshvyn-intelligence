# ER Diagram (as implemented, migration 0afd0dc4bac4)

```mermaid
erDiagram
  organizations ||--o{ users : has
  users ||--o{ api_keys : owns
  organizations ||--o{ watchlists : has
  watchlists ||--o{ watchlist_items : contains
  apps ||--o{ watchlist_items : "watched in"
  organizations ||--o{ saved_searches : has
  publishers ||--o{ apps : publishes
  apps ||--o{ app_snapshots : "daily metadata"
  apps ||--o{ rank_snapshots : "chart positions"
  apps ||--o{ reviews : has
  apps ||--o{ estimates : "modeled metrics"
  model_versions ||--o{ estimates : produced
  data_sources ||--o{ collection_jobs : runs
  categories }o--o{ apps : "primary_genre_id"
  countries }o--o{ rank_snapshots : country
  feature_flags { string key PK }
  audit_logs { int id PK }
```

Planned tables for later milestones (keywords, creatives, SDKs, PC games, live-ops events, web traffic) are specified in `research/DATABASE_ARCHITECTURE.md`.
