# Eshvyn Intelligence: Publisher Intelligence Section Test Guide

**Purpose:** how every page in the sidebar's **PUBLISHER INTELLIGENCE** section (14 items) should work, with steps and expected results. Checklist at the end.

**App URL:** `http://localhost:5173` · **Login:** owner account (steps marked **member+** need a non-viewer role).

> Roman Urdu note: steps order me chalayen; "Expected" se match na ho to ID ke saath screenshot/note likhein.

## 0. Global rules

| Rule | Expected |
|---|---|
| Sidebar | Header shows **14/14**; every item has a green dot and opens a real page (no "feature not available" page, no plain redirect to the explorer). |
| Provenance | Every number has **Observed** / **Estimated** badges. Missing data shows a reason, never 0. |
| Pickers | Items about one publisher open a **publisher picker** (search, publishers of your tracked apps, biggest publishers); choosing one opens its profile and scrolls to the right section. |
| Countries | Shown as flag + code with a tooltip naming the source; unknown says "Not published by Apple" / "No address published". |

## 1. Publisher Explorer: `/publishers`
| ID | Steps | Expected |
|---|---|---|
| PE-1 | Open | Table with Store badge, apps tracked, total ratings, country. Subtitle shows the publisher count. |
| PE-2 | Type "supercell" in the filter | List narrows. |
| PE-3 | Tick two publishers → **Compare selected** | Opens Publisher Comparison with both. |

## 2. Publisher Profile: `/publisher-intel/profile`
| ID | Steps | Expected |
|---|---|---|
| PP-1 | Open, pick **Playrix** (Google Play) | Profile with KPIs. The 5th KPI is **Play installs · lifetime (exact counters)** ≈ 2.1B, not a "lower bound". |
| PP-2 | **Revenue & growth** card | Revenue 30d (≈ $70M, 4/4 apps estimated), downloads 30d, installs/day with date range, chart positions now and before, launches in 90 days, and the top apps with revenue bands. |
| PP-3 | **Advertising activity** card | Verified advertiser "Playrix" with flag, ad counts all time / US 30d / PK 30d, formats, last seen. The refresh icon re-checks. |
| PP-4 | Open an App Store publisher | KPI shows Est. downloads (US) instead of Play installs; Revenue card still works. |
| PP-5 | Publisher with apps not yet estimated | Button **Estimate N more apps** fetches them (≈1 s each) and updates the card. |

## 3. Publisher Portfolio · 4. Publisher Downloads · 9. Publisher Categories · 10. Top Publisher Applications · 11. Publisher Launch History · 12. Publisher Competitors
Routes: `/publisher-intel/portfolio`, `/downloads`, `/categories`, `/top-apps`, `/launches`, `/competitors`

| ID | Steps | Expected |
|---|---|---|
| PS-1 | Open each item | Picker titled with the item name and a one-line description. |
| PS-2 | Search "king", pick one | Opens `/publishers/{id}#<section>` and scrolls to Portfolio / Revenue & growth (downloads) / Categories / Portfolio (top apps) / Launch history / Competing publishers. If the section is at the bottom of the page it is visible, not necessarily at the top. |
| PS-3 | Portfolio → **Fetch full portfolio** (**member+**) | Job runs; more apps appear for publishers with only charting apps collected. |
| PS-4 | Competing publishers card | Lists publishers with an overlap score, or a reason if none. |

## 5. Publisher Revenue: `/publisher-revenue` (new)
| ID | Steps | Expected |
|---|---|---|
| PRV-1 | Open (Google Play · Pakistan · Games only) | KPIs: revenue of charting publishers (≈ $420M), publishers in charts, top publisher (Playrix), top-10 share; coverage note "N/M apps estimated". |
| PRV-2 | Untick **Games only** | Non-game publishers (e.g. OpenAI, WhatsApp) appear; totals rise. |
| PRV-3 | Table | Rank, publisher with country, apps (est./charting), revenue, share, $/download, top-app icons (hover shows band). Publishers without an estimate say "Not estimated". |

