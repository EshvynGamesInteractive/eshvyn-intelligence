# Eshvyn Intelligence: Store Intelligence Section Test Guide

**Purpose:** how every page in the sidebar's **STORE INTELLIGENCE** section (18 items) should work, written so a tester can verify each one and report deviations. Each item has a route, what it shows, numbered test steps and the expected result. A results checklist is at the end.

**App URL:** `http://localhost:5173` (on the host Mac) · **API docs:** `http://localhost:8000/docs`
**Login:** the owner's account. Roles matter for a few steps (marked **member+**): a `viewer` must not see Create / Import / Capture buttons.
**Sample files for upload tests:** `docs/store-intelligence-test-data/`

> Roman Urdu note: har item ke steps order me chalayen, "Expected" se match na ho to us ID ke saath screenshot aur note likh dein (checklist sab se neeche hai).

---

## 0. Global rules (apply to every page)

| Rule | Expected behaviour |
|---|---|
| **Provenance labels** | Every number has a badge: **Observed** (public store data), **Estimated** (model/AppGazers), **First-party** (your imported data), **Unavailable**. A number without a source is a bug. |
| **No invented numbers** | When data doesn't exist the page says why ("Builds daily", "Next day", "Not published", "Couldn't check", "No estimate"). It never shows 0 or a made-up value instead. |
| **Store / country pickers** | Changing Store or Chart country updates the URL (`?store=…&country=…`) and the data. Reloading the page keeps the selection. |
| **Loading / errors** | Grey skeleton bars while loading; a red error box with Retry on failure. A blank white page is a bug. |
| **Dark mode** | Toggle the moon/sun icon: every page stays readable. |
| **Sidebar** | The group header shows **18/18**; every item has a green dot and opens a real page (no "feature not available" page). |
| **Daily collection** | The scheduled collection (09:15) refreshes charts, featuring, market snapshots and estimates. Growth figures need at least two daily runs. |

---

## 1. Store Overview: `/charts`

**Purpose:** entry point to the store charts. **Shows:** store toggle, chart (Free / Paid / Grossing), country, category, snapshot date, ranked table (rank, Δ change, app, category, price, rating, ratings, installs or est. downloads).

| ID | Steps | Expected |
|---|---|---|
| SO-1 | Open from the sidebar | Top Charts loads with the App Store, United States, Overall, Free by default and a "Captured …" timestamp with **Observed**. |
| SO-2 | Look at the **Δ** column | Arrows (↑3, ↓1), "=" or **New** appear for apps compared with the previous daily collection. An empty Δ column on every row (after 2+ collection days) is a bug. |
| SO-3 | Click an app | Opens the app page `/apps/{id}`. |

## 2. Google Play Intelligence: `/apps?store=google_play`

**Purpose:** all collected Google Play apps. **Shows:** App Explorer filtered to Google Play, with installs (worldwide ≥) per app.

| ID | Steps | Expected |
|---|---|---|
| GP-1 | Open | The Store filter shows Google Play; every row says "Google Play"; the total count is shown in the subtitle. |
| GP-2 | Sort by "Play installs (worldwide)" | Largest install brackets first (e.g. 10,000,000,000+). |
| GP-3 | Change Sort to **Release date** | The dropdown shows "Release date", the **Released** column becomes visible, and the newest apps come first. |

## 3. Apple App Store Intelligence: `/charts?store=ios`

| ID | Steps | Expected |
|---|---|---|
| AS-1 | Open | Top Charts with **Apple App Store** selected. |
| AS-2 | Switch category to Games and chart to Grossing | The list changes; ratings and est. downloads (EST) show for App Store apps. Apps without ratings show "—", never "★ 0.00". |

## 4–8. Top Free Apps · Top Paid Apps · Top Grossing Apps · Top Free Games · Top Grossing Games

Routes: `/charts?chart=free`, `?chart=paid`, `?chart=grossing`, `?chart=free&category_id=6014`, `?chart=grossing&category_id=6014`

