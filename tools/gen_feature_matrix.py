"""Single source of truth for navigation + feature status.

Writes:
  FEATURE_MATRIX.json                                  (repo root; served by /api/features)
  packages/shared/src/navigation.generated.json        (sidebar + feature status pages)

Statuses: Not Started | Researching | Implementing | Awaiting Data Provider | Testing | Completed | Blocked
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NS, IMPL, AWAIT, TEST, DONE, BLOCK = "Not Started", "Implementing", "Awaiting Data Provider", "Testing", "Completed", "Blocked"

# Data provider shorthands
APPLE = "apple_itunes_rss + apple_itunes_lookup"
EST = "Estimation engine (Milestone 3) + calibration data (App Store Connect / licensed)"
GP = "google_play_licensed"
PANEL = "opt_in_panel or licensed usage data"
ADS = "meta_ad_library / google_ads_transparency / tiktok_commercial_content"
STEAM = "steam_web_api"
SDK = "APK/IPA analysis pipeline (lawful sources) + app-ads.txt"
WEB = "Tranco / CrUX / Cloudflare Radar / opt-in extension panel"
LLM = "LLM provider keys (Claude / OpenAI / local)"


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


# (name, route or None, status, data_provider, note)
G = {
    "Workspace": [
        ("Overview", "/", TEST, APPLE, "KPIs, data freshness, sources, PK top games"),
        ("Executive Dashboard", None, NS, APPLE, "Milestone 7"),
        ("My Applications", "/my-apps", TEST, "public stores + user-imported console reports", "Search and add own apps; private organization tracking and validated daily-download CSV imports"),
        ("Live App & Publisher Search", "/search", TEST, "google_play_public / apple_itunes_lookup", "Search names, package IDs and app/developer links; preserves live result order"),
        ("Tracked Competitors", "/competitors", TEST, "public stores", "Search and save competitor apps with live refresh"),
        ("Watchlists", "/watchlists", TEST, APPLE, ""),
        ("Saved Searches", "/saved-searches", TEST, APPLE, "Saved from App Explorer"),
        ("Saved Reports", None, NS, "", "Milestone 7"),
        ("Custom Dashboards", None, NS, "", "Milestone 7"),
        ("Notifications", "/activity", TEST, "", "Collection job + activity feed"),
        ("Alerts", None, NS, "", "Milestone 7 (email/Slack)"),
        ("Recent Activity", "/activity", TEST, "", "Org audit trail"),
    ],
    "Trend Finder": [
        ("Best Clone Bets", "/trends/best", TEST, "Google Play/App Store charts + Steam charts + Roblox discovery lists (public)", "Top 50 new rising free games across sources, ranked by momentum score x Google Play fit"),
        ("Google Play New Free", "/trends/google_play_new", TEST, "Google Play/App Store charts + Steam charts + Roblox discovery lists (public)", "New free games on the Top Free list of every game genre, with download pace from the install counter"),
        ("App Store New Free", "/trends/ios_new", TEST, "Google Play/App Store charts + Steam charts + Roblox discovery lists (public)", "Apple's New Free games feed + genre Top Free lists, new games only"),
        ("Google Play Rising", "/trends/google_play", TEST, "Google Play/App Store charts + Steam charts + Roblox discovery lists (public)", "New games climbing Top Free, with install counter growth"),
        ("App Store Rising", "/trends/ios", TEST, "Google Play/App Store charts + Steam charts + Roblox discovery lists (public)", "New games climbing Top Free; flags ones not on Google Play"),
        ("Steam Rising", "/trends/steam", TEST, "Google Play/App Store charts + Steam charts + Roblox discovery lists (public)", "New Steam releases on top sellers, most played and new releases"),
        ("Roblox Rising", "/trends/roblox", TEST, "Google Play/App Store charts + Steam charts + Roblox discovery lists (public)", "New experiences on Up-and-Coming, Top Trending and Top Playing"),
        ("Trend Shortlist", "/trends/shortlist", TEST, "your team's picks", "Games your team saved as clone candidates, with notes"),
    ],
    "App Intelligence": [
        ("App Explorer", "/apps", TEST, APPLE, "Server-side filters, AND/OR, sort, export, bulk actions"),
        ("App Overview", "/app-intel/overview", TEST, APPLE, "Pick an app: KPIs, store details, description, chart presence"),
        ("App Details", "/app-intel/details", TEST, APPLE, "Pick an app: availability, ratings, monetization, developer, privacy"),
        ("Top Apps", "/apps?sort=rating_count", TEST, APPLE, "Ranked by observed rating count (proxy, not downloads)"),
        ("Top Games", "/apps?is_game=true&sort=rating_count", TEST, APPLE, ""),
        ("Top Publishers", "/publishers", TEST, APPLE, ""),
        ("New Releases", "/apps?sort=release_date", TEST, APPLE, ""),
        ("Trending Apps", "/trending", TEST, APPLE, "Needs >=2 daily snapshots"),
        ("Breakout Apps", None, NS, APPLE, "Needs 30+ days of rank history"),
        ("Downloads", "/apps?sort=downloads", TEST, "Ratings-ratio model v0 on real Apple rating counts (US + PK)", "Estimated, uncalibrated; range + confidence shown"),
        ("Revenue", None, AWAIT, EST, "Shown as 'Insufficient data'"),
        ("Revenue Per Download", "/revenue-per-download", TEST, "appgazers_public + own imports", "30-day revenue ÷ downloads for every app in an observed chart; median by genre; your imported RPI"),
        ("Market Share", "/market-share", TEST, "appgazers_public", "Publisher/app share of estimated 30-day revenue and downloads within a chart; top-3 share, HHI, coverage"),
        ("Category Rankings", "/charts", TEST, APPLE, "Top 100 per category/country"),
        ("Country Rankings", "/charts", TEST, APPLE, ""),
        ("Historical Rankings", "/app-intel/rankings", TEST, APPLE, "Pick an app: rank history per country/category/chart"),
        ("App Update Timeline", "/app-intel/versions", TEST, APPLE, "Pick an app: versions and release notes (daily snapshots)"),
        ("App Metadata", "/app-intel/metadata", TEST, APPLE, "Pick an app: listing metadata"),
        ("App Screenshots", "/app-intel/screenshots", TEST, APPLE, "Pick an app: store screenshots"),
        ("Ratings", "/app-intel/ratings", TEST, APPLE, "Pick an app: rating distribution, per-star counts, ratings by device"),
        ("Reviews", "/app-intel/reviews", TEST, "apple_reviews_rss", "Pick an app: latest ~500 reviews per country"),
        ("Similar Applications", None, NS, APPLE, "Embedding similarity (Milestone 3)"),
        ("Competitor Comparison", "/compare", TEST, APPLE, "Select apps in explorer > Compare"),
        ("SDK Intelligence", "/sdk-intelligence", TEST, "app-ads.txt (IAB) from developer websites", "Ad-network SDK adoption across a chart from developers' app-ads.txt (DIRECT accounts)"),
    ],
    "Store Intelligence": [
        ("Store Overview", "/charts", TEST, APPLE, ""),
        ("Google Play Intelligence", "/apps?store=google_play", TEST, "google_play_public", "Public charts, search, listings, install brackets and recent reviews; country downloads/revenue unavailable"),
        ("Apple App Store Intelligence", "/charts?store=ios", TEST, APPLE, ""),
        ("Top Free Apps", "/charts?chart=free", TEST, APPLE, ""),
        ("Top Paid Apps", "/charts?chart=paid", TEST, APPLE, ""),
        ("Top Grossing Apps", "/charts?chart=grossing", TEST, APPLE, ""),
        ("Top Free Games", "/charts?chart=free&category_id=6014", TEST, APPLE, ""),
        ("Top Grossing Games", "/charts?chart=grossing&category_id=6014", TEST, APPLE, ""),
        ("Category Performance", None, AWAIT, EST, ""),
        ("Country Performance", "/country-performance", TEST, "itunes_lookup per storefront + google_play_rpc per country", "One app across 34 storefronts: listed or not, local ratings/reviews, local chart badge, local release date"),
        ("Market Size", "/market-size", TEST, "appgazers_public", "Estimated 30-day revenue/downloads of today's top-chart games by genre, with coverage"),
        ("Market Growth", "/market-growth", TEST, "public counters + daily market snapshots", "Genre growth from daily Play install counters / iOS ratings, chart turnover, market-size history"),
        ("Download Growth", None, AWAIT, EST, ""),
        ("Revenue Growth", "/revenue-growth", TEST, "observed grossing charts + appgazers_public", "Top Grossing rank risers/fallers with 30-day revenue bands; revenue % change from daily estimate history"),
        ("Publisher Rankings", "/publishers", TEST, APPLE, "By app count / ratings (observed)"),
        ("Custom Market Segments", "/market-segments", TEST, "public store observations", "Saved filter-defined markets: size, charting apps, publishers, genres, estimated revenue"),
        ("Downloads by Acquisition Source", "/acquisition-sources", TEST, "first-party console exports", "Own apps only: Play Console store-listing acquisition / App Store Connect sources CSV import"),
        ("Store Featuring Analysis", "/store-featuring", TEST, "App Store Today page + Google Play home clusters", "Daily capture of editorial placements: sections, apps, days featured, your tracked apps"),
    ],
    "Publisher Intelligence": [
        ("Publisher Explorer", "/publishers", TEST, APPLE, ""),
        ("Publisher Profile", "/publisher-intel/profile", TEST, APPLE, "Pick a publisher: KPIs, revenue & growth, ads, portfolio, categories, competitors, launches"),
        ("Publisher Portfolio", "/publisher-intel/portfolio", TEST, APPLE, "Pick a publisher: every app; Fetch full portfolio pulls the rest from the store"),
        ("Publisher Downloads", "/publisher-intel/downloads", TEST, "public install counters + appgazers_public", "Pick a publisher: lifetime installs (exact counters), 30-day downloads, installs/day"),
        ("Publisher Revenue", "/publisher-revenue", TEST, "appgazers_public", "30-day revenue per publisher from its charting apps; full-portfolio revenue on the profile"),
        ("Publisher Growth", "/publisher-growth", TEST, "public counters + chart positions", "Installs/day or ratings/day, chart positions gained/lost, launches in 90 days"),
        ("Publisher Market Share", "/publisher-market-share", TEST, "chart positions + appgazers_public", "Rank-weighted chart share, positions, top-5 share, HHI, estimated revenue/download share"),
        ("Publisher Countries", "/publisher-countries", TEST, "Google Play DSA address + Google Ads verified advertiser", "Developer HQ countries and which countries' studios own the chart positions; coverage shown"),
        ("Publisher Categories", "/publisher-intel/categories", TEST, APPLE, "Pick a publisher: category mix"),
        ("Top Publisher Applications", "/publisher-intel/top-apps", TEST, APPLE, "Pick a publisher: apps ranked by ratings with installs and best rank"),
        ("Publisher Launch History", "/publisher-intel/launches", TEST, APPLE, "Pick a publisher: release dates and cadence"),
        ("Publisher Competitors", None, NS, APPLE, ""),
        ("Publisher Advertising Activity", "/publisher-ads", TEST, "google_ads_transparency_center", "Verified Google advertiser match, ad counts all-time and per region (30d), formats, last seen"),
        ("Publisher Comparison", None, NS, APPLE, ""),
    ],
    "ASO Intelligence": [(n, None, NS, "Apple Search API + Apple Search Ads popularity", "Milestone 4") for n in [
        "Keyword Explorer", "Keyword Research", "Keyword Suggestions", "Keyword Rankings", "Keyword Ranking History",
        "Keyword Traffic", "Keyword Difficulty", "Keyword Opportunity Score", "Keyword Download Estimates",
        "Competitor Keywords", "Keyword Gap Analysis", "Organic Visibility", "Search Ads Intelligence",
        "Metadata Optimization", "Localization Opportunities", "App Icon Analysis", "Screenshot Analysis",
        "Description Analysis", "ASO Recommendations"]],
    "Advertising Intelligence": [(n, None, AWAIT, ADS, "Milestone 4") for n in [
        "Advertising Overview", "Creative Explorer", "Top Advertisers", "Top Ad Publishers", "Advertising Networks",
        "Image Advertisements", "Video Advertisements", "Playable Advertisements", "Advertising Formats",
        "Creative First Seen", "Creative Last Seen", "Creative Activity Timeline", "Creative Variations",
        "Advertising Impressions", "Share of Voice", "Advertising Spend Estimates", "Advertising Geography",
        "Campaign Trends", "Advertising Placements", "Creative Messaging", "CTA Analysis", "Paid User Acquisition",
        "Creative Comparison", "Creative Bookmarks", "AI Creative Analysis"]],
    "Usage Intelligence": [(n, None, AWAIT, PANEL, "Requires consented panel or licensed usage data") for n in [
        "Usage Overview", "Daily Active Users", "Weekly Active Users", "Monthly Active Users", "DAU/MAU Ratio",
        "Active User Growth", "Session Count", "Session Duration", "Session Frequency", "Time Spent", "D1 Retention",
        "D7 Retention", "D14 Retention", "D30 Retention", "Churn Rate", "Install Base", "Market Penetration",
        "Audience Overlap", "Geographic Usage", "Metro Usage", "Engagement Benchmarking"]],
    "Game IQ": [(n, None, NS, "Original Eshvyn taxonomy + LLM tagging", "Milestone 3") for n in [
        "Game Overview", "Game Explorer", "Game Taxonomy", "Game Genres", "Game Subgenres", "Gameplay Mechanics",
        "Core Gameplay Loops", "Meta Gameplay", "Camera Perspective", "Art Styles", "Game Themes", "Product Models",
        "Progression Systems", "Monetization Models", "Multiplayer Classification", "Game Features",
        "Trending Mechanics", "Emerging Genres", "Game Launches", "Genre Performance", "Subgenre Performance",
        "Market Saturation", "Game Comparison", "Game Opportunity Finder"]],
    "Monetization Intelligence": [(n, None, AWAIT, EST + " / admob_reporting", "Milestone 5") for n in [
        "Monetization Overview", "IAP Revenue", "Paid App Revenue", "Subscription Revenue", "Advertising Revenue",
        "Web Store Revenue", "Gross Consumer Spending", "Estimated Developer Proceeds", "Revenue Per Download", "ARPU",
        "ARPDAU", "Revenue Per Paying User", "Ad Revenue Per User", "Ad Revenue Per Session", "Ad Revenue Per Minute",
        "Ad Impression Estimates", "Ad Network Revenue Distribution", "Monetization Mix", "Monetization Benchmarking",
        "eCPM Analysis"]],
    "Live Ops Intelligence": [(n, None, NS, "Analyst CMS + App Store In-App Events", "Milestone 5") for n in [
        "Live Ops Overview", "Game Event Calendar", "In-Game Events", "Event History", "Promotional Offers",
        "Limited-Time Events", "Seasonal Events", "Battle Pass Analysis", "Reward System Analysis",
        "Game Update Monitoring", "Event Mechanics", "Game Deconstruction", "Event and Revenue Correlation",
        "Live Ops Benchmarking"]],
    "PC & Console": [(n, None, AWAIT if n in ("PlayStation Intelligence", "Xbox Intelligence", "Console Game Explorer")
                      else NS, STEAM if n not in ("PlayStation Intelligence", "Xbox Intelligence", "Console Game Explorer")
                      else "Console store data (licensing TBD)", "Milestone 5") for n in [
        "Steam Intelligence", "PlayStation Intelligence", "Xbox Intelligence", "PC Game Explorer",
        "Console Game Explorer", "Game Sales Estimates", "Premium Revenue Estimates", "Current Game Prices",
        "Historical Pricing", "Discounts", "Estimated Wishlists", "Wishlist Growth", "Wishlist Conversion", "Followers",
        "Reviews (Steam)", "Player Counts", "Concurrent Players", "Average Playtime", "Release Calendar",
        "Developer Rankings", "Publisher Rankings (PC)", "Genre Trends", "Upcoming Games", "Market Analytics"]],
    "Digital Advertising": [(n, None, AWAIT, ADS, "Milestone 6") for n in [
        "Digital Advertising Overview", "Facebook Advertising", "Instagram Advertising", "TikTok Advertising",
        "YouTube Advertising", "Snapchat Advertising", "LinkedIn Advertising", "Display Advertising",
        "CTV and OTT Advertising", "Advertiser Rankings", "Publisher Rankings (Ads)", "Advertising Spend",
        "Impression Estimates", "Advertising Channel Mix", "Share of Voice (Digital)", "Creative Explorer (Digital)",
        "Campaign History", "Programmatic Advertising", "Brand Comparison"]],
    "Audience Intelligence": [(n, None, AWAIT, PANEL, "Milestone 6") for n in [
        "Audience Overview", "Audience Demographics", "Audience Interests", "Audience Segments",
        "Audience Overlap (Audience)", "Cross-App Behavior", "Cross-Platform Behavior", "Competitor Audiences",
        "Advertising Exposure", "Geographic Distribution", "Audience Reach", "Campaign Audience Insights"]],
    "Web Intelligence": [(n, None, AWAIT, WEB, "Milestone 6") for n in [
        "Website Explorer", "Website Overview", "Estimated Website Visits", "Unique Visitors", "Visits Per User",
        "Website Traffic Growth", "Mobile Traffic", "Desktop Traffic", "Referral Sources", "Organic Search Traffic",
        "Paid Search Traffic", "Traffic Geography", "Conversion Paths", "Web and App Comparison",
        "AI Referral Traffic (Web)", "Competitor Website Comparison"]],
    "Retail Media": [(n, None, AWAIT, "Retail media partnership / licensed data", "Milestone 6") for n in [
        "Retail Media Overview", "Retailer Explorer", "Brand Explorer", "Product Advertising",
        "Retail Advertising Creatives", "Onsite Advertising", "Offsite Advertising", "Co-Branded Advertising",
        "Retail Share of Voice", "Retail Search Intelligence", "Brand Comparison (Retail)"]],
    "Generative AI": [(n, None, NS, LLM + " prompt panel", "Milestone 6") for n in [
        "AI Platform Overview", "AI Referral Traffic", "AI Platform Comparison", "AI Brand Visibility",
        "AI Prompt Insights", "AI Category Intelligence", "AI Traffic Trends"]],
    "SDK Intelligence": [(n, None, NS, SDK, "Milestone 5") for n in [
        "SDK Explorer", "SDK Details", "SDK Version Tracking", "SDK Adoption Trends", "SDK Market Share",
        "Apps Using SDK", "SDK Competitor Comparison", "SDK Integration Timeline", "Game Engine Distribution",
        "Mediation Platform Distribution"]],
    "Pakistan Games": [
        ("Pakistani Mobile Games", "/pakistan", TEST, APPLE, "Games charting in the PK App Store"),
        ("Top Downloaded Games", "/pakistan?chart=free", TEST, APPLE, "Top Free rank + PK-store download estimates (EST)"),
        ("Top Revenue Games", "/pakistan?chart=grossing", TEST, APPLE, "By Top Grossing rank"),
        ("Trending Genres", "/pakistan", TEST, APPLE, "Genre mix of charting games"),
        ("Pakistani Game Publishers", None, BLOCK, "DSA trader data / manual verification", "Developer country not in Apple API"),
        ("Pakistani Game Developers", None, BLOCK, "DSA trader data / manual verification", ""),
        ("Fastest Growing Games", None, NS, APPLE, "Needs rank history"),
        ("Recently Released Games", "/apps?ranked_in=pk&is_game=true&sort=release_date", TEST, APPLE, ""),
        ("Emerging Game Studios", None, NS, APPLE, ""),
        ("Successful Advertising Campaigns", None, AWAIT, ADS, ""),
        ("Trending Game Mechanics", None, NS, "Game IQ taxonomy", ""),
        ("Competitor Launch Patterns", None, NS, APPLE, ""),
        ("Monetization Analysis", None, AWAIT, EST, ""),
        ("SDK and Engine Distribution", None, NS, SDK, ""),
        ("Market Opportunity Finder", None, NS, "Game IQ + estimates", ""),
        ("Six-Month Production Roadmap", None, NS, "Opportunity finder + AI", "Up to 30 non-puzzle concepts"),
        ("Competitor Watchlist", "/watchlists", TEST, APPLE, ""),
    ],
    "AI Assistant": [(n, None, NS, LLM, "Milestone 7") for n in [
        "Opportunity Generator", "Roadmap Generator"]],  # Ask Eshvyn and Market Reports turned off by the owner
    "Developer": [
        ("API Keys", "/settings", TEST, "", "Create/revoke personal API keys"),
        ("API Documentation", "http://localhost:8000/docs", TEST, "", "OpenAPI (FastAPI)"),
        ("Webhooks", None, NS, "", "Milestone 7"),
        ("Data Feeds", None, NS, "", "Milestone 7"),
        ("MCP Server", None, NS, "", "Milestone 7"),
        ("API Usage Dashboard", None, NS, "", "Milestone 7"),
    ],
    "Administration": [
        ("Admin Overview", "/admin", TEST, "", "DB stats, freshness, completeness"),
        ("User Management", "/admin/users", TEST, "", ""),
        ("Organization Management", None, NS, "", "Single internal org for now"),
        ("Subscription Management", None, NS, "", "Billing architecture only"),
        ("Data Providers", "/admin/providers", TEST, "", ""),
        ("Data Collection Jobs", "/admin/jobs", TEST, "", "Trigger + monitor"),
        ("Failed Jobs", "/admin/jobs?status=failed", TEST, "", ""),
        ("Feature Flags", "/admin/flags", TEST, "", ""),
        ("Audit Logs", "/admin/audit", TEST, "", ""),
        ("Estimation Model Monitoring", None, NS, "", "Milestone 3"),
        ("Worker Monitoring", None, NS, "", "Celery/Flower in docker"),
    ],
}

# Browser-verified on 2026-11-26 against real Apple data AND covered by backend/frontend tests.
VERIFIED = {
    "Overview", "Watchlists", "Saved Searches", "App Explorer", "App Overview", "App Details", "Top Apps", "Top Games",
    "Top Publishers", "New Releases", "Category Rankings", "Country Rankings", "Historical Rankings", "App Metadata",
    "App Screenshots", "Ratings", "Reviews", "Competitor Comparison", "Store Overview", "Apple App Store Intelligence",
    "Top Free Apps", "Top Paid Apps", "Top Grossing Apps", "Top Free Games", "Top Grossing Games", "Publisher Rankings",
    "Publisher Explorer", "Publisher Profile", "Publisher Portfolio", "Publisher Categories", "Top Publisher Applications",
    "Publisher Launch History", "Pakistani Mobile Games", "Top Downloaded Games", "Top Revenue Games", "Trending Genres",
    "Recently Released Games", "Competitor Watchlist", "Admin Overview", "Data Collection Jobs", "Failed Jobs",
}

# Public-data workflows implemented beyond the original Apple foundation.
PUBLIC_ROUTES = {
    "Keyword Explorer": ("/aso", "Live public keyword results"),
    "Keyword Research": ("/aso", "Live public keyword results and suggestions"),
    "Keyword Suggestions": ("/aso", "Google Play public autocomplete; no volume estimates"),
    "Keyword Rankings": ("/aso", "Observed public search-result positions; not personalized device ranks"),
    "Keyword Ranking History": ("/aso", "Stored hourly observations from user-triggered research"),
    "Similar Applications": ("/app-intel/similar", "Pick an app: Play recommendations enriched with installs/rating/developer, or labeled Apple same-category matches"),
    "Game Explorer": ("/apps?is_game=true", "Filter and compare collected games from both stores"),
    "Game Launches": ("/apps?is_game=true&sort=release_date&order=desc", "Observed release dates, newest first"),
    "Game Comparison": ("/compare", "Select games in Explorer, then compare public metrics and rank history"),
}

# Features implemented in the 2026-11-26 phase-3 build (route, note, data provider, status).
# Status stays TEST until verified in the running app; VERIFIED_P3 promotes browser-verified ones.
OBS = "public store observations"
UPDATES = {
    "Executive Dashboard": ("/dashboard", "Tracked apps: observed growth, install brackets, chart ranks, change feed, imported actuals", OBS),
    "Alerts": ("/alerts", "Rules on observed data (rank moves, rating, versions, install brackets, ratings growth, keyword moves); in-app + optional Slack webhook", OBS),
    "Notifications": ("/alerts", "Redefined: in-app alert notifications with unread count (email needs SMTP)", OBS),
    "Breakout Apps": ("/market", "New chart entries or 10+ place climbs within 7 days (observed charts)", OBS),
    "Category Performance": ("/market", "Redefined: share of observed chart positions by genre/publisher, not downloads", OBS),
    "Keyword Rankings": ("/aso/tracking", "Saved keywords re-checked daily; my best observed position + change", OBS),
    "Keyword Ranking History": ("/aso/tracking", "Position history chart for my apps and competitors per tracked keyword", OBS),
    "Competitor Keywords": ("/aso/tracking", "Best competitor position per tracked keyword", OBS),
    "Keyword Gap Analysis": ("/aso/tracking", "Tracked keywords where competitors appear and my apps don't", OBS),
    "Metadata Optimization": ("/aso/tracking", "Tracked-keyword coverage in title/description of my apps", OBS),
    "Description Analysis": ("/aso/tracking", "Keyword mentions, density and top terms from the public description", OBS),
    "ASO Recommendations": ("/aso/tracking", "Redefined: rule-based coverage suggestions (keyword missing from listing); not algorithm predictions", OBS),
    "Game Overview": ("/game-iq", "Game IQ rules-v1 explorer, performance, concepts, taxonomy", OBS),
    "Game Explorer": ("/game-iq", "Filter collected games by auto-tags (AND), store, charting country, exclude puzzle", OBS),
    "Game Taxonomy": ("/game-iq?tab=taxonomy", "Original taxonomy with phrase lists and tagged-game counts", OBS),
    "Gameplay Mechanics": ("/game-iq?tab=performance", "Mechanic tags with chart demand/supply ratio and examples", OBS),
    "Game Themes": ("/game-iq?tab=performance", "Theme dimension of performance table", OBS),
    "Monetization Models": ("/game-iq?tab=performance", "Redefined: ads/IAP/premium mentioned in public listing text", OBS),
    "Multiplayer Classification": ("/game-iq?tab=performance", "Mode dimension: online multiplayer / offline / single-player from listing text", OBS),
    "Subgenre Performance": ("/game-iq?tab=performance", "Chart presence vs supply per tag (heuristic)", OBS),
    "Genre Performance": ("/market", "Genre share of observed chart positions", OBS),
    "Market Saturation": ("/game-iq?tab=performance", "Redefined: supply share of collected games per tag vs chart share", OBS),
    "Game Opportunity Finder": ("/game-iq?tab=concepts", "Evidence-ranked mechanic×theme concepts (non-puzzle), ≥2 charting examples each", OBS),
    "Steam Intelligence": ("/steam", "Live Steam search, details, concurrent players, positive reviews, price/discount history", "steam_public"),
    "PC Game Explorer": ("/steam", "Search Steam by name/app ID/link and track games", "steam_public"),
    "Current Game Prices": ("/steam", "Price and discount from Steam store API", "steam_public"),
    "Historical Pricing": ("/steam", "Daily snapshots of price/discount for tracked games", "steam_public"),
    "Discounts": ("/steam", "Current discount percent", "steam_public"),
    "Reviews (Steam)": ("/steam", "Positive recommendations (review summary when available)", "steam_public"),
    "Player Counts": ("/steam", "Concurrent players at collection time, daily history", "steam_public"),
    "Concurrent Players": ("/steam", "Steam Web API GetNumberOfCurrentPlayers (no key)", "steam_public"),
    "Fastest Growing Games": ("/market?country=pk", "Breakouts in PK charts (observed)", OBS),
    "Trending Game Mechanics": ("/game-iq?tab=performance", "Mechanic chart presence in PK (demand/supply)", OBS),
    "Market Opportunity Finder": ("/game-iq?tab=concepts", "Concept list from PK charts", OBS),
    "Six-Month Production Roadmap": ("/game-iq?tab=concepts", "Redefined: up to 30 evidence-ranked non-puzzle concepts slotted across 6 months; not AI-generated", OBS),
    "Publisher Comparison": ("/publishers/compare", "Select 2–6 publishers in Publisher Explorer → Compare selected", OBS),
    "Publisher Competitors": ("/publisher-intel/competitors", "Publisher profile → Competing publishers (store-category overlap)", OBS),
    "Localization Opportunities": ("/apps", "App Store app page → Localization gaps vs tracked competitors (Apple languages)", OBS),
    "Emerging Game Studios": ("/pakistan", "Studios charting in PK with a recent first release and ≤15 apps (origin country not public)", OBS),
    "Competitor Launch Patterns": ("/dashboard", "Releases by tracked competitors' studios + publisher launch cadence", OBS),
    "Release Calendar": ("/steam", "Steam coming-soon list (Steam front page)", "steam_public"),
    "Upcoming Games": ("/steam", "Steam coming-soon list", "steam_public"),
    "Game Update Monitoring": ("/dashboard", "Redefined: observed version changes of tracked games (change feed + new-version alerts)", OBS),
    "Estimation Model Monitoring": ("/admin/models", "Model versions, estimate counts by store country, confidence, validation status", ""),
    "Saved Reports": ("/reports", "Redefined: printable competitor report (Print → Save as PDF) from live data; not stored", OBS),
    "Download Growth": ("/app-intel/downloads", "Google Play: installs per day / 7d / 30d / month from the public install counter (worldwide), from the first collection day", OBS),
    "Custom Dashboards": ("/dashboards", "Build/share boards from 11 live widget types (KPIs, tracked apps, installs, metrics, compare, top chart, genre share, breakouts, keywords, alerts, revenue)", OBS),
    "Revenue": ("/revenue", "Competitor revenue = observed Play installs × your own revenue per install (calibrated on your imports); estimated, with range + backtest", OBS),
    "MCP Server": ("/settings", "services/mcp stdio server (11 tools) using an Eshvyn API key", ""),
    "Organic Visibility": ("/aso/tracking", "Observed top-20 keyword visibility score (0–100) across tracked apps & competitors", OBS),
    "Keyword Difficulty": ("/aso", "Observed top-10 SERP competition difficulty (rating counts & title-match saturation); not search volume", OBS),
    "App Icon Analysis": ("/aso/tracking", "Observed icon presence & listing asset audit", OBS),
    "Screenshot Analysis": ("/aso/tracking", "Observed screenshot count benchmarked against same-category leaders", OBS),
}
# Features that need something we don't have (keys, accounts, licensed data, analysts). Kept visible.
EXTERNAL = {
    "SDK Intelligence": "Lawful APK/IPA source (Play doesn't permit APK download) + SDK signature DB",
    "SDK and Engine Distribution": "Lawful APK/IPA source + SDK signature DB",
}
EXTERNAL_GROUPS = {
    "Generative AI": "LLM API keys (Claude/OpenAI) + budget for a daily prompt panel",
    "AI Assistant": "LLM API key (ESHVYN_ANTHROPIC_API_KEY / ESHVYN_OPENAI_API_KEY) or a local LLM",
    "SDK Intelligence": "Lawful APK/IPA source + SDK signature database",
    "Live Ops Intelligence": "Analyst-curated event data (manual capture) or a licensed live-ops feed",
}
# Honest redefinitions of metrics no free/public source provides (kept visible, not hidden).
REDEFINE = {
    "Game Sales Estimates": "Steam does not publish unit sales; Eshvyn will not fabricate them. Needs a licensed dataset.",
    "Premium Revenue Estimates": "Not public; needs licensed data or the developer's own Steamworks reports.",
    "Estimated Wishlists": "Wishlist counts are private to the developer (Steamworks).",
    "Wishlist Growth": "Wishlist counts are private to the developer (Steamworks).",
    "Wishlist Conversion": "Requires private Steamworks data.",
    "Followers": "Community follower counts are not exposed by an official public API.",
    "Average Playtime": "Not published by official public endpoints without per-user data.",
    "Core Gameplay Loops": "Not reliably inferable from listing text; needs human gameplay review.",
    "Meta Gameplay": "Not reliably inferable from listing text; needs human gameplay review.",
    "Camera Perspective": "Needs screenshot/video analysis or human review.",
    "Art Styles": "Needs screenshot analysis (vision model) or human review.",
    "Progression Systems": "Needs gameplay review.",
    "Product Models": "Needs gameplay review.",
}
# Verified in the running app (browser) on 2026-11-26 phase 3 AND covered by tests.
VERIFIED_P3 = {
    "My Applications", "Live App & Publisher Search", "Tracked Competitors", "Executive Dashboard", "Alerts", "Notifications",
    "Category Performance", "Genre Performance", "Keyword Explorer", "Keyword Research", "Keyword Suggestions", "Keyword Rankings", "Keyword Ranking History", "Competitor Keywords",
    "Keyword Gap Analysis", "Organic Visibility", "Keyword Difficulty", "Metadata Optimization", "Description Analysis", "ASO Recommendations", "App Icon Analysis", "Screenshot Analysis",
    "Game Overview", "Game Explorer", "Game Taxonomy", "Gameplay Mechanics", "Game Themes", "Monetization Models",
    "Multiplayer Classification", "Subgenre Performance", "Market Saturation", "Game Opportunity Finder",
    "Steam Intelligence", "PC Game Explorer", "Current Game Prices", "Discounts", "Reviews (Steam)", "Player Counts",
    "Concurrent Players", "Historical Pricing", "Market Opportunity Finder", "Six-Month Production Roadmap",
    "Trending Game Mechanics", "Publisher Comparison", "Publisher Competitors", "Localization Opportunities",
    "Emerging Game Studios", "Competitor Launch Patterns", "Release Calendar", "Upcoming Games", "Saved Reports",
    "Estimation Model Monitoring", "Game Update Monitoring",
}

# ASO Intelligence: every item opens its own page or the exact section (applied after all other overrides).
ASO_FINAL = {
    "Keyword Explorer": ("/aso", "Live public search results, store autocomplete suggestions, traffic, difficulty and opportunity", "public store observations"),
    "Keyword Research": ("/aso", "Live keyword research: results, suggestions, traffic/difficulty/opportunity, recorded positions", "public store observations"),
    "Keyword Suggestions": ("/aso", "Each store's own autocomplete (Google Play suggestion RPC, App Store search hints)", "public store observations"),
    "Keyword Rankings": ("/aso/tracking#rankings", "Saved keywords re-checked daily; my best observed position + change", "public store observations"),
    "Keyword Ranking History": ("/aso/tracking#history", "Position history chart for my apps and competitors per tracked keyword", "public store observations"),
    "Keyword Traffic": ("/aso/traffic", "Estimated 0–100 traffic from autocomplete depth on both stores; not search volume", "store autocomplete (estimated)"),
    "Keyword Difficulty": ("/aso", "Observed top-10 competition (rating counts, title matches), 0–100", "public store observations"),
    "Keyword Opportunity Score": ("/aso/opportunities", "Seed + autocomplete expansions ranked by √(traffic × (100 − difficulty))", "store autocomplete + observed results (estimated)"),
    "Keyword Download Estimates": ("/aso/keyword-downloads", "Own apps: installs per search term from Play Console search-terms report (first-party)", "first-party console exports"),
    "Competitor Keywords": ("/aso/tracking#rankings", "Best competitor position per tracked keyword", "public store observations"),
    "Keyword Gap Analysis": ("/aso/tracking#gap", "Tracked keywords where competitors appear and my apps don't", "public store observations"),
    "Organic Visibility": ("/aso/tracking#visibility", "Observed top-20 keyword visibility score (0–100) across tracked apps & competitors", "public store observations"),
    "Search Ads Intelligence": ("/aso/search-ads", "Keyword top-10 publishers' Google ad activity + your Apple Search Ads / Google Ads search-term results", "google_ads_transparency + first-party reports"),
    "Metadata Optimization": ("/aso/metadata", "Any app: title length vs limit, tracked-keyword coverage, density and positions", "public store observations"),
    "Localization Opportunities": ("/app-intel/localization", "Pick an App Store app: languages competitors support that it doesn't", "public store observations"),
    "App Icon Analysis": ("/aso/icon", "Icon colors, brightness, contrast and distinctiveness vs category leaders (measured from the image)", "public store observations"),
    "Screenshot Analysis": ("/aso/screenshots", "Screenshot count and orientation vs category leaders, with previews", "public store observations"),
    "Description Analysis": ("/aso/description", "Length vs leaders, first line, bullets, top terms, category terms missing", "public store observations"),
    "ASO Recommendations": ("/aso/recommendations", "Prioritised rule-based recommendations from the listing audit; not algorithm predictions", "public store observations"),
}

items, groups = [], []
for gname, rows in G.items():
    g = {"id": slug(gname), "name": gname, "items": []}
    for name, route, status, provider, note in rows:
        if name in PUBLIC_ROUTES:
            route, note = PUBLIC_ROUTES[name]
            status, provider = TEST, "public store observations"
        if name in UPDATES and UPDATES[name]:
            route, note, provider = UPDATES[name]
            status = TEST
        # App Intelligence > SDK Intelligence is the app-ads.txt ad-network view (public); the APK-based group stays external.
        app_ads_sdk = gname == "App Intelligence" and name == "SDK Intelligence"
        if (name in EXTERNAL and not app_ads_sdk) or (gname in EXTERNAL_GROUPS and name not in UPDATES):
            route, status, provider = None, AWAIT, EXTERNAL.get(name) or EXTERNAL_GROUPS[gname]
        if name in REDEFINE and not (gname == "Pakistan Games" and name in ("Pakistani Game Publishers", "Pakistani Game Developers")):
            route, status, note = None, BLOCK, "Redefined: " + REDEFINE[name]
        if gname == "ASO Intelligence" and name in ASO_FINAL:
            route, note, provider = ASO_FINAL[name]
            if status in (NS, AWAIT, BLOCK, IMPL):
                status = TEST
        ad_routes = {'Advertising Overview': 'overview', 'Creative Explorer': 'explorer', 'Top Advertisers': 'advertisers', 'Top Ad Publishers': 'publishers', 'Advertising Networks': 'networks', 'Image Advertisements': 'image', 'Video Advertisements': 'video', 'Playable Advertisements': 'playable', 'Advertising Formats': 'formats', 'Creative First Seen': 'first', 'Creative Last Seen': 'last', 'Creative Activity Timeline': 'timeline', 'Creative Variations': 'variations', 'Advertising Impressions': 'impressions', 'Share of Voice': 'voice', 'Advertising Spend Estimates': 'spend', 'Advertising Geography': 'geography', 'Campaign Trends': 'campaigns', 'Advertising Placements': 'placements', 'Creative Messaging': 'messaging', 'CTA Analysis': 'cta', 'Paid User Acquisition': 'acquisition', 'Creative Comparison': 'comparison', 'Creative Bookmarks': 'bookmarks', 'AI Creative Analysis': 'ai'}
        if gname == "Advertising Intelligence" and name in ad_routes:
            route, status, provider = "/advertising/" + ad_routes[name], TEST, "workspace records / public samples / supplied reports / optional local AI"
            note = "Implemented workspace analysis, not market-wide coverage. Performance needs reports; AI needs a local Ollama model."

        usage_routes = {'Usage Overview': 'overview', 'Daily Active Users': 'dau', 'Weekly Active Users': 'wau', 'Monthly Active Users': 'mau', 'DAU/MAU Ratio': 'stickiness', 'Active User Growth': 'growth', 'Session Count': 'sessions', 'Session Duration': 'duration', 'Session Frequency': 'frequency', 'Time Spent': 'time', 'D1 Retention': 'd1', 'D7 Retention': 'd7', 'D14 Retention': 'd14', 'D30 Retention': 'd30', 'Churn Rate': 'churn', 'Install Base': 'install-base', 'Market Penetration': 'penetration', 'Audience Overlap': 'overlap', 'Geographic Usage': 'geography', 'Metro Usage': 'metro', 'Engagement Benchmarking': 'benchmark'}
        if gname == "Usage Intelligence" and name in usage_routes:
            route, status = "/usage/" + usage_routes[name], TEST
            provider = "public Play install counters" if name in ("Install Base", "Market Penetration") else "first-party analytics import (GameAnalytics / Firebase / Play Console)"
            note = ("Observed public install counters; genre share within this database." if name in ("Install Base", "Market Penetration")
                    else "Needs cross-app user IDs or a consented panel; explained on the page." if name == "Audience Overlap"
                    else "Your own apps' imported analytics; competitors' usage is not estimated.")

        gameiq_routes = {'Game Genres': 'genres', 'Game Subgenres': 'subgenres', 'Game Features': 'features',
                         'Trending Mechanics': 'trending', 'Emerging Genres': 'emerging', 'Core Gameplay Loops': 'core-loops',
                         'Meta Gameplay': 'meta', 'Camera Perspective': 'camera', 'Art Styles': 'art-styles',
                         'Progression Systems': 'progression', 'Product Models': 'product-models'}
        if gname == "Game IQ" and name in gameiq_routes:
            route, status = "/game-iq/" + gameiq_routes[name], TEST
            review = gameiq_routes[name] in ('core-loops', 'meta', 'camera', 'art-styles', 'progression', 'product-models')
            provider = "analyst review (optional local vision suggestion)" if review else "public store observations"
            note = ("Filled by your team's game reviews; distribution covers reviewed games only, never guessed." if review
                    else "Public charts, store genres, release dates and listing text already collected.")

        mon_routes = {'Monetization Overview': 'overview', 'IAP Revenue': 'iap', 'Paid App Revenue': 'paid', 'Subscription Revenue': 'subscription',
                      'Advertising Revenue': 'ads', 'Web Store Revenue': 'web', 'Gross Consumer Spending': 'gross',
                      'Estimated Developer Proceeds': 'proceeds', 'Revenue Per Download': 'rpd', 'ARPU': 'arpu', 'ARPDAU': 'arpdau',
                      'Revenue Per Paying User': 'arppu', 'Ad Revenue Per User': 'ad-arpu', 'Ad Revenue Per Session': 'ad-session',
                      'Ad Revenue Per Minute': 'ad-minute', 'Ad Impression Estimates': 'impressions',
                      'Ad Network Revenue Distribution': 'networks', 'Monetization Mix': 'mix', 'Monetization Benchmarking': 'benchmark',
                      'eCPM Analysis': 'ecpm'}
        if gname == "Monetization Intelligence" and name in mon_routes:
            route, status = "/monetization/" + mon_routes[name], TEST
            provider = "first-party revenue import (AdMob / Play Console / App Store Connect) + public listings, app-ads.txt, AppGazers estimates"
            note = "Your games: imported reports. Competitors: observed listing facts and AppGazers in-app spend bands only; their ad revenue, eCPM and per-user metrics are not estimated."

        lo_routes = {'Live Ops Overview': 'overview', 'Game Event Calendar': 'calendar', 'In-Game Events': 'events', 'Event History': 'history',
                     'Promotional Offers': 'offers', 'Limited-Time Events': 'limited', 'Seasonal Events': 'seasonal',
                     'Battle Pass Analysis': 'battle-pass', 'Reward System Analysis': 'rewards', 'Game Update Monitoring': 'updates',
                     'Event Mechanics': 'mechanics', 'Game Deconstruction': 'deconstruction', 'Event and Revenue Correlation': 'correlation',
                     'Live Ops Benchmarking': 'benchmark'}
        if gname == "Live Ops Intelligence" and name in lo_routes:
            route = "/liveops/" + lo_routes[name]
            status = DONE if name in VERIFIED or name in VERIFIED_P3 else TEST
            provider = ("your team's write-ups + observed facts" if name == "Game Deconstruction"
                        else "App Store In-App Events + Google Play Events & offers (public listings) + daily snapshots and ranks")
            note = ("Observed events from the first collection day on; mechanic/season tags are rules over event text. "
                    "Rank change around events is an association, not cause.")

        pc_routes = {'PlayStation Intelligence': 'playstation', 'Xbox Intelligence': 'xbox', 'Console Game Explorer': 'console-explorer',
                     'Game Sales Estimates': 'sales', 'Premium Revenue Estimates': 'revenue', 'Estimated Wishlists': 'wishlists',
                     'Wishlist Growth': 'wishlist-growth', 'Wishlist Conversion': 'wishlist-conversion', 'Followers': 'followers',
                     'Average Playtime': 'playtime', 'Developer Rankings': 'developers', 'Publisher Rankings (PC)': 'publishers',
                     'Genre Trends': 'genres', 'Market Analytics': 'market'}
        if gname == "PC & Console" and name in pc_routes:
            route, status = "/pc/" + pc_routes[name], TEST
            if name in ("Estimated Wishlists", "Wishlist Growth", "Wishlist Conversion", "Followers", "Average Playtime"):
                provider = "your Steamworks CSV exports (first party) + Xbox most-wishlisted ranks (observed)"
                note = "Wishlists, followers and playtime are private to each developer: shown for your own games; competitors only via public rank signals."
            elif name in ("Game Sales Estimates", "Premium Revenue Estimates"):
                provider = "Steam review counts and prices (observed) x published units-per-review range"
                note = "Estimated band (20-60 units per review), method shown on the page; free-to-play and console games are not estimated."
            else:
                provider = "Steam, Xbox and PlayStation public store charts, captured daily"
                note = "Observed ranks, ratings and prices; the stores publish no sales or player counts for consoles."

        # Session 4: Digital Advertising, Audience, Web, Retail Media, Generative AI, SDK, AI Assistant (+3 Pakistan items).
        s4 = {
            "Digital Advertising": ("/digital-ads/", {'Digital Advertising Overview': 'overview', 'Facebook Advertising': 'facebook', 'Instagram Advertising': 'instagram',
                'TikTok Advertising': 'tiktok', 'YouTube Advertising': 'youtube', 'Snapchat Advertising': 'snapchat', 'LinkedIn Advertising': 'linkedin',
                'Display Advertising': 'display', 'CTV and OTT Advertising': 'ctv', 'Advertiser Rankings': 'advertisers', 'Publisher Rankings (Ads)': 'publishers',
                'Advertising Spend': 'spend', 'Impression Estimates': 'impressions', 'Advertising Channel Mix': 'mix', 'Share of Voice (Digital)': 'sov',
                'Creative Explorer (Digital)': 'creatives', 'Campaign History': 'campaigns', 'Programmatic Advertising': 'programmatic', 'Brand Comparison': 'brands'},
                "public ad libraries (Google Ads Transparency; Meta/TikTok with your key) + your records and imported reports",
                "Channel views over observed ads; spend/impressions only from your reports (CPM scenario is user-set). Not market-wide coverage."),
            "Audience Intelligence": ("/audience/", {'Audience Overview': 'overview', 'Audience Demographics': 'demographics', 'Audience Interests': 'interests',
                'Audience Segments': 'segments', 'Audience Overlap (Audience)': 'overlap', 'Cross-App Behavior': 'cross-app', 'Cross-Platform Behavior': 'cross-platform',
                'Competitor Audiences': 'competitors', 'Advertising Exposure': 'ad-exposure', 'Geographic Distribution': 'geography', 'Audience Reach': 'reach',
                'Campaign Audience Insights': 'campaigns'},
                "first-party breakdown imports (GA4/Firebase, attribution tools, ad platform audience reports)",
                "Your own players' audience; competitors' audiences need a consented panel and are not estimated."),
            "Web Intelligence": ("/web/", {'Website Explorer': 'explorer', 'Website Overview': 'overview', 'Estimated Website Visits': 'visits', 'Unique Visitors': 'visitors',
                'Visits Per User': 'visits-per-user', 'Website Traffic Growth': 'growth', 'Mobile Traffic': 'mobile', 'Desktop Traffic': 'desktop',
                'Referral Sources': 'referrals', 'Organic Search Traffic': 'organic', 'Paid Search Traffic': 'paid', 'Traffic Geography': 'geography',
                'Conversion Paths': 'conversions', 'Web and App Comparison': 'web-vs-app', 'AI Referral Traffic (Web)': 'ai-referrals',
                'Competitor Website Comparison': 'compare'},
                "your web analytics imports (GA4, Plausible, Matomo) + public Tranco top-sites rank",
                "Visits for sites you own; competitor sites get the public Tranco popularity rank only (visits not estimated)."),
            "Retail Media": ("/retail/", {'Retail Media Overview': 'overview', 'Retailer Explorer': 'retailers', 'Brand Explorer': 'brands', 'Product Advertising': 'products',
                'Retail Advertising Creatives': 'creatives', 'Onsite Advertising': 'onsite', 'Offsite Advertising': 'offsite', 'Co-Branded Advertising': 'co-branded',
                'Retail Share of Voice': 'sov', 'Retail Search Intelligence': 'search', 'Brand Comparison (Retail)': 'compare'},
                "retail media report imports (Amazon Ads, Walmart Connect, Instacart, Noon, Daraz...)",
                "Your own retail media reports; competitor brands only where a retailer's report lists them."),
            "Generative AI": ("/genai/", {'AI Platform Overview': 'overview', 'AI Referral Traffic': 'referrals', 'AI Platform Comparison': 'platforms',
                'AI Brand Visibility': 'visibility', 'AI Prompt Insights': 'prompts', 'AI Category Intelligence': 'categories', 'AI Traffic Trends': 'trends'},
                "your prompt panel on free local Ollama models + AI-assistant referrers in your web analytics",
                "Visibility is measured on local open models, not ChatGPT/Gemini; needs Ollama running. Referral traffic needs web analytics import."),
            "SDK Intelligence": ("/sdk/", {'SDK Explorer': 'explorer', 'SDK Details': 'details', 'SDK Version Tracking': 'versions', 'SDK Adoption Trends': 'adoption',
                'SDK Market Share': 'market-share', 'Apps Using SDK': 'apps', 'SDK Competitor Comparison': 'compare', 'SDK Integration Timeline': 'timeline',
                'Game Engine Distribution': 'engines', 'Mediation Platform Distribution': 'mediation'},
                "APK/XAPK/IPA files you upload (scanned locally, file not stored) + 53-SDK signature database",
                "Covers packages your team scans; the app never downloads packages from the stores."),
            "AI Assistant": ("/assistant/", {'Opportunity Generator': 'opportunities', 'Roadmap Generator': 'roadmap'},
                "free local Ollama model over this database's charts, market and Game IQ evidence",
                "Writes only from stored evidence (saved with each answer); needs Ollama running with a text model."),
        }
        if gname in s4 and name in s4[gname][1]:
            prefix, m, provider, note = s4[gname]
            route, status = prefix + m[name], TEST
        pk4 = {"Successful Advertising Campaigns": ("/digital-ads/pk-campaigns", "public ad library samples targeting PK + your imported reports",
                                                    "Ranked by durability (days observed x variants); installs/CPI where you imported reports."),
               "Monetization Analysis": ("/monetization/overview", "public listing facts (IAP/ads) + AppGazers in-app spend bands for PK charts",
                                         "Business-model mix and estimated in-app spend of the PK top charts (defaults to Pakistan)."),
               "SDK and Engine Distribution": ("/sdk/engines?scope=pk", "your package scans linked to games in the PK charts",
                                               "Engines/SDKs of scanned packages that chart in Pakistan.")}
        pk4["Pakistani Game Publishers"] = ("/pakistan/publishers", "Google Play trader (DSA) address + verified advertiser / developer-name matches + your team's reviews",
                                            "Studios based in Pakistan ranked by PK chart presence, Play installs and ratings; candidates to check and a review workflow.")
        pk4["Pakistani Game Developers"] = ("/pakistan/developers", "same country evidence as Publishers + collected release history + your SDK scans",
                                            "Studio directory: age, release cadence, genres, engines. Apple publishes no developer country: App Store-only studios need a review.")
        if gname == "Pakistan Games" and name in pk4:
            route, provider, note = pk4[name]
            status = TEST

        fid = f"{slug(gname)}.{slug(name)}"
        item = {"id": fid, "group": gname, "name": name, "route": route or f"/feature/{fid}", "implemented": bool(route),
                "status": DONE if (route and (name in VERIFIED or name in VERIFIED_P3)) else status,
                "data_provider": provider, "note": note}
        item["bucket"] = {DONE: "working_verified", TEST: "working_needs_verification", AWAIT: "requires_external",
                          BLOCK: "redefined_or_unsupported"}.get(item["status"], "implementable_public")
        g["items"].append(item)
        items.append(item)
    groups.append(g)

counts, buckets = {}, {}
for i in items:
    counts[i["status"]] = counts.get(i["status"], 0) + 1
    buckets[i["bucket"]] = buckets.get(i["bucket"], 0) + 1

(ROOT / "FEATURE_MATRIX.json").write_text(json.dumps(
    {"generated_by": "tools/gen_feature_matrix.py", "status_counts": counts, "bucket_counts": buckets,
     "bucket_definitions": {"working_verified": "Implemented, tested, and verified in the running app",
                            "working_needs_verification": "Implemented with tests; not yet browser-verified end to end",
                            "implementable_public": "Not built yet; possible with free public/local data",
                            "requires_external": "Needs an external account, dataset, panel or paid provider",
                            "redefined_or_unsupported": "Claim not supportable with available data; honest definition in note"},
     "total": len(items), "features": items},
    indent=2))
out = ROOT / "packages/shared/src/navigation.generated.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(groups, indent=1))
TITLES = {"working_verified": "Working and verified", "working_needs_verification": "Working, needs end-to-end verification",
          "implementable_public": "Implementable with public/local data (not built yet)",
          "requires_external": "Requires an external account, dataset or paid provider",
          "redefined_or_unsupported": "Redefined / unsupported claims"}
lines = ["# Feature audit", "", "Generated by `tools/gen_feature_matrix.py`; source of truth is `FEATURE_MATRIX.json`.", "",
         "| Bucket | Count |", "|---|---|"] + [f"| {TITLES[b]} | {buckets.get(b, 0)} |" for b in TITLES] + [""]
for b, title in TITLES.items():
    lines += [f"## {title}", ""]
    for i in items:
        if i["bucket"] == b:
            lines.append(f"- **{i['group']} / {i['name']}**{(' `' + i['route'] + '`') if i['implemented'] else ''}: {i['note'] or i['data_provider'] or '—'}")
    lines.append("")
(ROOT / "docs").mkdir(exist_ok=True)
(ROOT / "docs" / "FEATURE_AUDIT.md").write_text("\n".join(lines))
print(len(items), counts, buckets)
