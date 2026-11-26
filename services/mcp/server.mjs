#!/usr/bin/env node
/**
 * Eshvyn Intelligence MCP server (stdio).
 * Lets Claude (or any MCP client) query your Eshvyn data through the Eshvyn API using a personal API key.
 *
 * Env:
 *   ESHVYN_API_URL  default http://127.0.0.1:8000
 *   ESHVYN_API_KEY  required: create one in Eshvyn → Settings → API keys (starts with esk_)
 *
 * Every tool returns the API's JSON, including provenance labels (observed / estimated / first_party / unavailable).
 */
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";

const BASE = (process.env.ESHVYN_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const KEY = process.env.ESHVYN_API_KEY || "";

export async function callApi(path, { method = "GET", params, body } = {}, fetchImpl = fetch) {
  if (!KEY && !process.env.ESHVYN_MCP_TEST) throw new Error("ESHVYN_API_KEY is not set. Create a key in Eshvyn → Settings → API keys.");
  const url = new URL(BASE + "/api" + path);
  for (const [k, v] of Object.entries(params || {})) {
    if (v === undefined || v === null || v === "") continue;
    (Array.isArray(v) ? v : [v]).forEach((x) => url.searchParams.append(k, String(x)));
  }
  const res = await fetchImpl(url, { method, headers: { Authorization: `Bearer ${KEY}`, "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined });
  const text = await res.text();
  if (!res.ok) throw new Error(`Eshvyn API ${res.status}: ${text.slice(0, 300)}`);
  return text;
}

const asText = (s) => ({ content: [{ type: "text", text: s }] });
const store = z.enum(["google_play", "ios"]).default("google_play");
const country = z.string().regex(/^[a-z]{2}$/).default("pk");

export function buildServer(fetchImpl = fetch) {
  const server = new McpServer({ name: "eshvyn-intelligence", version: "0.1.0" });
  const call = (p, o) => callApi(p, o, fetchImpl);

  server.tool("search_apps_live", "Search Google Play or the App Store live by app/studio name, package ID or store link; results are saved to Eshvyn.",
    { query: z.string().min(2), store, country }, async ({ query, store, country }) =>
      asText(await call("/discover", { method: "POST", body: { query, store, country, kind: "auto" } })));
  server.tool("get_app", "Full profile of an app already in Eshvyn (by Eshvyn app id), with metric provenance.",
    { app_id: z.number().int() }, async ({ app_id }) => asText(await call(`/apps/${app_id}`)));
  server.tool("app_history", "Observed daily history (ratings, install brackets, versions) and change log for an app.",
    { app_id: z.number().int(), days: z.number().int().min(7).max(3650).default(90) }, async ({ app_id, days }) =>
      asText(await call(`/apps/${app_id}/history`, { params: { days } })));
  server.tool("tracked_apps", "My tracked apps and competitors with observed growth and imported actuals (executive dashboard).",
    {}, async () => asText(await call("/dashboard")));
  server.tool("market_overview", "Genre/publisher share of an observed top chart (positions, not downloads).",
    { store, country, chart: z.enum(["free", "grossing", "paid"]).default("free") }, async (a) =>
      asText(await call("/market/overview", { params: a })));
  server.tool("breakout_apps", "Apps that entered or climbed 10+ places in collected charts within N days.",
    { store, country, days: z.number().int().min(1).max(90).default(7) }, async (a) => asText(await call("/market/breakouts", { params: a })));
  server.tool("keyword_positions", "Tracked keywords with my best and competitors' best observed search positions.",
    {}, async () => asText(await call("/aso/keywords")));
  server.tool("game_mechanic_performance", "Game IQ: chart demand vs supply per mechanic/theme/mode/monetization tag.",
    { store, country, scheme: z.enum(["mechanic", "theme", "mode", "monetization"]).default("mechanic") }, async (a) =>
      asText(await call("/gameiq/performance", { params: { ...a, exclude_puzzle: true } })));
  server.tool("game_concepts", "Evidence-ranked non-puzzle game concepts (mechanic × theme) for a 6-month roadmap.",
    { store, country }, async (a) => asText(await call("/gameiq/concepts", { params: { ...a, limit: 30 } })));
  server.tool("pakistan_games", "Games charting in the Pakistan App Store (optionally excluding puzzle).",
    { chart: z.enum(["free", "grossing", "paid"]).default("free"), exclude_puzzle: z.boolean().default(true) }, async (a) =>
      asText(await call("/pakistan/games", { params: a })));
  server.tool("steam_search", "Search Steam live; returns concurrent players, positive reviews, price (no sales/revenue: not public).",
    { query: z.string().min(2) }, async ({ query }) => asText(await call("/steam/search", { method: "POST", body: { query } })));
  return server;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const server = buildServer();
  await server.connect(new StdioServerTransport());
}
