# Eshvyn Intelligence: ASO Intelligence Section Test Guide

**Purpose:** how every page in the sidebar's **ASO INTELLIGENCE** section (19 items) should work, with steps and expected results. Checklist at the end.

**App URL:** `http://localhost:5173` · **Login:** owner account (steps marked **member+** need a non-viewer role).
**Sample files:** `docs/aso-test-data/` (Play Console search terms, Apple Search Ads search terms, a bad file).

> Roman Urdu note: steps order me chalayen; "Expected" se match na ho to ID ke saath screenshot/note likhein. Traffic aur opportunity checks network par chalte hain, is liye 5–60 sec lag sakte hain.

## 0. Global rules
| Rule | Expected |
|---|---|
| Sidebar | Header shows **19/19**; every item opens its own page or scrolls to its exact section (no "feature not available" page). |
| Honesty | Traffic and opportunity are labelled **Estimated** and say "not search volume". Installs per keyword appear only for your own apps (**First-party**). |
| Suggestions | Both stores' suggestions come from the store's own autocomplete (App Store search hints, Google Play suggestions). |

## 1–3, 7. Keyword Explorer · Keyword Research · Keyword Suggestions · Keyword Difficulty: `/aso`
| ID | Steps | Expected |
|---|---|---|
| KR-1 | Search "ludo", App Store, PK | Results list (observed positions), **Suggestions** like "ludo star, ludo titan, ludo king, yalla ludo" (real App Store autocomplete, not words taken from titles). |
| KR-2 | Same row of badges | **Competition Difficulty** x/100, **Traffic** x/100 (≈ 90+ for ludo in PK), **Opportunity** x/100, and a "Related opportunities →" link. |
| KR-3 | Click a suggestion | It is researched immediately. |
| KR-4 | Open `/aso?term=carrom&store=google_play&country=pk` | The research runs automatically for that keyword. |
| KR-5 | "Recorded keyword positions" table | Rows for each time the keyword was checked. |

## 4, 10. Keyword Rankings · Competitor Keywords: `/aso/tracking#rankings`
| ID | Steps | Expected |
|---|---|---|
| RK-1 | Open from the sidebar | Page scrolls to the tracked-keywords table (my best position, change, best competitor). |
| RK-2 | **member+** Track "carrom" (Play, PK) → **Check all now** | Row appears with positions and "Last checked". |

## 5. Keyword Ranking History: `/aso/tracking#history`
| ID | Steps | Expected |
|---|---|---|
| RH-1 | Open | Scrolls to the history card; it says "Click a keyword above…" until you pick one. |
| RH-2 | Click a keyword | Position history chart for your apps and competitors. |

## 6. Keyword Traffic: `/aso/traffic` (new)
| ID | Steps | Expected |
|---|---|---|
| KT-1 | Enter "car parking", PK, **Check traffic** | Within ~15 s two cards (Google Play, App Store) with a score 0–100, a label (Very low…Very high) and how it was found, e.g. "Suggested at position 3 after typing “car” (3 of 11 letters)". |
| KT-2 | Each card's "The store also suggests" | Clickable related searches; clicking one checks it. |
| KT-3 | Enter "zzqx puzzle" | Score 0, "Never suggested by the store's autocomplete". |
| KT-4 | Enter "carrom" (Play, PK) | A non-zero score with "Not suggested on its own, but searches starting with it are…". |
| KT-5 | "Your tracked keywords" table | Score, bar, label and explanation for every tracked keyword in its own store/country. |

## 8. Keyword Opportunity Score: `/aso/opportunities` (new)
| ID | Steps | Expected |
|---|---|---|
| KO-1 | **member+** Seed "carrom", Google Play, PK → **Find opportunities** | After ~1 min: about 12 keywords (seed + autocomplete expansions) with Opportunity, Traffic, Difficulty, top-3 app icons and a "Results" link, sorted by opportunity. The seed is tagged **seed**. |
| KO-2 | KPI cards | Best opportunity keyword with its score; seed traffic and difficulty. |
| KO-3 | Hover Traffic / Difficulty cells | Tooltips explain the traffic finding and top-10 median ratings / title match. |
| KO-4 | Open `/aso/opportunities?seed=ludo&country=pk` | Runs automatically. |

## 9. Keyword Download Estimates: `/aso/keyword-downloads` (new, first-party)
> Importing writes to the selected app. Use a test/own app you're happy to fill with sample numbers.

| ID | Steps | Expected |
|---|---|---|
| KD-1 | Open with no own apps | "Add your own app first". |
| KD-2 | With an own app, no data | Empty state explains the Play Console export path and accepted columns; a note says competitors' keyword downloads aren't public. |
| KD-3 | **member+** Import → choose `play_console_search_terms_sample.csv` → **Check file** | Preview: 7 rows, 7 terms, 17,200 installs, top terms ludo (9,800)…; nothing saved yet. |
| KD-4 | **Import 7 rows** | KPIs (installs from search, terms, top term, top-3 share) and a table: installs, share bar, visitors, conversion (ludo 18.8%), observed position or "Check". |
| KD-5 | Import `search_terms_bad_sample.csv` → Check | Red error "Invalid number or date on row 3"; nothing imported. |
| KD-6 | Import the same file again | Totals don't double (rows are updated). |

