import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { EChart } from "@eshvyn/charts";
import { api, del, post } from "@/lib/api";
import { useUi } from "@/lib/store";
import { fmtInt } from "@/lib/utils";
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Input, Kpi, Notice, PageHeader, Skeleton, TableSkeleton } from "@/components/ui";

function GameRow({ g }: { g: any }) {
  const qc = useQueryClient();
  const track = useMutation({ mutationFn: () => post(`/steam/games/${g.id}/track`, { kind: "competitor" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["steam"] }) });
  const untrack = useMutation({ mutationFn: () => del(`/steam/games/${g.id}/track`), onSuccess: () => qc.invalidateQueries({ queryKey: ["steam"] }) });
  const [tracked, setTracked] = useState(g.tracked_kind);
  const o = g.observed;
  return (
    <tr>
      <td><div className="flex items-center gap-2">{g.header_image && <img src={g.header_image} alt="" className="h-9 w-20 rounded object-cover" />}
        <Link to={`/steam/${g.id}`} className="font-medium hover:underline">{g.name}</Link>{g.app_type && g.app_type !== "game" && <Badge tone="amber">{g.app_type.toUpperCase()}</Badge>}</div></td>
      <td className="text-xs">{(g.developers || []).join(", ") || "—"}</td>
      <td className="text-xs">{(g.genres || []).slice(0, 3).join(", ")}</td>
      <td className="text-xs">{g.is_free ? "Free" : g.price !== null ? `${g.price} ${g.currency}` : "—"}{g.discount_pct ? <Badge tone="green" className="ml-1">-{g.discount_pct}%</Badge> : null}</td>
      <td className="text-right text-xs tabular-nums">{g.app_type === "dlc" ? <span className="text-muted">n/a (DLC)</span> : o.current_players !== null ? fmtInt(o.current_players) : "—"}</td>
      <td className="text-right text-xs tabular-nums">{o.review_positive !== null ? fmtInt(o.review_positive) : "—"}</td>
      <td>{tracked ? <Button size="sm" variant="ghost" onClick={() => { untrack.mutate(); setTracked(null); }}>Untrack</Button>
        : <Button size="sm" onClick={() => { track.mutate(); setTracked("competitor"); }}>Track</Button>}</td>
    </tr>
  );
}

const HEAD = <thead><tr className="text-left text-xs text-muted"><th>Game</th><th>Developer</th><th>Genres</th><th>Price</th><th className="text-right">Players now</th><th className="text-right">Positive reviews</th><th></th></tr></thead>;

export function Steam() {
  const [q, setQ] = useState("");
  const search = useMutation({ mutationFn: (query: string) => post("/steam/search", { query }) });
  const tracked = useQuery({ queryKey: ["steam", "tracked"], queryFn: () => api("/steam/tracked") });
  return (
    <div className="space-y-4">
      <PageHeader title="Steam Intelligence" subtitle="Live Steam search, concurrent players, positive reviews and price history from free public endpoints" />
      <Card className="p-3"><form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (q.trim().length >= 2) search.mutate(q.trim()); }}>
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Game name, Steam app ID or store link" />
        <Button variant="primary" disabled={search.isPending}>{search.isPending ? "Searching Steam…" : "Search live"}</Button></form></Card>
      {search.error && <ErrorState error={search.error} />}
      {search.data && <Card className="overflow-x-auto"><CardHeader title={`Results (${search.data.data.length})`} subtitle="First five results include live details" />
        {search.data.data.length ? <table className="data-table w-full text-sm">{HEAD}<tbody>{search.data.data.map((g: any) => <GameRow key={g.id} g={g} />)}</tbody></table> : <EmptyState title="No Steam apps matched" />}</Card>}
      <SteamLists />
      <Card className="overflow-x-auto"><CardHeader title="Tracked Steam games" subtitle="Refreshed daily with the rest of your data" />
        {tracked.isLoading ? <TableSkeleton rows={3} /> : tracked.data?.data.length ? <table className="data-table w-full text-sm">{HEAD}<tbody>{tracked.data.data.map((g: any) => <GameRow key={g.id} g={g} />)}</tbody></table> : <EmptyState title="No tracked Steam games yet" />}</Card>
      <Notice>Steam doesn't publish unit sales or revenue, and Eshvyn doesn't estimate them. "Players now" is Steam's live concurrent count when collected. "Positive reviews" uses Steam's public recommendation count when the full review summary isn't available.</Notice>
    </div>
  );
}