## 6. Publisher Growth: `/publisher-growth` (new)
| ID | Steps | Expected |
|---|---|---|
| PG-1 | Open (Google Play · PK) | Source line shows the counter start date and the two chart runs compared. KPIs: publishers, fastest growing, gaining/losing positions. |
| PG-2 | Table | Installs/day per publisher (e.g. HungryStudio ≈ 1.7M from Block Blast), chart positions and change (+ green / − red / =), launches in 90 days. "Needs 2 days" where a counter has only one day. |
| PG-3 | Sort by **Chart positions gained** / **Launches** | Order changes. |
| PG-4 | Switch to App Store · US | Column becomes **Ratings/day** (US storefront). |

## 7. Publisher Market Share: `/publisher-market-share` (new)
| ID | Steps | Expected |
|---|---|---|
| PM-1 | Open (App Store · US · Top Grossing) | KPIs: chart positions, top-5 share (rank-weighted), HHI with label, apps with revenue estimate. |
| PM-2 | Click each metric button | Bar chart and table re-sort by rank-weighted share, share of positions, revenue share, download share. |
| PM-3 | Chart = All charts | Positions count rises (free + paid + grossing). |

## 8. Publisher Countries: `/publisher-countries` (new)
| ID | Steps | Expected |
|---|---|---|
| PC-1 | Open (both stores · charts in PK) | KPIs: publishers with a known country (≈ 930 / 4,255), top HQ country (US), biggest chart owner in PK, % of chart positions with a known HQ. |
| PC-2 | Chart | "Who owns the PK charts by developer HQ"; subtitle states the % of positions with no published country. |
| PC-3 | Table | Positions, weighted share, publishers and biggest publishers per HQ country; "Not published" row for unknown. |
| PC-4 | Store = App Store | Coverage drops (Apple publishes no country); numbers still shown with the honest unknown row. |

## 13. Publisher Advertising Activity: `/publisher-ads` (new)
| ID | Steps | Expected |
|---|---|---|
| AD-1 | Open (Google Play · PK) | KPIs: publishers scanned / in charts, verified advertisers found, advertising in PK (30d), formats. |
| AD-2 | Table | Per publisher: verified advertiser (link to Google Ads Transparency) with flag, ads all time, US 30d, PK 30d, formats, last seen. Others show "Not scanned yet", "No verified Google advertiser named …", "Several Google advertisers share this name … not matched", or "Google paused requests; retried on the next scan". |
| AD-3 | **member+** Click **Scan top 40 publishers** | Takes ~1–2 min. Afterwards a note: "Scanned N publishers…" or, if Google limits requests, "Google paused requests from this network…" (no error page). Already-scanned publishers (last 7 days) are skipped. |
| AD-4 | Click an advertiser link | Opens its page on adstransparency.google.com. |
| AD-5 | King (Google Play) | Shows "Several Google advertisers share this name" (not a wrong small "king" advertiser with 0 ads). |

## 14. Publisher Comparison: `/publishers/compare` (fixed)
| ID | Steps | Expected |
|---|---|---|
| CM-1 | Open from the sidebar with nothing selected | A search box "Search collected publishers to add" and "Add at least two publishers (0/6 selected)" — not a dead end. |
| CM-2 | Add Playrix and King (Google Play) | Comparison table: store, apps, games, ratings, avg rating, charting apps, **revenue 30d**, **downloads 30d**, **lifetime installs**, **growth per day**, **chart positions now (prev.)**, **Google ads US/PK**, categories, launches by year, latest release. |
| CM-3 | Remove one with × | It disappears; with fewer than 2 the table hides. |
| CM-4 | Reload | The selection stays (`?ids=` in the URL). |

## Automated tests
```bash
.venv/bin/pytest -q tests/backend/test_publisher_intel.py
```

## Results checklist
| Item | IDs | Pass / Fail | Notes |
|---|---|---|---|
| Publisher Explorer | PE-1…3 | | |
| Publisher Profile | PP-1…5 | | |
| Portfolio / Downloads / Categories / Top Apps / Launch History / Competitors | PS-1…4 | | |
| Publisher Revenue | PRV-1…3 | | |
| Publisher Growth | PG-1…4 | | |
| Publisher Market Share | PM-1…3 | | |
| Publisher Countries | PC-1…4 | | |
| Publisher Advertising Activity | AD-1…5 | | |
| Publisher Comparison | CM-1…4 | | |
