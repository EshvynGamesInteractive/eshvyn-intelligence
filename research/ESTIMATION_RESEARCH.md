# Estimation Models for Eshvyn Intelligence

These are **original, independent model designs** based on public literature and common industry practice. They aren't Sensor Tower's models, whose internals are ❓ unknown. Sensor Tower publicly confirms only that it uses "proprietary modeling and panel-based methodologies" and "a combination of modeling and machine learning to fit our models" (`evidence/pages/responsibly-sourced-data.txt`).

Notation: `r` = chart rank, `c` = country, `k` = category, `d` = device, `t` = day.

---

## 1. Download estimates (rank → downloads)

### 1.1 Base model: segmented power law
The empirical relationship between store rank and daily downloads follows a power law (Garg and Telang 2013, "Inferring App Demand from Publicly Available Data", MIS Quarterly):

```
log D(r, c, k, d, t) = α(c,k,d,t) − β(c,k,d) · log r + ε
```
- Fit **separate β per rank segment** (1–10, 11–50, 51–200, 201–1500), because the curve bends at the head.
- α(·,t) carries market size and seasonality. Model it as `α = α₀(c,k,d) + s_dow(t) + s_holiday(t) + trend(t)`.

### 1.2 Calibration with ground truth
- Ground truth comes from **opted-in developers** (App Store Connect Sales Reports API and Play Console reports). The target is daily first-time downloads per country.
- Fit a **hierarchical Bayesian model** (PyMC or NumPyro) with partial pooling: country ⊂ region, category ⊂ supercategory. Sparse countries borrow strength from their neighbors.
- **Each day,** re-estimate α(t) from calibration apps that appear in the charts that day ("anchor apps"). That keeps the levels tracking market shifts.

### 1.3 Beyond the charts (long tail)
- For apps outside the charts, train a **gradient-boosted model** (LightGBM) on:
  - rating-count growth Δ(rating_count)/day (strongly correlated with downloads)
  - keyword ranks × keyword popularity → organic search downloads (§5)
  - number of countries ranked, update cadence, app age, price, category, publisher size
  - ad-activity flags (creatives seen in ad libraries)
- Target: log daily downloads from ground-truth apps. Use quantile regression (P10/P50/P90) to show uncertainty.

### 1.4 Ensembling and reconciliation
- For charted apps, blend the rank model with the GBM using inverse-variance weights.
- **Reconcile so totals add up:** Σ over countries = worldwide, and Σ over devices = all. Use MinT optimal reconciliation for hierarchical forecasts.

### 1.5 Validation
- Hold out 20% of calibration apps. Report MAPE and median APE by rank band, and the share within ±25%.
- Run top-down checks against public company disclosures (MAU, downloads in earnings).

