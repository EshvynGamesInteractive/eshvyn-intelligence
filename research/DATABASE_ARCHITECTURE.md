# Eshvyn Intelligence: Database Schema (PostgreSQL 16)

Design goals: daily-grain facts partitioned by month, dimension tables for entities, model versioning on every estimate, row-level multi-tenancy for user data, and Redis for caching.
For high-volume analytics you can add **TimescaleDB** (hypertables plus compression) or offload facts to **ClickHouse** later. The DDL below is plain PostgreSQL with declarative partitioning.

```sql
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS citext;

-- =========================================================
-- 1. Reference dimensions
-- =========================================================
CREATE TABLE country (
  code        char(2) PRIMARY KEY,           -- ISO 3166-1 alpha-2
  name        text NOT NULL,
  region      text NOT NULL,                 -- e.g. 'NA','EU','APAC','LATAM','MEA'
  currency    char(3) NOT NULL
);

CREATE TYPE store_t  AS ENUM ('ios','google_play','steam','playstation','xbox');
CREATE TYPE device_t AS ENUM ('iphone','ipad','android_phone','android_tablet','pc','console','all');
CREATE TYPE chart_t  AS ENUM ('free','paid','grossing','new_free','new_paid','trending');

CREATE TABLE store_category (
  id          serial PRIMARY KEY,
  store       store_t NOT NULL,
  external_id text NOT NULL,                 -- e.g. Apple genre id '6014'
  name        text NOT NULL,
  parent_id   int REFERENCES store_category(id),
  UNIQUE (store, external_id)
);

-- Original Eshvyn taxonomy (apps & games), hierarchical
CREATE TABLE taxonomy_node (
  id          serial PRIMARY KEY,
  scheme      text NOT NULL,                 -- 'app_vertical','game_genre','game_theme','art_style','monetization','mechanic'
  slug        text NOT NULL,
  label       text NOT NULL,
  parent_id   int REFERENCES taxonomy_node(id),
  UNIQUE (scheme, slug)
);

-- =========================================================
-- 2. Entities
-- =========================================================
CREATE TABLE company (                         -- corporate parent
  id            bigserial PRIMARY KEY,
  name          text NOT NULL,
  lei           char(20),
  wikidata_qid  text,
  hq_country    char(2) REFERENCES country(code),
  parent_id     bigint REFERENCES company(id)
);

CREATE TABLE publisher (
  id              bigserial PRIMARY KEY,
  store           store_t NOT NULL,
  external_id     text NOT NULL,               -- artistId / developer id
  name            text NOT NULL,
  website         text,
  country         char(2) REFERENCES country(code),
  country_source  text,                        -- 'dsa_trader','play_address','registry','whois','heuristic'
  country_conf    real,
  company_id      bigint REFERENCES company(id),
  unified_id      bigint,                      -- cross-store unified publisher
  UNIQUE (store, external_id)
);
CREATE INDEX ON publisher USING gin (name gin_trgm_ops);

CREATE TABLE app (
  id              bigserial PRIMARY KEY,
  store           store_t NOT NULL,
  external_id     text NOT NULL,               -- trackId / package name / steam appid
  bundle_id       text,
  publisher_id    bigint REFERENCES publisher(id),
  unified_app_id  bigint,                      -- cross-store unified app
  name            text NOT NULL,
  subtitle        text,
  icon_url        text,
  primary_category_id int REFERENCES store_category(id),
  price_usd       numeric(10,2),
  has_iap         boolean,
  content_rating  text,
  release_date    date,
  is_game         boolean NOT NULL DEFAULT false,
  status          text NOT NULL DEFAULT 'active', -- active|removed
  first_seen      timestamptz NOT NULL DEFAULT now(),
  last_seen       timestamptz NOT NULL DEFAULT now(),
  UNIQUE (store, external_id)
);
CREATE INDEX ON app USING gin (name gin_trgm_ops);
CREATE INDEX ON app (publisher_id);
CREATE INDEX ON app (unified_app_id);

CREATE TABLE app_taxonomy (
  app_id      bigint REFERENCES app(id) ON DELETE CASCADE,
  node_id     int REFERENCES taxonomy_node(id),
  confidence  real NOT NULL,
  source      text NOT NULL,                   -- 'llm','human','rule'
  PRIMARY KEY (app_id, node_id)
);

-- Daily metadata snapshot (diffs drive the update timeline)
CREATE TABLE app_metadata_snapshot (
  app_id        bigint REFERENCES app(id) ON DELETE CASCADE,
  country       char(2) REFERENCES country(code),
  captured_on   date NOT NULL,
  version       text,
  title         text,
  subtitle      text,
  description   text,
  release_notes text,
  screenshots   jsonb,
  iap_items     jsonb,                         -- [{name, price}]
  file_size_mb  real,
  min_os        text,
  languages     text[],
  rating_avg    real,
  rating_count  bigint,
  content_hash  bytea NOT NULL,
  PRIMARY KEY (app_id, country, captured_on)
);

-- =========================================================
-- 3. Rankings (partitioned by month)
-- =========================================================
CREATE TABLE rank_snapshot (
  captured_at  timestamptz NOT NULL,
  store        store_t NOT NULL,
  country      char(2) NOT NULL,
  category_id  int NOT NULL,
  device       device_t NOT NULL,
  chart        chart_t NOT NULL,
  rank         smallint NOT NULL,
  app_id       bigint NOT NULL,
  PRIMARY KEY (captured_at, store, country, category_id, device, chart, rank)
) PARTITION BY RANGE (captured_at);
-- CREATE TABLE rank_snapshot_2026_11 PARTITION OF rank_snapshot FOR VALUES FROM ('2026-11-01') TO ('2026-12-01');
CREATE INDEX ON rank_snapshot (app_id, captured_at);

-- Daily best rank (materialized for charts)
CREATE TABLE rank_daily (
  day          date NOT NULL,
  app_id       bigint NOT NULL,
  country      char(2) NOT NULL,
  category_id  int NOT NULL,
  device       device_t NOT NULL,
  chart        chart_t NOT NULL,
  best_rank    smallint NOT NULL,
  avg_rank     real,
  PRIMARY KEY (app_id, day, country, category_id, device, chart)
) PARTITION BY RANGE (day);

-- =========================================================
-- 4. Estimates (versioned)
-- =========================================================
CREATE TABLE model_version (
  id           serial PRIMARY KEY,
  model        text NOT NULL,                  -- 'downloads','revenue','dau','keyword_pop','ad_spend','steam_units'
  version      text NOT NULL,
  trained_at   timestamptz NOT NULL,
  metrics      jsonb,                          -- MAPE etc.
  UNIQUE (model, version)
);

CREATE TABLE app_estimate_daily (
  day            date NOT NULL,
  app_id         bigint NOT NULL,
  country        char(2) NOT NULL,
  device         device_t NOT NULL,
  downloads      integer,
  downloads_p10  integer,
  downloads_p90  integer,
  revenue_usd    numeric(14,2),
  revenue_p10    numeric(14,2),
  revenue_p90    numeric(14,2),
  model_version_id int NOT NULL REFERENCES model_version(id),
  is_final       boolean NOT NULL DEFAULT false, -- false until t+7 revision window closes
  PRIMARY KEY (app_id, day, country, device)
) PARTITION BY RANGE (day);
CREATE INDEX ON app_estimate_daily (day, country);

CREATE TABLE app_usage_daily (                  -- panel-derived or modeled
  day           date NOT NULL,
  app_id        bigint NOT NULL,
  country       char(2) NOT NULL,
  dau           integer,
  wau           integer,
  mau           integer,
  avg_sessions  real,
  avg_minutes   real,
  sample_n      integer,                        -- effective panel n (suppress if < k)
  method        text NOT NULL,                  -- 'panel','survival_model'
  model_version_id int REFERENCES model_version(id),
  PRIMARY KEY (app_id, day, country)
) PARTITION BY RANGE (day);

CREATE TABLE app_retention_cohort (
  app_id       bigint, country char(2), cohort_week date, day_n smallint,
  retention    real, sample_n integer,
  PRIMARY KEY (app_id, country, cohort_week, day_n)
);

CREATE TABLE app_demographics_monthly (
  app_id bigint, country char(2), month date, age_bucket text, gender text,
  share real, sample_n integer,
  PRIMARY KEY (app_id, country, month, age_bucket, gender)
);

-- Rollups (refresh nightly) – or use Timescale continuous aggregates
CREATE MATERIALIZED VIEW app_estimate_monthly AS
SELECT date_trunc('month', day)::date AS month, app_id, country,
       sum(downloads) AS downloads, sum(revenue_usd) AS revenue_usd
FROM app_estimate_daily GROUP BY 1,2,3;
CREATE UNIQUE INDEX ON app_estimate_monthly (app_id, month, country);

-- =========================================================
-- 5. Reviews
-- =========================================================
CREATE TABLE review (
  id           bigserial PRIMARY KEY,
  app_id       bigint REFERENCES app(id) ON DELETE CASCADE,
  store_review_id text NOT NULL,
  country      char(2),
  rating       smallint CHECK (rating BETWEEN 1 AND 5),
  title        text,
  body         text,
  version      text,
  language     text,
  sentiment    real,                            -- -1..1
  topics       text[],
  posted_at    timestamptz,
  UNIQUE (app_id, store_review_id)
);
CREATE INDEX ON review (app_id, posted_at DESC);

-- =========================================================
-- 6. ASO / keywords
-- =========================================================
CREATE TABLE keyword (
  id        bigserial PRIMARY KEY,
  store     store_t NOT NULL,
  country   char(2) NOT NULL,
  term      citext NOT NULL,
  UNIQUE (store, country, term)
);

CREATE TABLE keyword_metric_daily (
  keyword_id   bigint REFERENCES keyword(id),
  day          date,
  popularity   smallint,                        -- 0..100 Eshvyn scale
  difficulty   smallint,
  result_count integer,
  asa_popularity smallint,                      -- raw if available
  PRIMARY KEY (keyword_id, day)
);

CREATE TABLE keyword_rank_daily (
  keyword_id bigint, day date, device device_t, app_id bigint, rank smallint,
  is_sponsored boolean NOT NULL DEFAULT false,
  PRIMARY KEY (keyword_id, day, device, rank)
) PARTITION BY RANGE (day);
CREATE INDEX ON keyword_rank_daily (app_id, day);

-- =========================================================
-- 7. SDKs
-- =========================================================
CREATE TABLE sdk (id serial PRIMARY KEY, name text, vendor text, category text, signatures text[]);
CREATE TABLE app_sdk (
  app_id bigint REFERENCES app(id), sdk_id int REFERENCES sdk(id),
  first_detected date, last_detected date, version_seen text,
  PRIMARY KEY (app_id, sdk_id)
);

-- =========================================================
-- 8. Advertising
-- =========================================================
CREATE TABLE advertiser (
  id bigserial PRIMARY KEY, name text NOT NULL, brand_id bigint, app_id bigint REFERENCES app(id),
  domain text, company_id bigint REFERENCES company(id)
);
CREATE TABLE ad_platform (id serial PRIMARY KEY, slug text UNIQUE, name text, channel text); -- channel: social|display|video|ott|rmn|search|in_app

CREATE TABLE creative (
  id            bigserial PRIMARY KEY,
  advertiser_id bigint REFERENCES advertiser(id),
  source        text NOT NULL,                  -- 'meta_ad_library','google_atc','tiktok_ccl','crawler','panel'
  source_ref    text NOT NULL,
  format        text,                           -- image|video|carousel|playable|text
  media_url     text,                           -- our S3/CDN copy
  phash         bigint,
  language      text,
  headline      text,
  body_text     text,
  cta           text,
  landing_url   text,
  first_seen    date,
  last_seen     date,
  tags          jsonb,                          -- vision-LLM tags
  UNIQUE (source, source_ref)
);
CREATE INDEX ON creative (advertiser_id, last_seen DESC);
CREATE INDEX ON creative (phash);

CREATE TABLE creative_presence_daily (
  creative_id bigint, day date, platform_id int, country char(2),
  est_impressions bigint, est_spend_usd numeric(14,2),
  model_version_id int REFERENCES model_version(id),
  PRIMARY KEY (creative_id, day, platform_id, country)
) PARTITION BY RANGE (day);

CREATE TABLE advertiser_sov_daily (
  day date, advertiser_id bigint, platform_id int, country char(2), category_node int,
  impressions bigint, spend_usd numeric(14,2), sov real,
  PRIMARY KEY (advertiser_id, day, platform_id, country)
) PARTITION BY RANGE (day);

-- =========================================================
-- 9. Web & Gen-AI
-- =========================================================
CREATE TABLE website (id bigserial PRIMARY KEY, domain citext UNIQUE, company_id bigint REFERENCES company(id), category text);
CREATE TABLE website_rank_daily (
  website_id bigint, day date, source text,      -- 'tranco','crux','radar','panel'
  rank integer, visits_est bigint,
  PRIMARY KEY (website_id, day, source)
);
CREATE TABLE genai_prompt (id serial PRIMARY KEY, topic text, prompt text, country char(2), active boolean DEFAULT true);
CREATE TABLE genai_answer (
  id bigserial PRIMARY KEY, prompt_id int REFERENCES genai_prompt(id), llm text, model text,
  run_at timestamptz, answer text, cited_urls text[], mentioned_brands text[]
);

-- =========================================================
-- 10. PC / Console
-- =========================================================
CREATE TABLE game_pc_daily (
  app_id bigint REFERENCES app(id), day date,
  ccu_peak integer, reviews_total integer, reviews_positive integer, followers integer,
  price_usd numeric(10,2), discount_pct smallint,
  units_est integer, revenue_est_usd numeric(14,2), model_version_id int,
  PRIMARY KEY (app_id, day)
);

-- =========================================================
-- 11. Live Ops / editorial
-- =========================================================
CREATE TABLE liveops_event (
  id bigserial PRIMARY KEY, app_id bigint REFERENCES app(id), title text, event_type text,
  starts_on date, ends_on date, description text, mechanics text[], media jsonb, author_id bigint
);
CREATE TABLE featured_placement (
  id bigserial PRIMARY KEY, store store_t, country char(2), day date, surface text, -- 'today','collection','banner'
  position smallint, app_id bigint REFERENCES app(id), story_title text
);

-- =========================================================
-- 12. Tenancy, users, workspace
-- =========================================================
CREATE TABLE organization (
  id bigserial PRIMARY KEY, name text, plan text, data_credits_balance bigint DEFAULT 0,
  sso_config jsonb, created_at timestamptz DEFAULT now()
);
CREATE TABLE app_user (
  id bigserial PRIMARY KEY, org_id bigint REFERENCES organization(id), email citext UNIQUE,
  password_hash text, mfa_secret_enc bytea, role text DEFAULT 'member', locale text DEFAULT 'en',
  created_at timestamptz DEFAULT now()
);
CREATE TABLE entitlement (
  org_id bigint REFERENCES organization(id), module text, scope jsonb, -- {countries:[], metrics:[]}
  valid_until date, PRIMARY KEY (org_id, module)
);
CREATE TABLE api_token (
  id bigserial PRIMARY KEY, user_id bigint REFERENCES app_user(id), token_hash bytea UNIQUE,
  scopes text[], last_used_at timestamptz, revoked_at timestamptz
);
CREATE TABLE watchlist (id bigserial PRIMARY KEY, org_id bigint, owner_id bigint, name text, entity_type text);
CREATE TABLE watchlist_item (watchlist_id bigint REFERENCES watchlist(id) ON DELETE CASCADE, entity_id bigint, PRIMARY KEY (watchlist_id, entity_id));
CREATE TABLE tag (id bigserial PRIMARY KEY, org_id bigint, name text, UNIQUE (org_id, name));
CREATE TABLE entity_tag (tag_id bigint REFERENCES tag(id) ON DELETE CASCADE, entity_type text, entity_id bigint, PRIMARY KEY (tag_id, entity_type, entity_id));
CREATE TABLE custom_field (id bigserial PRIMARY KEY, org_id bigint, name text, type text);
CREATE TABLE custom_field_value (field_id bigint REFERENCES custom_field(id) ON DELETE CASCADE, entity_type text, entity_id bigint, value jsonb, PRIMARY KEY (field_id, entity_type, entity_id));
CREATE TABLE dashboard (id bigserial PRIMARY KEY, org_id bigint, owner_id bigint, name text, layout jsonb, widgets jsonb, shared boolean DEFAULT false, updated_at timestamptz);
CREATE TABLE saved_report (id bigserial PRIMARY KEY, org_id bigint, owner_id bigint, route text, query jsonb, name text);
CREATE TABLE annotation (id bigserial PRIMARY KEY, org_id bigint, app_id bigint, day date, text text, official boolean DEFAULT false);

CREATE TABLE alert_rule (
  id bigserial PRIMARY KEY, org_id bigint, owner_id bigint, name text,
  entity_type text, entity_ids bigint[], metric text, operator text, threshold numeric,
  window_days smallint, channels jsonb, -- {email:[], slack:{webhook_ref}}
  frequency text, active boolean DEFAULT true
);
CREATE TABLE alert_notification (
  id bigserial PRIMARY KEY, rule_id bigint REFERENCES alert_rule(id), fired_at timestamptz, payload jsonb, delivered jsonb
);
CREATE TABLE export_job (
  id bigserial PRIMARY KEY, org_id bigint, user_id bigint, kind text, params jsonb,
  status text, file_url text, credits_used int, created_at timestamptz DEFAULT now(), finished_at timestamptz
);
CREATE TABLE audit_log (id bigserial PRIMARY KEY, org_id bigint, user_id bigint, action text, target text, at timestamptz DEFAULT now(), meta jsonb);

-- Row-level security example
ALTER TABLE dashboard ENABLE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON dashboard USING (org_id = current_setting('app.org_id')::bigint);
```

## Redis key design
| Key | Value | TTL |
|---|---|---|
| `q:{route}:{sha1(canonical_query)}:{data_as_of}` | serialized JSON response | until next daily load (about 26 h) |
| `topcharts:{store}:{cc}:{cat}:{dev}:{chart}:{date}` | ranked list | 1 h for today, 30 d for past dates |
| `ac:{prefix}` | autocomplete results | 1 h |
| `rl:{token}:{minute}` | rate-limit counter | 60 s |
| `sess:{id}` | session | 14 d sliding |
| Streams: `jobs:exports`, `jobs:alerts` | work queues (or use Arq/Celery) | — |

## Volume sizing (year 1)
- `rank_snapshot`: about 60k lists/day × 200 rows × 24 hourly ≈ 290M rows/yr (≈ 25 GB raw, ≈ 4 GB with compression). Keep hourly for 90 days, then daily.
- `app_estimate_daily`: about 2M app-country-device rows/day ≈ 730M rows/yr (≈ 60 GB). Use monthly partitions and BRIN indexes on `day`.
- Creatives: object storage, 5–20 TB/yr of video. Store only a thumbnail and a hash for creatives older than N days.
