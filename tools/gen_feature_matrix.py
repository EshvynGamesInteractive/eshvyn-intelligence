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
    "App Intelligence": [
        ("App Explorer", "/apps", TEST, APPLE, "Server-side filters, AND/OR, sort, export, bulk actions"),
        ("App Overview", "/apps", TEST, APPLE, "Open any app from the explorer"),
        ("App Details", "/apps", TEST, APPLE, "Open any app from the explorer"),
        ("Top Apps", "/apps?sort=rating_count", TEST, APPLE, "Ranked by observed rating count (proxy, not downloads)"),
        ("Top Games", "/apps?is_game=true&sort=rating_count", TEST, APPLE, ""),
        ("Top Publishers", "/publishers", TEST, APPLE, ""),
        ("New Releases", "/apps?sort=release_date", TEST, APPLE, ""),
        ("Trending Apps", "/trending", TEST, APPLE, "Needs >=2 daily snapshots"),
        ("Breakout Apps", None, NS, APPLE, "Needs 30+ days of rank history"),
        ("Downloads", "/apps?sort=downloads", TEST, "Ratings-ratio model v0 on real Apple rating counts (US + PK)", "Estimated, uncalibrated; range + confidence shown"),
        ("Revenue", None, AWAIT, EST, "Shown as 'Insufficient data'"),
        ("Revenue Per Download", None, AWAIT, EST, ""),
        ("Market Share", None, AWAIT, EST, ""),
        ("Category Rankings", "/charts", TEST, APPLE, "Top 100 per category/country"),
        ("Country Rankings", "/charts", TEST, APPLE, ""),
        ("Historical Rankings", "/apps", TEST, APPLE, "App detail > Rankings tab"),
        ("App Update Timeline", "/apps", TEST, APPLE, "App detail > Versions tab (daily snapshots)"),
        ("App Metadata", "/apps", TEST, APPLE, ""),
        ("App Screenshots", "/apps", TEST, APPLE, ""),
        ("Ratings", "/apps", TEST, APPLE, ""),
        ("Reviews", "/apps", TEST, "apple_reviews_rss", "Latest ~500/country"),
        ("Similar Applications", None, NS, APPLE, "Embedding similarity (Milestone 3)"),
        ("Competitor Comparison", "/compare", TEST, APPLE, "Select apps in explorer > Compare"),
        ("SDK Intelligence", None, NS, SDK, "Milestone 5"),
    ],
    "Store Intelligence": [
        ("Store Overview", "/charts", TEST, APPLE, ""),
        ("Google Play Intelligence", "/apps?store=google_play", TEST, "google_play_public", "Public charts, search, listings, install brackets and recent reviews; country downloads/revenue unavailable"),
        ("Apple App Store Intelligence", "/charts", TEST, APPLE, ""),
        ("Top Free Apps", "/charts?chart=free", TEST, APPLE, ""),
        ("Top Paid Apps", "/charts?chart=paid", TEST, APPLE, ""),
        ("Top Grossing Apps", "/charts?chart=grossing", TEST, APPLE, ""),
        ("Top Free Games", "/charts?chart=free&category_id=6014", TEST, APPLE, ""),
        ("Top Grossing Games", "/charts?chart=grossing&category_id=6014", TEST, APPLE, ""),
        ("Category Performance", None, AWAIT, EST, ""),
        ("Country Performance", None, AWAIT, EST, ""),
        ("Market Size", None, AWAIT, EST, ""),
        ("Market Growth", None, AWAIT, EST, ""),
        ("Download Growth", None, AWAIT, EST, ""),
        ("Revenue Growth", None, AWAIT, EST, ""),
        ("Publisher Rankings", "/publishers", TEST, APPLE, "By app count / ratings (observed)"),
        ("Custom Market Segments", None, NS, APPLE, ""),
        ("Downloads by Acquisition Source", None, AWAIT, EST, ""),
        ("Store Featuring Analysis", None, NS, "App Store editorial collector", ""),
    ],
    "Publisher Intelligence": [
        ("Publisher Explorer", "/publishers", TEST, APPLE, ""),
        ("Publisher Profile", "/publishers", TEST, APPLE, ""),
        ("Publisher Portfolio", "/publishers", TEST, APPLE, "Full portfolio via Lookup refresh"),
        ("Publisher Downloads", "/publishers", TEST, "Ratings-ratio model v0", "Sum of per-app US estimates"),
        ("Publisher Revenue", None, AWAIT, EST, ""),
        ("Publisher Growth", None, AWAIT, EST, ""),
        ("Publisher Market Share", None, AWAIT, EST, ""),
        ("Publisher Countries", None, BLOCK, "DSA trader data / registries", "Apple public API omits developer country"),
        ("Publisher Categories", "/publishers", TEST, APPLE, ""),
        ("Top Publisher Applications", "/publishers", TEST, APPLE, ""),
        ("Publisher Launch History", "/publishers", TEST, APPLE, ""),
        ("Publisher Competitors", None, NS, APPLE, ""),
        ("Publisher Advertising Activity", None, AWAIT, ADS, ""),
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
        "Ask Eshvyn", "Market Reports", "Opportunity Generator", "Roadmap Generator"]],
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
    "Similar Applications": ("/apps", "Open an app's Similar apps tab: Play recommendations or explicitly labeled Apple same-category matches"),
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
    "Publisher Comparison": ("/publishers", "Select 2–6 publishers in Publisher Explorer → Compare selected", OBS),
    "Publisher Competitors": ("/publishers", "Publisher profile → Competing publishers (store-category overlap)", OBS),
    "Localization Opportunities": ("/apps", "App Store app page → Localization gaps vs tracked competitors (Apple languages)", OBS),
    "Emerging Game Studios": ("/pakistan", "Studios charting in PK with a recent first release and ≤15 apps (origin country not public)", OBS),
    "Competitor Launch Patterns": ("/dashboard", "Releases by tracked competitors' studios + publisher launch cadence", OBS),
    "Release Calendar": ("/steam", "Steam coming-soon list (Steam front page)", "steam_public"),
    "Upcoming Games": ("/steam", "Steam coming-soon list", "steam_public"),
    "Game Update Monitoring": ("/dashboard", "Redefined: observed version changes of tracked games (change feed + new-version alerts)", OBS),
    "Estimation Model Monitoring": ("/admin/models", "Model versions, estimate counts by store country, confidence, validation status", ""),
    "Saved Reports": ("/reports", "Redefined: printable competitor report (Print → Save as PDF) from live data; not stored", OBS),
    "Download Growth": ("/apps", "Google Play: installs per day / 7d / 30d / month from the public install counter (worldwide), from the first collection day", OBS),
    "Publisher Countries": None,
    "Custom Dashboards": ("/dashboards", "Build/share boards from 11 live widget types (KPIs, tracked apps, installs, metrics, compare, top chart, genre share, breakouts, keywords, alerts, revenue)", OBS),
    "Revenue": ("/revenue", "Competitor revenue = observed Play installs × your own revenue per install (calibrated on your imports); estimated, with range + backtest", OBS),
    "MCP Server": ("/settings", "services/mcp stdio server (11 tools) using an Eshvyn API key", ""),
}
# Features that need something we don't have (keys, accounts, licensed data, analysts). Kept visible.
EXTERNAL = {
    "Search Ads Intelligence": "Apple Search Ads advertiser account (popularity + bidding data)",
    "App Icon Analysis": "Vision model (LLM API key or local model)",
    "Screenshot Analysis": "Vision model (LLM API key or local model)",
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
    "Keyword Traffic": "Stores don't publish search volume; Apple Search Ads popularity needs an advertiser account.",
    "Keyword Difficulty": "No public ground truth; any score would be invented. Needs Apple Search Ads data.",
    "Keyword Download Estimates": "Requires search volume + conversion ground truth (not public).",
    "Core Gameplay Loops": "Not reliably inferable from listing text; needs human gameplay review.",
    "Meta Gameplay": "Not reliably inferable from listing text; needs human gameplay review.",
    "Camera Perspective": "Needs screenshot/video analysis or human review.",
    "Art Styles": "Needs screenshot analysis (vision model) or human review.",
    "Progression Systems": "Needs gameplay review.",
    "Keyword Opportunity Score": "Needs search volume; a score from positions alone would be invented.",
    "Product Models": "Needs gameplay review.",
}
# Verified in the running app (browser) on 2026-11-26 phase 3 AND covered by tests.
VERIFIED_P3 = {
    "My Applications", "Live App & Publisher Search", "Tracked Competitors", "Executive Dashboard", "Alerts", "Notifications",
    "Category Performance", "Genre Performance", "Keyword Rankings", "Keyword Ranking History", "Competitor Keywords",
    "Keyword Gap Analysis", "Metadata Optimization", "Description Analysis", "ASO Recommendations",
    "Game Overview", "Game Explorer", "Game Taxonomy", "Gameplay Mechanics", "Game Themes", "Monetization Models",
    "Multiplayer Classification", "Subgenre Performance", "Market Saturation", "Game Opportunity Finder",
    "Steam Intelligence", "PC Game Explorer", "Current Game Prices", "Discounts", "Reviews (Steam)", "Player Counts",
    "Concurrent Players", "Historical Pricing", "Market Opportunity Finder", "Six-Month Production Roadmap",
    "Trending Game Mechanics", "Publisher Comparison", "Publisher Competitors", "Localization Opportunities",
    "Emerging Game Studios", "Competitor Launch Patterns", "Release Calendar", "Upcoming Games", "Saved Reports",
    "Estimation Model Monitoring", "Game Update Monitoring",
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
        if name in EXTERNAL or (gname in EXTERNAL_GROUPS and name not in UPDATES):
            route, status, provider = None, AWAIT, EXTERNAL.get(name) or EXTERNAL_GROUPS[gname]
        if name in REDEFINE:
            route, status, note = None, BLOCK, "Redefined: " + REDEFINE[name]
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