## 2. Revenue estimates
```
log R(r_g, c, k, d, t) = γ(c,k,d,t) − δ(c,k,d) · log r_g + ε      (r_g = Top Grossing rank)
```
- Calibrate the same way, using proceeds converted to USD at the daily FX rate. Report **gross (consumer spend)** = net ÷ (1 − commission), with commission 15% or 30% by program and subscription age.
- For non-grossing-ranked apps: GBM with features = downloads estimate, price, IAP price points (from the listing's top in-app purchases), category ARPD priors, subscription flag, and review keywords ("subscription", "paywall").
- **RPD** (revenue per download) = R / D. Clip it to category quantile bounds to avoid outliers.

## 3. Active users (DAU/WAU/MAU)

### 3.1 With a panel (target state)
1. Panel events → per-device daily active flag per app.
2. **Weight the panel** to the population with raking (iterative proportional fitting) on country × OS × device class × age × gender, against public marginals (ITU and Statista smartphone base, census).
3. `DAU_est(app,c,t) = Σ_i w_i · active_i(app,t)`. Apply differential privacy (Laplace or Gaussian noise) and suppress cells with fewer than k panelists.
4. Bias-correct per category against calibration apps that share first-party MAU (earnings, partner data).

### 3.2 Without a panel (bootstrap)
```
MAU(t) ≈ Σ_{τ ≤ t} D(τ) · S(t − τ)
```
where `S(Δ)` is a category-specific survival curve (probability a user is still monthly-active Δ days after install). Fit S from opted-in developer retention data, using a log-logistic or Weibull form. DAU = MAU × stickiness_category. Show this as **low confidence** in the UI.

## 4. Retention, time spent, sessions
- Panel only. Retention_D(n) = share of an install cohort active on day n, weighted.
- Time spent = Σ foreground duration / active users. Sessions = foreground events with a gap of more than 30 s.
- Report P50 and interquartile range. Hide metrics where the effective sample size is below a threshold.

## 5. Keyword popularity, difficulty and traffic
### 5.1 Popularity (0–100, original scale)
Combine these signals with a monotone model:
- `p_asa`: Apple Search Ads popularity (5–100), where available
- `p_ac`: autocomplete evidence. Does the term appear as a suggestion for its 1, 2 and 3-character prefixes, and at what position? Shorter prefix and higher position mean more popular.
- `p_trend`: Google Trends relative interest (for brand and generic terms)
- `p_cnt`: number of apps returned for the term

Fit `popularity = f(p_asa, p_ac, p_trend, p_cnt)` with isotonic/GBM regression on terms where ASA is known, then infer the rest (and Google Play, which has no ASA).
### 5.2 Difficulty (0–100)
A function of the top-10 results' strength: mean log(downloads_est), rating counts, and brand terms. Example: `difficulty = 100 · sigmoid(a · mean(log D_top10) + b · share_brand + c)`.
### 5.3 Estimated downloads from a keyword
`D_kw(app) = searches(term) × CTR(rank) × conv`, where searches = g(popularity) is calibrated from ASA impressions shared by opted-in advertisers. CTR(rank) is a decaying curve: about 0.30 at #1, falling to roughly 0.01 by #10.

## 6. PC/console (Steam) units and revenue
- **Review→units ("Boxleiter" method):** `units ≈ reviews × m`, where m varies by release year, price and genre (public analyses put it at roughly 20–60). Fit m from games with publicly disclosed unit sales.
- **Revenue:** units × effective price (time-weighted by discount history) × (1 − refunds ≈ 0.1) × regional pricing factor.
- **Active players:** CCU sampled hourly via `GetNumberOfCurrentPlayers`. DAU ≈ peak CCU × κ (κ ≈ 5–10, by genre). Calibrate with disclosures.
- **Wishlist conversion:** track follower counts (public) as a wishlist proxy, then measure units in the first week ÷ pre-launch followers.

## 7. Advertising: share of voice, impressions and spend
1. **Creative inventory** from ad libraries: creative_id, advertiser, platforms, first_seen, last_seen, format, countries, plus EU reach where disclosed (DSA).
2. **Impression proxy:** `I_a,t = Σ_creatives w_format · active(t) · reach_prior(platform,country)`. Where EU DSA reach is disclosed, use it to fit reach_prior.
3. **SOV** = I_a / Σ I in the category and country.
4. **Spend** = Σ I × CPM(platform, country, format, month) / 1000, using CPM priors from public benchmarks. Fit an overall scale with Meta Ad Library spend ranges where available (political/EU).
5. With a panel later, replace reach_prior with observed impression frequency, debiased by panel weights.

## 8. Classification (apps, games, creatives)
- **App taxonomy:** an embedding model (e.g. an open text-embedding model) over title, subtitle and description, plus screenshot captions from a vision-LLM. A multi-label classifier is trained on about 5k human-labeled apps. Active learning picks the least confident items for review.
- **Game taxonomy (original):** genre → sub-genre → mechanics, theme, art style, monetization, IP flag. Zero-shot an LLM with a strict JSON schema and validate against the label set. Two-annotator agreement (Cohen's κ ≥ 0.75) is required before release.
- **Creatives:** a vision-LLM extracts format, hook, CTA, language (fastText LID on OCR/ASR text), people present and gameplay vs live action. Perceptual hash (pHash/dHash) dedupes near-duplicates.

## 9. Publisher country
Priority rule: (1) DSA trader address on the store listing → (2) Play developer address → (3) a corporate registry match (OpenCorporates/GLEIF) via name and website → (4) developer website WHOIS or ccTLD → (5) primary store-language heuristic. Store `source` and `confidence`.

## 10. Update cadence (targets)
| Data | Cadence |
|---|---|
| Charts | Hourly (iOS feeds), daily for licensed Play data |
| Metadata and reviews | Daily |
| Download and revenue estimates | Daily (t+1), with revisions until t+7 |
| Model retraining | Weekly; α recalibrated daily |
| Ad libraries | Daily |
| Steam CCU | Hourly; reviews daily |
| Panel usage | Daily (t+2), weekly and monthly roll-ups |

## 11. MLOps
- Store features in PostgreSQL (or DuckDB/Parquet in S3 for training). Use MLflow for experiments and the model registry.
- Write `model_version` on every estimate row (see `DATABASE_SCHEMA.md`). Keep revision history so customers see restatements.
- Monitor drift: daily residuals on anchor apps, alerting if MAPE rises more than 20% week over week.
