# Eshvyn Intelligence: Workspace Section Test Guide

**Purpose:** a complete description of how every page in the sidebar's **WORKSPACE** section should work, written so a tester (human or AI, e.g. ChatGPT with browser access) can verify each feature and report deviations.

**App URL (local network):** `http://192.168.100.169:5173` (on the host Mac: `http://localhost:5173`)
**API docs:** `http://localhost:8000/docs` (host Mac only)
**Login:** use the account given to you by the owner. Don't create accounts with real personal data.

---

## 0. Global rules (apply to every page)

| Rule | Expected behaviour |
|---|---|
| **Provenance labels** | Every number carries a badge: **Observed** (public store data), **Estimated** (Eshvyn model), **Licensed** (Appfigures), **First-party** (your imported data), **Unavailable**. A number without a source is a bug. |
| **No invented numbers** | When data doesn't exist, the UI shows a reason ("Insufficient data", "Needs a second daily snapshot", "Import your revenue to enable", "Not public"). It must never show 0 or a made-up value instead. |
| **Organization privacy** | Users only see their own organization's tracked apps, watchlists, saved searches, dashboards, alerts, imports and activity. Public store data (app listings, charts) is shared. |
| **Roles** | `viewer` can look but not change anything; `member` and up can add, track, import and create; `admin`/`owner` also see Administration and can edit any dashboard. |
| **Loading / errors** | Loading shows grey skeleton bars. Failed requests show a red error box with a message (and sometimes Retry). A blank white page is a bug. |
| **Dark mode** | The moon/sun icon in the top bar toggles the theme; every page must stay readable. |
| **Sidebar dots** | Green = working page; amber = waiting for an external data source; grey = planned; red = blocked. |
| **Top bar** | ⌘K / Ctrl+K opens global search; the **Fetch data** button starts a full collection (takes several minutes, shows progress); the bell shows unread alerts. |

---

## 1. Overview: `/`

**Purpose:** home page summary of the database and data collection.

**Shows**
- KPI cards: Apps tracked, Games, Publishers, Rank observations, Reviews, Watchlists (all **Observed** except Watchlists).
- "Data as of …" timestamp (latest chart snapshot).
- **Top free games in Pakistan (App Store):** latest top 5 with icon, name, publisher, genre; link "Pakistan Games →".
- **Data sources:** each provider with status badge (`active`, `awaiting provider`, `disabled`). Link "Manage →" (admins).
- **Recent collection jobs:** id, source, type, records, status, finished time.
- **Build progress:** counts of features by status.

| ID | Steps | Expected |
|---|---|---|
| OV-1 | Open `/` | All sections load within a few seconds; numbers are non-zero once data has been collected. |
| OV-2 | Click an app in "Top free games in Pakistan" | Opens that app's profile page `/apps/{id}`. |
| OV-3 | Click "Pakistan Games →" | Opens `/pakistan`. |
| OV-4 | Compare "Data as of" with the latest job time | Same day as the most recent successful chart collection. |
| OV-5 | Toggle dark mode | Page stays readable. |

---

## 2. Executive Dashboard: `/dashboard`

**Purpose:** one-screen status of **your tracked apps** (My apps + Competitors).

**Shows**
- KPIs: My apps, Competitors, In collected charts now (**Observed**), Unread alerts (links to `/alerts`).
- **Tracked apps table:** App, Tracked as (My app / Competitor), Rating, Ratings, +Ratings 7d, +Ratings 30d, Installs (Play bracket), **Installs day / 7d / 30d**, Best chart rank (with ↑/↓ change), Est. downloads (iOS), **Est. revenue 7d** (competitors), Actual downloads 30d (own apps, imported).
- **Competitor launch patterns (12 months):** releases by your competitors' studios.
- **Recent observed changes:** version updates, install-bracket moves, price changes, renames.

**Correct behaviour of special values**