| ID | Steps | Expected |
|---|---|---|
| TC-1 | Open each of the five items | The chart toggle and category match the item name (Free/Paid/Grossing; Games = category 6014). |
| TC-2 | On Top Paid Apps check Price | Prices are non-zero (e.g. $4.99), never "Free". |
| TC-3 | Switch the store to Google Play on any of them | The Google Play chart loads (category "All games" for game items). |

## 9. Category Performance: `/market`

**Purpose:** who occupies the observed game charts. **Shows:** chart size, top-5 publisher concentration, games released in the last 12 months, median install bracket, genre share and publisher share charts, newest games, **Breakout apps (7 days)**.

| ID | Steps | Expected |
|---|---|---|
| CP-1 | Open with Google Play · Pakistan · Top Free games | KPI cards and both bar charts fill in. |
| CP-2 | Scroll to **Breakout apps** | A list of apps that entered the charts or climbed 10+ places (once two daily collections exist). "No breakouts yet" is only correct if fewer than two collection days exist. |

## 10. Country Performance: `/country-performance` (new)

**Purpose:** one app across 34 storefronts. **Shows:** app picker, then: listed in N/34, local ratings (App Store) or written reviews (Google Play) per country, share, local rating, local **store chart badge** and **local release date** (Google Play) or price/version (App Store), a share-by-country bar chart, and the app's ranks in Eshvyn's own charts.

| ID | Steps | Expected |
|---|---|---|
| CN-1 | Open | A search box and "Your tracked apps" tiles appear. |
| CN-2 | Search "ludo king" and pick the Google Play app | Within ~10 s: Listed in about 33/34, top country **India** (~75% of reviews), chart badges such as "#1 top free board" for several countries, release date per country. Source line: "Google Play web RPC per country (gl)". |
| CN-3 | Click **Pick another app** and pick PUBG MOBILE (App Store, id 1330123889) | Listed in about 28/34 with 6 "Not available"; per-country rating counts (US ≈ 1.6M), price "Free", version shown. |
| CN-4 | Rows with status | **Listed** (green), **Not available** (red) or **Couldn't check** (amber, network failure) — never a blank status. |
| CN-5 | Reload the page | The same app stays selected (`?app=` in the URL); data loads from cache instantly. |

## 11. Market Size: `/market-size` (new)

**Purpose:** estimated 30-day revenue and downloads of the games in today's top charts, by genre. **Shows:** revenue (30d), downloads (30d), games in scope, lifetime installs (Play) or revenue per download (App Store); "By revenue / By downloads" toggle; bar chart; genre table (games estimated/total, revenue, share, downloads, $/download, biggest earners' icons).

| ID | Steps | Expected |
|---|---|---|
| MS-1 | Open (Google Play · Pakistan) | KPI cards filled (e.g. revenue ≈ $400M, ~140 games, 14 genres) with **Estimated** badges and a coverage note "89/142 games estimated (63%)". |
| MS-2 | Click **By downloads** | Bars and table re-sort by downloads. |
| MS-3 | Switch to Apple App Store · United States | Different totals; the 4th card becomes "Revenue per download". |
| MS-4 | Hover a "Biggest earners" icon | Tooltip shows app name and revenue band; clicking opens the app. |

## 12. Market Growth: `/market-growth` (new)

**Purpose:** how fast each genre is growing. **Shows:** installs/day (Play, from public install counters) or ratings/day (App Store, in the chosen country) for the games in today's charts; chart turnover (apps entering/leaving all collected charts); estimated market revenue now and its change; fastest-growing genres chart; genre table.

| ID | Steps | Expected |
|---|---|---|
| MG-1 | Open (Google Play · Pakistan) | "Installs per day" with a date range (e.g. 26 Nov → 27 Nov), chart turnover "N in · M out". |
| MG-2 | Switch to App Store · United States | First card becomes "Ratings per day in US" (≈ 100K+); the genre chart fills (Casual, Puzzle, Action near the top). |
| MG-3 | "Est. revenue change" card on the first day | Shows **Builds daily** with an explanation; the genre table's last column says **Next day**. After the second daily collection it shows a +/- percentage and a revenue-over-time chart appears. |