export function SteamGame() {
  const { id } = useParams();
  const qc = useQueryClient();
  const dark = useUi((s) => s.theme === "dark");
  const g = useQuery({ queryKey: ["steam", "game", id], queryFn: () => api(`/steam/games/${id}`) });
  const refresh = useMutation({ mutationFn: () => post(`/steam/games/${id}/refresh`), onSuccess: () => qc.invalidateQueries({ queryKey: ["steam"] }) });
  const option = useMemo(() => ({ tooltip: { trigger: "axis" }, legend: { bottom: 0 }, grid: { left: 60, right: 50, top: 16, bottom: 40 }, xAxis: { type: "time" },
    yAxis: [{ type: "value", name: "Players" }, { type: "value", name: "Reviews" }],
    series: [{ name: "Players (at collection)", type: "line", data: (g.data?.history ?? []).map((h: any) => [h.date, h.current_players]) },
      { name: "Positive reviews", type: "line", yAxisIndex: 1, data: (g.data?.history ?? []).map((h: any) => [h.date, h.review_positive]) }] }), [g.data]);
  if (g.error) return <ErrorState error={g.error} />;
  if (!g.data) return <Skeleton className="h-64" />;
  const d = g.data;
  return (
    <div className="space-y-4">
      <PageHeader title={d.name} subtitle={<>{(d.developers || []).join(", ")} · {(d.genres || []).join(", ")} · Released {d.release_date || "—"}</>}
        actions={<><Button size="sm" onClick={() => refresh.mutate()} disabled={refresh.isPending}>{refresh.isPending ? "Refreshing…" : "Refresh"}</Button>
          <Button size="sm" asChild><a href={d.store_url} target="_blank" rel="noreferrer">Steam page</a></Button></>} />
      {refresh.error && <ErrorState error={refresh.error} />}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Kpi label="Players now" value={d.observed.current_players !== null ? fmtInt(d.observed.current_players) : "—"} provenance="observed" />
        <Kpi label="Positive reviews" value={d.observed.review_positive !== null ? fmtInt(d.observed.review_positive) : "—"} provenance="observed" hint={d.observed.review_score_desc} />
        <Kpi label="Price" value={d.is_free ? "Free" : d.price !== null ? `${d.price} ${d.currency}` : "—"} provenance="observed" />
        <Kpi label="Units sold" value={<span className="text-sm italic text-muted">Not public</span>} provenance="unavailable" />
        <Kpi label="Revenue" value={<span className="text-sm italic text-muted">Not public</span>} provenance="unavailable" />
      </div>
      <Card><CardHeader title="Observed history" subtitle="One snapshot per day when collected" />
        <div className="p-3">{d.history.length ? <EChart option={option} height={300} dark={dark} /> : <EmptyState title="No snapshots yet" />}</div></Card>
      <Card className="p-4 text-sm">{d.short_description}</Card>
    </div>
  );
}


function SteamLists() {
  const [key, setKey] = useState("coming_soon");
  const q = useQuery({ queryKey: ["steam", "lists"], queryFn: () => api("/steam/lists"), staleTime: 10 * 60_000 });
  const labels: Record<string, string> = { coming_soon: "Upcoming / release calendar", new_releases: "New releases", top_sellers: "Top sellers", specials: "Discounts" };
  return <Card><CardHeader title="Steam store lists" subtitle={q.data?.meta.note ?? "Live from Steam's front page"} actions={<div className="flex gap-1">{Object.entries(labels).map(([k, l]) =>
    <Button key={k} size="sm" variant={k === key ? "primary" : "secondary"} onClick={() => setKey(k)}>{l}</Button>)}</div>} />
    {q.error ? <div className="p-4"><ErrorState error={q.error} /></div> : !q.data ? <TableSkeleton rows={4} /> :
      <div className="grid gap-2 p-3 sm:grid-cols-2 lg:grid-cols-4">{(q.data.data[key] ?? []).map((g: any) => (
        <Link key={g.id} to={`/steam/${g.id}`} className="rounded-lg border border-app p-2 text-xs hover:border-brand-500">
          {g.header_image && <img src={g.header_image} alt="" className="mb-1 h-16 w-full rounded object-cover" />}
          <div className="font-medium">{g.name}</div><div className="text-muted">{g.price !== null && g.price !== undefined ? `${g.price} ${g.currency || ""}` : ""}{g.discount_pct ? ` · -${g.discount_pct}%` : ""}</div></Link>))}
        {!(q.data.data[key] ?? []).length && <p className="text-xs text-muted">Steam returned no items for this list.</p>}</div>}</Card>;
}