| Value shown | Meaning (not a bug) |
|---|---|
| `—` in installs day/7d/30d with a tooltip | Not enough daily history yet, or Google hasn't updated that app's counter since the last snapshot. |
| `…` after a number (e.g. `3.2K…`) | Window not fully covered yet (e.g. 7-day figure with only 2 days collected). |
| "n/a (App Store hides installs)" | iOS apps have no public install counter. |
| "Import your revenue" in Est. revenue | The revenue model needs your own revenue import first. |
| "not public" in Actual downloads (competitor) | Competitor actuals are never available. |
| "+Ratings 7d" shows "Nd history" | Fewer than 4 days of snapshots. |

| ID | Steps | Expected |
|---|---|---|
| ED-1 | With 0 tracked apps, open page | Empty state "Nothing tracked yet" with a link to Live search. |
| ED-2 | Track 1 own + 1 competitor app, reopen | Summary shows 1 and 1; both rows appear with correct "Tracked as" badges. |
| ED-3 | Hover an installs cell with `…` or `—` | Tooltip explains coverage or reason. |
| ED-4 | Click an app name | Opens its profile. |
| ED-5 | Unread alerts number | Matches the bell badge count. |

---

## 3. My Applications: `/my-apps`

**Purpose:** your organization's own apps. Add them yourself; no store-console login needed for public data.

**Shows**
- Live search panel (same as section 4) at the top; toggle with "Hide search / Search & add apps".
- Header buttons: **Refresh all tracked**, **Compare (n)**, **Export CSV**, **Excel**.
- Table: checkbox, App, Rating, Lifetime installs / estimate, **Installs day / 7d / 30d**, **Actual downloads · last 30 complete days**, actions (**Refresh**, **Import downloads**, **Untrack**).
- Notice explaining that "My Applications" is a saved list, not proof of ownership.

**Import downloads (first-party data)**
- CSV header: `date,country,downloads` with optional `revenue,currency`
- Example row: `2026-10-01,ww,1520,12.40,USD`
- Rules (each violation must be rejected with a clear message):
  - `date` = YYYY-MM-DD and **in the past** (not today or future)
  - `country` = 2 letters (`ww` = worldwide)
  - `downloads` = non-negative whole number
  - `revenue` = non-negative number (max 4 decimals); `currency` = 3 letters
  - The same date+country twice in one file → rejected
  - Max 10,000 rows
- Flow: paste CSV → **Preview** (rows, countries, date range, total, revenue rows) → **Save**.
- Re-importing a date replaces that day (idempotent). Missing days stay missing, never zero.
- "Actual downloads 30d" shows a total only when **all 30 days** exist; otherwise "X across N/30 imported days (incomplete)".

| ID | Steps | Expected |
|---|---|---|
| MA-1 | Search your studio name in the live search and click "My app" on a result | App appears in the table; success without page reload. |
| MA-2 | Click **Refresh** on a row | Button shows "Refreshing…", then data updates (rating, installs). |
| MA-3 | Click **Refresh all tracked** | Button shows "Refreshing all…"; afterwards a notice "Last bulk refresh: X/Y apps updated" (+ any issues). Clicking again while running is blocked. |
| MA-4 | Import valid CSV (3 days) → Preview | Preview shows rows=3, correct total; Save stores it. |
| MA-5 | Import CSV with future date / negative number / wrong header / duplicate row | Clear 422 error; nothing saved. |
| MA-6 | Import the same CSV twice | No duplicates; totals unchanged. |
| MA-7 | Select 2 apps → **Compare (2)** | Opens `/compare` with both apps. |
| MA-8 | **Export CSV** | Downloads a file whose columns are grouped `observed_*`, `estimated_*`, `actual_*`. Unknown values are blank (never 0). |
| MA-9 | **Untrack** | Row disappears; the app still exists in Eshvyn. |
| MA-10 | Log in as another organization | Your apps and imports are not visible. |

---

## 4. Live App & Publisher Search: `/search`