## 13. Download Growth: `/app-intel/downloads`

**Purpose:** installs per day / 7d / 30d for one app. Opens an app picker, then the app's **History** tab.

| ID | Steps | Expected |
|---|---|---|
| DG-1 | Open, pick a tracked Google Play app | `/apps/{id}?tab=history` opens with the History tab selected; installs per day from the public counter (worldwide), building daily. |
| DG-2 | On the app's header KPIs | "Installs · last 30 days" once 2+ days exist; otherwise "Avg installs / 30 days (since launch)" or the exact lifetime counter with a reason — never "Collecting from today" when a counter is known. |

## 14. Revenue Growth: `/revenue-growth` (new)

**Purpose:** whose revenue is rising or falling. **Shows:** counts of games climbing/falling Top Grossing (observed), median 30-day revenue, games with revenue history; **Rising** and **Falling** tables (grossing move, revenue band, revenue change); "Top Grossing now".

| ID | Steps | Expected |
|---|---|---|
| RG-1 | Open (Google Play · Pakistan) | Source line shows the compared snapshots (e.g. 26 Nov 13:00 → 27 Nov 16:00). Rising/Falling each list games. |
| RG-2 | Rising table | Games that entered show a purple **New** badge first, then climbers with green ↑N. |
| RG-3 | Falling table | Red ↓N, or **Dropped out** for games no longer in the chart (their "Now" is "—"). |
| RG-4 | "Revenue change" column | On day 1: "since 27 Nov" (first observation). From the next daily collection: a +/- percentage. |
| RG-5 | Switch to App Store · United States | Grossing games of the App Store load. |

## 15. Publisher Rankings: `/publishers`

| ID | Steps | Expected |
|---|---|---|
| PR-1 | Open | Publisher table with **Store** badge (Google Play / App Store), apps tracked, total ratings, country. |
| PR-2 | Country column | A flag + code with a tooltip naming the source (Google Play legal address, or "matched to the Google Play developer with the same name"); otherwise "Not published by Apple" / "No address published" — never a bare "Unknown". |
| PR-3 | Sort "Most ratings" | Order changes to total ratings descending. |

## 16. Custom Market Segments: `/market-segments` (new)

**Purpose:** save your own market definition and see its size. **Shows:** segment list; per segment: filter badges, apps in segment, charting now, est. revenue (30d), Play installs or total ratings, publishers, genres chart, apps table.

| ID | Steps | Expected |
|---|---|---|
| SG-1 | **member+** Click **New segment** | A dialog with name, store, price, genres, charting countries, keywords, exclude keywords, minimum ratings, released after, "Games only". |
| SG-2 | Name "Board games charting in Pakistan", Genres "Board", Charting in "pk", click **Preview** | A blue note: "N apps match · N charting · est. revenue $X (30d, K estimated)". (One example segment with these filters was created during development; delete it first or use a different name.) |
| SG-3 | Click **Create segment** | The dialog closes; the segment appears in the list and its report loads (KPIs, publishers, genres, apps). |
| SG-4 | Click **Edit**, add keyword "ludo", Save | Counts shrink to Ludo board games. |
| SG-5 | Invalid input via API: `POST /api/store-intel/segments` with `{"name":"x","filters":{"price":"cheap"}}` | HTTP 422 with a message. |
| SG-6 | Click the trash icon and confirm | The segment disappears. |
| SG-7 | Log in as a viewer | No New / Edit / Delete buttons. |

## 17. Downloads by Acquisition Source: `/acquisition-sources` (new, first-party)

**Purpose:** where your own apps' installs come from. Works only for apps added as **your own** in My Applications (no store publishes this for other developers' apps — the page says so).

Sample files: `docs/store-intelligence-test-data/play_console_acquisition_sample.csv` (Play Console format, 45 days × 4 channels), `app_store_connect_sources_sample.csv` (App Store Connect format), `acquisition_bad_rows_sample.csv` (invalid date on row 3).