## 11. Keyword Gap Analysis: `/aso/tracking#gap` · 12. Organic Visibility: `/aso/tracking#visibility`
| ID | Steps | Expected |
|---|---|---|
| KG-1 | Open each from the sidebar | The page scrolls to "Keyword gaps" / "Organic Visibility". Clicking the other item while on the page scrolls again. |
| KG-2 | Gaps list | Keywords where competitors appear and your apps don't, or "No gaps found". |
| KG-3 | Visibility table | Score /100, top 3/10/20 counts, best chart per tracked app. |

## 13. Search Ads Intelligence: `/aso/search-ads` (new)
| ID | Steps | Expected |
|---|---|---|
| SA-1 | Keyword "ludo", Google Play, PK → **Analyze keyword** | KPIs: keyword traffic, top-10 publishers advertising in PK (x / 10, N checked), paid pressure (share of *checked* publishers running Google ads), your paid installs. |
| SA-2 | Top-10 table | Position, app, publisher, verified advertiser link, ads US/PK (30d), formats; "Not checked yet" / "No verified Google advertiser" / "Name shared by several advertisers" where applicable. |
| SA-3 | **member+** **Check ads for these publishers** | Checks unscanned publishers; if Google limits requests, a note says so (no error page). |
| SA-4 | "Your Search Ads results" → Import `apple_search_ads_search_terms_sample.csv` (report: Apple Search Ads) | The report-info lines at the top are skipped; preview shows 4 terms, 1,995 installs, spend 5,100. After import: paid installs, spend, CPI (≈2.56), and per term impressions, taps, TTR, installs, conversion, spend, CPT, CPI. |
| SA-5 | Click a paid term | It becomes the analyzed keyword above. |

## 14. Metadata Optimization `/aso/metadata` · 16. App Icon Analysis `/aso/icon` · 17. Screenshot Analysis `/aso/screenshots` · 18. Description Analysis `/aso/description` · 19. ASO Recommendations `/aso/recommendations`
One listing audit for **any** app; each item opens it scrolled to its section.

| ID | Steps | Expected |
|---|---|---|
| LA-1 | Open any of the five | App picker: search any collected app, or pick from your apps and competitors. |
| LA-2 | Pick Ludo King (Google Play) | Within ~5–15 s the audit loads and scrolls to the item's section. Header says "compared with N category leaders". |
| LA-3 | Recommendations | Prioritised (high/medium/low) with area (Title, Keywords, Description, Icon, Screenshots). |
| LA-4 | Metadata | Title with length bar vs limit (30) and leaders' median; tracked keywords: in title, description mentions, density, observed position. For a competitor app only keywords it ranks for are checked (the subtitle says which). |
| LA-5 | Description | Words vs leaders' median, lines/bullets/emoji, first line, most used terms, category terms you don't use (no filler words like "world/enjoy"). |
| LA-6 | App icon | Average color swatch, brightness/contrast/saturation, dominant colors, distinctiveness vs leaders (stands out / blends in), closest icon, leaders' icons. |
| LA-7 | Screenshots | Count vs leaders' median, orientation (portrait/landscape) vs leaders, and **visible previews** (no broken images). |
| LA-8 | **Pick another app** | Back to the picker. |

## 15. Localization Opportunities: `/app-intel/localization`
| ID | Steps | Expected |
|---|---|---|
| LO-1 | Open, pick an **App Store** app | Its page opens on Overview with the "Localization gaps" card (languages competitors support that it doesn't). Google Play apps don't show this card (Play doesn't publish supported languages). |

## Related fix to check
| ID | Steps | Expected |
|---|---|---|
| FX-1 | Open any Google Play app's page → Overview | Screenshots now load (previously broken in the browser because the original image URLs aren't served to browsers). |

## Automated tests
```bash
.venv/bin/pytest -q tests/backend/test_aso_intel.py
```

## Results checklist
| Item | IDs | Pass / Fail | Notes |
|---|---|---|---|
| Keyword Explorer / Research / Suggestions / Difficulty | KR-1…5 | | |
| Keyword Rankings / Competitor Keywords | RK-1…2 | | |
| Keyword Ranking History | RH-1…2 | | |
| Keyword Traffic | KT-1…5 | | |
| Keyword Opportunity Score | KO-1…4 | | |
| Keyword Download Estimates | KD-1…6 | | |
| Keyword Gap / Organic Visibility | KG-1…3 | | |
| Search Ads Intelligence | SA-1…5 | | |
| Metadata / Icon / Screenshots / Description / Recommendations | LA-1…8 | | |
| Localization Opportunities | LO-1 | | |
| Screenshot fix | FX-1 | | |