**Purpose:** search **live** on Google Play or the App Store and add any app (yours or a competitor's).

**Inputs**
- **Live store search:** app name, studio name, Android package ID (e.g. `com.ludo.king`), Apple ID, or a store link (`play.google.com/store/apps/details?id=…`, `…/developer?id=…`, `apps.apple.com/…/id123`).
- **Store:** Google Play / App Store. **Search for:** Apps or studio / Publisher. **Country:** storefront (default PK).

**Shows**
- Info line while searching ("can take 10–30 seconds").
- Result header: count, store, country, fetch time; links to My Applications / Tracked competitors.
- **Publishers** chips found in the results (click → publisher profile).
- Bulk buttons: **Add all results to My Applications**, **Track all as competitors**.
- Results table: App, Rating, Ratings, Lifetime installs / estimate, actions **My app**, **Competitor**, **Refresh details**.
- The first 5 results load full details; others can be refreshed per row.

| ID | Steps | Expected |
|---|---|---|
| LS-1 | Search "Hill Climb Racing" (Play, PK) | Real results with icon, Fingersoft publisher, rating ~4, installs 1,000,000,000+. |
| LS-2 | Search a package ID `com.ludo.king` | Exactly that app first. |
| LS-3 | Paste a Play developer link | Studio's portfolio. |
| LS-4 | Paste `https://localhost/admin?id=1` | Rejected: "Use a play.google.com or apps.apple.com link…". The server must never fetch arbitrary URLs. |
| LS-5 | Search nonsense text | Empty state: "No public results in this storefront…". |
| LS-6 | Click **Competitor** on a result, open `/competitors` | App is listed there. |
| LS-7 | Switch store to App Store and search | iOS results; installs column shows estimates or "n/a" (Apple publishes no installs). |

---

## 5. Tracked Competitors: `/competitors`

Same page component as My Applications with `kind = competitor`. Differences:
- No **Import downloads** button (you can't import competitors' private data).
- Extra column **Est. revenue 7d**: from Appfigures (Licensed) if connected, otherwise from the calibrated model (Estimated) once your own revenue is imported, otherwise "Import your revenue".
- Column "30-day downloads" for competitors = "Not public" / estimates only.
- Notice: competitor monthly downloads and revenue are not public; a lifetime install bracket can't be turned into an exact 30-day figure.

| ID | Steps | Expected |
|---|---|---|
| TC-1 | Add a competitor from search | Appears with rating, installs, installs day/7d/30d (after 2 daily snapshots). |
| TC-2 | Hover Est. revenue | Tooltip shows the formula (installs × revenue per install) and range, or why it's unavailable. |
| TC-3 | Refresh all / Export / Compare / Untrack | Same as MA-3, MA-8, MA-7, MA-9. |

---

## 6. Watchlists: `/watchlists`

**Purpose:** named lists of apps (e.g. "Puzzle rivals"), shared within your organization.

- Left: create watchlist (name + ➕), list of watchlists with app counts.
- Right: selected watchlist's apps (App, Category, Rating, Ratings, **Remove**) and **Delete** (asks for confirmation).
- Add apps from an **app profile → Watch** button, or from **App Explorer** (select rows → "Add to watchlist").

| ID | Steps | Expected |
|---|---|---|
| WL-1 | Create "Test list" | Appears in the left list with count 0 and is selected. |
| WL-2 | Open any app → Watch → choose "Test list" | Count becomes 1; app listed. |
| WL-3 | Add the same app again | No duplicate. |
| WL-4 | Remove app | List updates; count decreases. |
| WL-5 | Delete watchlist → confirm | Watchlist disappears. |
| WL-6 | Another organization | Can't see or open it (404). |

---

## 7. Saved Searches: `/saved-searches`

**Purpose:** reuse App Explorer filter combinations.

- Create one in **App Explorer** (`/apps`): set filters → **Save search** → name it.
- This page lists: Name (link), Filters summary (e.g. `is_game=true · ranked_in=pk · exclude_genre_id=7012`), Created, **Delete**.
- Clicking the name opens `/apps` with exactly those filters applied.

| ID | Steps | Expected |
|---|---|---|
| SS-1 | In /apps filter "Games only" + "Charting in Pakistan" → Save search "PK games" | Listed here with the filter summary. |
| SS-2 | Click "PK games" | Explorer opens with the same filters and the same result count. |
| SS-3 | Delete | Removed from the list. |
| SS-4 | Empty state | "No saved searches. Use 'Save search' in the App Explorer." |

---

## 8. Saved Reports: `/reports`

**Purpose (as built):** a **printable competitor report** generated live from current data. Reports are **not stored**; use **Print / Save PDF** (browser print → Save as PDF).

**Sections**
1. Header: organization name, generation date, sources statement.
2. **Tracked apps:** App, Tracked as, Store, Rating, Ratings, +7d, Installs (Play floor), Best chart rank, Actual downloads 30d (imported).
3. **Pakistan Google Play Top Free games:** top-5 publisher concentration, games released in the last 12 months, genre share.
4. **Tracked keywords:** my best vs best competitor position.
5. **Competitor launches (12 months).**
6. **Recent changes.**
7. Footer: competitor downloads/revenue/usage are not public and not included.

| ID | Steps | Expected |
|---|---|---|
| SR-1 | Open `/reports` | All sections render with current data (or "None observed"). |
| SR-2 | Click **Print / Save PDF** | Browser print dialog; the page header/sidebar is hidden in print; content fits a page width. |
| SR-3 | Check numbers vs Executive Dashboard | Same values. |

---

## 9. Custom Dashboards: `/dashboards`

**Purpose:** build your own boards from live widgets.

**List page**
- **Create empty** (needs a name) or **Create from starter template** (Summary KPIs, Tracked apps, Top chart, Genre share, Latest alerts).
- Cards show name, Team/Private badge, widget count, last update.

**Dashboard page `/dashboards/{id}`**
- View mode: **Edit** (owner/admin only), **Duplicate**, **Delete** (owner/admin, with confirmation).
- Edit mode: rename, **Share with team** checkbox, **Add widget**, per-widget ← → (reorder), width (1/3, 2/3, Full), ⚙ configure, ✕ remove, **Save** / **Cancel**. Nothing is stored until **Save**.

**Widget types (11):** Summary KPIs · Tracked apps table · App installs per day · App metric over time · Compare apps (install counter, 1–6 apps) · Top chart · Genre share of a chart · Breakout apps · Tracked keywords · Latest alerts · App revenue.

**Rules (server-validated):** max 24 widgets; app widgets need an existing app (search in the widget's app picker; apps must already be in Eshvyn, so use Live search first); country = 2 letters; unknown widget types/config keys are rejected or dropped. Shared dashboards are read-only for other members; private ones are invisible to them.

| ID | Steps | Expected |
|---|---|---|
| CD-1 | Create from starter template | Opens in edit mode with 5 widgets showing live data. |
| CD-2 | Add widget → "App installs per day" → search "ludo king" → pick the Play app → Apply → Save | Widget shows Day / 7 days / 30 days and a bar chart; partial windows say "Nd so far". |
| CD-3 | Move a widget right, change width to Full, Save, reload | Order and width persist. |
| CD-4 | Cancel after changes | Changes discarded. |
| CD-5 | Duplicate | New "(copy)" dashboard, Private. |
| CD-6 | Another member of the org opens a **shared** dashboard | Can view, no Edit/Delete buttons. A **private** one returns "not found". |
| CD-7 | Delete → confirm | Back to list; dashboard gone. |
| CD-8 | Try Apply on an app widget without picking an app | Apply button disabled. |

---

## 10. Notifications: `/alerts` (top half)

**Purpose:** in-app alert notifications. (Sidebar "Notifications" and "Alerts" open the same page.)

- List: unread dot, title (links to the app), body, kind badge, Slack delivery badge (if Slack configured), time.
- **Mark all read** clears the unread count; the bell badge updates.
- Bell dropdown (top bar): latest 8 alerts, "All alerts & rules →".

| ID | Steps | Expected |
|---|---|---|
| NO-1 | With no rules/changes | Empty state "No notifications yet". |
| NO-2 | After an alert fires | Appears with unread dot; bell shows count. |
| NO-3 | Mark all read | Unread = 0; bell badge disappears. |

---

## 11. Alerts: `/alerts` (rules)

**Purpose:** rules evaluated automatically after every data refresh (daily 09:15 and Fetch data), on **observed** data for tracked apps and keywords.

**Rule types**

| Condition | Threshold | Fires when |
|---|---|---|
| Chart rank moved by at least N places (7 days) | N ≥ 1 | Best rank changes by ≥ N vs about 7 days ago |
| Store rating dropped below N | 0 < N ≤ 5 | Current rating < N |
| New version released | none | Version string changed between daily snapshots |
| Google Play install bracket increased | none | e.g. 100,000+ → 500,000+ |
| Gained at least N ratings in 7 days | N ≥ 1 | Ratings count growth ≥ N |
| Tracked keyword position moved by at least N places | N ≥ 1 | My app's observed position changed ≥ N between checks |

- App selector: "All tracked apps" or one tracked app (app must be tracked first).
- Rules list with Active checkbox and Delete.
- **Check rules now** evaluates immediately and reports "N new notification(s)".
- Each event notifies **once** (deduplicated); re-checking doesn't duplicate.
- **Slack (optional, admins):** only URLs starting `https://hooks.slack.com/services/` are accepted; others are rejected (security). Email is not available (no SMTP configured).

| ID | Steps | Expected |
|---|---|---|
| AL-1 | Create "New version released" for all tracked apps | Rule appears, Active checked. |
| AL-2 | Rating threshold 9 | Rejected: "Rating threshold must be between 0 and 5." |
| AL-3 | Rule for an untracked app | Rejected: "Track this app first". |
| AL-4 | Check rules now (no changes yet) | "0 new notification(s)" (correct on day one). |
| AL-5 | Untick Active | Rule no longer fires. |
| AL-6 | Slack URL `http://127.0.0.1/x` | Rejected with the Slack-URL message. |

---

## 12. Recent Activity: `/activity`

**Purpose:** what happened recently.

- **Collection jobs:** `#id source · type · N records` + status badge (`succeeded`, `partial`, `failed`, `running`). Interrupted jobs (server restart) show `failed` with "Interrupted" in Admin → Jobs.
- **Organization activity (audit trail):** actions such as `user.login`, `app.track`, `app.untrack`, `downloads.import`, `keyword.track`, `alert.create`, `dashboard.create`, `data.fetch`, with target and time.

| ID | Steps | Expected |
|---|---|---|
| RA-1 | Track an app, then open /activity | `app.track` entry at the top with the app id. |
| RA-2 | Run Fetch data | New jobs appear (`play_charts`, `charts`, `lookup`, `estimates`, …). |
| RA-3 | Another organization | Only sees its own activity. |

---

## 13. Things that are correct (please do NOT report as bugs)

1. **Installs per day/7d/30d are empty for a new app.** They need at least two daily snapshots; history starts the day Eshvyn first collected the app. Opening an app page starts daily tracking automatically.
2. **"Counter not updated by Google".** Google refreshes the public install counter irregularly for some apps; an unchanged counter isn't shown as 0 installs.
3. **No revenue for competitors.** Requires either Appfigures connected (Licensed) or your own revenue imported (calibrated Estimated). No store publishes revenue.
4. **App Store installs show "n/a".** Apple publishes no install counts.
5. **Months before collection started are missing.** Free stores don't publish history.
6. **Publisher country "Unknown".** Not available in public store data.
7. **Fetch data takes 5–20 minutes.** Requests are rate-limited to respect store limits.
8. **Breakouts/Trending empty on day one.** They need snapshots on at least two days.

## 14. How to report a bug

For each issue include: page URL, test ID (e.g. `MA-5`), steps, expected vs actual, screenshot, time, and whether it's reproducible. Note the provenance badge shown next to any wrong number.
