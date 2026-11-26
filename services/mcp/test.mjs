import { test } from "node:test";
import assert from "node:assert/strict";
process.env.ESHVYN_MCP_TEST = "1";
const { buildServer, callApi } = await import("./server.mjs");

test("callApi builds URL, auth header and surfaces API errors", async () => {
  const seen = [];
  const ok = async (url, init) => { seen.push({ url: String(url), init }); return new Response('{"ok":true}', { status: 200 }); };
  assert.equal(await callApi("/market/overview", { params: { store: "google_play", country: "pk" } }, ok), '{"ok":true}');
  assert.match(seen[0].url, /\/api\/market\/overview\?store=google_play&country=pk$/);
  assert.match(seen[0].init.headers.Authorization, /^Bearer /);
  const bad = async () => new Response('{"detail":"Not authenticated"}', { status: 401 });
  await assert.rejects(() => callApi("/dashboard", {}, bad), /Eshvyn API 401/);
});

test("server registers the documented tools", () => {
  const s = buildServer(async () => new Response("{}"));
  const names = Object.keys(s._registeredTools || {});
  for (const t of ["search_apps_live", "get_app", "app_history", "tracked_apps", "market_overview", "keyword_positions", "game_concepts", "steam_search"])
    assert.ok(names.includes(t), `missing tool ${t}`);
});
