# Implementation Tasks by Milestone

Status keys match FEATURE_MATRIX.json. "Blocker" names the decision or credential needed from Eshvyn Games.

| # | Milestone | Task | Status | Blocker |
|---|---|---|---|---|
| 1.1 | M1 | REA research + evidence | Completed | — |
| 1.2 | M1 | Scaffold, DB, auth, shell, admin | Completed | — |
| 2.1 | M2 | Apple providers + snapshots | Completed | — |
| 2.2 | M2 | Explorer, details, publishers, charts, Pakistan | Completed | — |
| 2.3 | M2 | Scheduled collection (launchd / Celery beat) | Implementing | — |
| 2.4 | M2 | Google Play data | Awaiting Data Provider | Licensed feed purchase approval |
| 2.5 | M2 | Publisher country (DSA / manual) | Blocked | Apple API lacks the field; design a manual-verification flow |
| 3.1 | M3 | App Store Connect / Play Console connectors (own apps) | Awaiting Data Provider | API keys from Eshvyn Games |
| 3.2 | M3 | Download / revenue models with backtests | Not Started | Needs 3.1 or licensed calibration data |
| 3.3 | M3 | Original Game IQ taxonomy + LLM tagging | Not Started | LLM API key |
| 3.4 | M3 | Market size / category / country analysis | Not Started | 3.2 |
| 3.5 | M3 | Opportunity finder + 30-concept roadmap (non-puzzle) | Not Started | 3.2, 3.3 |
| 4.1 | M4 | Keyword ranks (Apple Search API) + ASA popularity | Not Started | Apple Search Ads account for popularity |
| 4.2 | M4 | Creative Explorer (Meta Ad Library, Google ATC, TikTok CCA) | Awaiting Data Provider | Meta developer verification; TikTok application |
| 5.1 | M5 | SDK intelligence (lawful APK/IPA analysis, app-ads.txt) | Not Started | Legal review of APK sourcing |
| 5.2 | M5 | Steam module (Web API, CCU, reviews → units model) | Not Started | Steam Web API key (free) |
| 5.3 | M5 | Live Ops CMS + In-App Events | Not Started | Analyst time |
| 6.x | M6 | Usage, audience, web, retail media, Gen-AI | Awaiting Data Provider | Panel / licensed data; LLM prompt-panel budget |
| 7.1 | M7 | AI assistant (Claude/OpenAI/local) with tool calls over /api, evidence citations | Not Started | LLM key |
| 7.2 | M7 | Developer API docs portal, rate limits, webhooks, MCP server | Not Started | — |
| 7.3 | M7 | Alerts (email/Slack), dashboards, PDF reports, billing architecture | Not Started | SMTP / Slack app |
