# Eshvyn Intelligence MCP server

Lets Claude (Claude Desktop, Claude Code, or any MCP client) query your Eshvyn data. It talks to the Eshvyn API with
a personal API key. It never touches the database directly, and every answer keeps Eshvyn's provenance labels.

## Setup
1. Start Eshvyn (`scripts/dev-api.sh`).
2. In Eshvyn → **Settings → API keys**, create a key (starts with `esk_`). A local key may already be in
   `data/mcp.local.env` (gitignored).
3. Register the server with your MCP client. Claude Code example:
```bash
claude mcp add eshvyn --env ESHVYN_API_URL=http://127.0.0.1:8000 --env ESHVYN_API_KEY=esk_your_key -- node /Users/eshvyngames/Desktop/Eshvyn-Intelligence/services/mcp/server.mjs
```

## Tools
| Tool | What it returns |
|---|---|
| `search_apps_live` | Live Google Play / App Store search by name, package ID or link (saves results) |
| `get_app` | App profile with provenance per metric |
| `app_history` | Daily observed history + change log |
| `tracked_apps` | Executive dashboard: your apps and competitors |
| `market_overview` | Genre/publisher share of an observed top chart |
| `breakout_apps` | New chart entries / 10+ place climbs |
| `keyword_positions` | Tracked keywords: my best vs competitors' best observed positions |
| `game_mechanic_performance` | Game IQ demand/supply per tag |
| `game_concepts` | Evidence-ranked non-puzzle concepts (6-month roadmap) |
| `pakistan_games` | Games charting in the Pakistan App Store |
| `steam_search` | Live Steam search (players, positive reviews, price) |

## Tests
```bash
node --test services/mcp/test.mjs
```
Verified 2026-11-26: a live stdio handshake (initialize → tools/list → `market_overview`) returned real chart data.