> Importing writes data to the chosen app. Use a test/own app you're happy to fill with sample numbers.

| ID | Steps | Expected |
|---|---|---|
| AQ-1 | Open with no own apps | "Add your own app first" with a link to My Applications. |
| AQ-2 | With an own app and no data | The empty state explains the Play Console path (Statistics → Acquisition reports → Store listing acquisition → Export) and the App Store Connect path, and accepted column names. |
| AQ-3 | **member+** Import CSV → choose the Play Console sample → **Check file** | Preview note: 180 rows, 1 Oct → 14 Nov 2026, total downloads, sources (Google Play search largest). Nothing is saved yet. |
| AQ-4 | Click **Import 180 rows** | Dialog closes; KPIs (downloads, top source, sources, best conversion), stacked bar chart by week, and a sources table with share and conversion (downloads ÷ visitors). |
| AQ-5 | Change Group by to Day / Month | Chart buckets change. |
| AQ-6 | Import the App Store Connect sample into an iOS own app | Columns "Source Type / First-time downloads / Product Page Views" are recognised. |
| AQ-7 | Check the bad-rows sample | Red error: "Invalid row 3 …"; nothing imported. |
| AQ-8 | Import the same file twice | Rows are updated, not duplicated (totals stay the same). |

## 18. Store Featuring Analysis: `/store-featuring` (new)

**Purpose:** which apps the stores' editors feature. Captured daily from the **App Store Today** tab and the **Google Play Games / Apps home** pages (US and PK). **Shows:** featured sections, unique apps, games share, your tracked apps featured; each section with its label (e.g. GAMES WE LOVE, OUR FAVORITES, or a Play cluster subtitle), type (in-app event, editorial list, single-app story, home-page cluster) and apps; "Featured by genre"; "Most featured · last 30 days".

| ID | Steps | Expected |
|---|---|---|
| FE-1 | Open (App Store · United States · Today tab) | ~35 sections incl. "GAME OF THE DAY" / "APP OF THE DAY", ~100+ unique apps, **Observed** badge and the capture date. |
| FE-2 | Click **Open on store** on a section | The App Store story opens in a new tab. |
| FE-3 | Switch to Google Play · Pakistan · Games home | Clusters like "Big deals in great games" (label "Time to level up"), "Be the first to play", "Premium play deals", "Popular games" (no label). |
| FE-4 | Switch Surface to Apps home | Different clusters of apps. |
| FE-5 | Track one featured app as a competitor (from its page), come back | That tile is highlighted with a **Competitor** badge and counted in "Your tracked apps featured". |
| FE-6 | **member+** Click **Capture now** | Takes ~1 minute; the day selector keeps one entry per day (recapturing the same day replaces it, no duplicates). |
| FE-7 | After several days | "Most featured · last 30 days" shows days and placements per app (e.g. "5d · 12×"); the Day dropdown lets you open older days. |

---

## Automated tests (for reference)

```bash
.venv/bin/pytest -q tests/backend/test_store_intel.py tests/backend/test_app_intel.py tests/backend/test_store_details.py
```
```bash
npm run test -w @eshvyn/web
```

## Results checklist

| Item | IDs | Pass / Fail | Notes |
|---|---|---|---|
| Store Overview | SO-1…3 | | |
| Google Play Intelligence | GP-1…3 | | |
| Apple App Store Intelligence | AS-1…2 | | |
| Top Free / Paid / Grossing Apps, Top Free / Grossing Games | TC-1…3 | | |
| Category Performance | CP-1…2 | | |
| Country Performance | CN-1…5 | | |
| Market Size | MS-1…4 | | |
| Market Growth | MG-1…3 | | |
| Download Growth | DG-1…2 | | |
| Revenue Growth | RG-1…5 | | |
| Publisher Rankings | PR-1…3 | | |
| Custom Market Segments | SG-1…7 | | |
| Downloads by Acquisition Source | AQ-1…8 | | |
| Store Featuring Analysis | FE-1…7 | | |
