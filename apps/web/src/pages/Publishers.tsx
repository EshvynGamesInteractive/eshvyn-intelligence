import { LiveSearch } from "@/components/LiveSearch";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useMutation, useQueries, useQuery, useQueryClient, keepPreviousData } from "@tanstack/react-query";
import { ExternalLink, RefreshCw } from "lucide-react";
import { EChart, pieOption } from "@eshvyn/charts";
import { PublisherAdsCard, PublisherMetricsCard } from "./PublisherIntel";
import { api, post } from "@/lib/api";
import { useUi } from "@/lib/store";
import { flag, fmtDate, fmtInt, fmtPrice } from "@/lib/utils";
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Input, Kpi, MetricValue, PageHeader, Select, Skeleton, TableSkeleton } from "@/components/ui";
import { AppCell, DownloadsCell, PlayInstallsCell, Stars } from "@/components/AppCells";

export function PublisherList() {
  const [sel, setSel] = useState<number[]>([]);
  const navigate = useNavigate();
  const [sp, setSp] = useSearchParams();
  const q = sp.get("q") ?? "";
  const sort = sp.get("sort") ?? "apps";
  const page = Number(sp.get("page") ?? 1);
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); if (k !== "page") n.set("page", "1"); setSp(n, { replace: true }); };
  const { data, isLoading, error } = useQuery({ queryKey: ["publishers", q, sort, page], queryFn: () => api("/publishers", { params: { q, sort, page, page_size: 50 } }), placeholderData: keepPreviousData });
  const pages = data ? Math.ceil(data.meta.total / 50) : 1;
  return (
    <div className="space-y-4">
      <PageHeader actions={<Button size="sm" disabled={sel.length < 2} onClick={() => navigate(`/publishers/compare?${sel.map((x) => "ids=" + x).join("&")}`)}>Compare selected ({sel.length})</Button>} title="Publisher Explorer" subtitle={`${fmtInt(data?.meta.total)} publishers collected from Apple App Store and Google Play`} />
      <LiveSearch initialKind="publisher" />
      <Card className="flex flex-wrap gap-3 p-3">
        <Input className="w-72" placeholder="Filter collected publishers" defaultValue={q} onKeyDown={(e) => e.key === "Enter" && set("q", (e.target as HTMLInputElement).value)} />
        <Select value={sort} onChange={(e) => set("sort", e.target.value)}><option value="apps">Most apps</option><option value="ratings">Most ratings</option><option value="name">Name</option></Select>
      </Card>
      {error && <ErrorState error={error} />}
      <Card className="overflow-hidden">
        {isLoading ? <TableSkeleton /> : (
          <table className="data-table w-full text-sm">
            <thead><tr className="text-left text-xs text-muted"><th></th><th>Publisher</th><th>Store</th><th className="text-right">Apps tracked</th><th className="text-right">Total ratings</th><th>Country</th></tr></thead>
            <tbody>{(data?.data ?? []).map((p: any) => (
              <tr key={p.id}><td><input type="checkbox" aria-label={`Select ${p.name}`} checked={sel.includes(p.id)} onChange={(e) => setSel(e.target.checked ? [...sel, p.id].slice(0, 6) : sel.filter((x: number) => x !== p.id))} /></td><td><Link to={`/publishers/${p.id}`} className="font-medium hover:text-brand-700 hover:underline">{p.name}</Link></td><td><Badge tone={p.store === "google_play" ? "green" : "blue"}>{p.store === "google_play" ? "Google Play" : "App Store"}</Badge></td>
                <td className="text-right tabular-nums">{p.apps}</td><td className="text-right tabular-nums">{fmtInt(p.total_ratings)}</td>
                <td className="text-xs"><PublisherCountry p={p} /></td></tr>
            ))}</tbody>
          </table>
        )}
        <div className="flex items-center justify-between border-t border-app px-3 py-2 text-xs">
          <span>Page {page} of {pages}</span>
          <div className="flex gap-2"><Button size="sm" disabled={page <= 1} onClick={() => set("page", String(page - 1))}>Previous</Button><Button size="sm" disabled={page >= pages} onClick={() => set("page", String(page + 1))}>Next</Button></div>
        </div>
      </Card>
    </div>
  );
}

export function PublisherProfile() {
  const { id } = useParams();
  const qc = useQueryClient();
  const dark = useUi((s) => s.theme === "dark");
  const { data: p, isLoading, error } = useQuery({ queryKey: ["publisher", id], queryFn: () => api(`/publishers/${id}`) });
  const refresh = useMutation({ mutationFn: () => post(`/publishers/${id}/refresh`), onSuccess: () => qc.invalidateQueries({ queryKey: ["publisher", id] }) });
  const [filter, setFilter] = useState<"all" | "games">("all");
  const genres = useMemo(() => (p?.genres ?? []).map(([name, value]: [string, number]) => ({ name, value })), [p]);
  const loaded = !!p;
  useEffect(() => {  // deep links from the Publisher Intelligence pickers (#portfolio, #revenue, #launches …)
    if (!loaded || !window.location.hash) return;
    // run again after the revenue/ads cards have loaded, since they push the sections down
    const go = () => document.getElementById(window.location.hash.slice(1))?.scrollIntoView({ behavior: "smooth", block: "start" });
    const timers = [400, 1500, 3000].map((ms) => setTimeout(go, ms));
    return () => timers.forEach(clearTimeout);
  }, [loaded, id]);
  if (error) return <ErrorState error={error} />;
  if (isLoading || !p) return <Skeleton className="h-64" />;
  const apps = p.apps.filter((a: any) => filter === "all" || a.is_game);
  return (
    <div className="space-y-4">
      <PageHeader title={p.name} subtitle={<>{p.store === "google_play" ? "Google Play developer" : "Apple developer ID"} {p.external_id}{p.seller_name && ` · Seller: ${p.seller_name}`} · Country: <PublisherCountry p={p} /></>}
        actions={<>
          <Button size="sm" onClick={() => refresh.mutate()} disabled={refresh.isPending}><RefreshCw size={14} className={refresh.isPending ? "animate-spin" : ""} />Fetch full portfolio</Button>
          {p.store_url && <Button size="sm" asChild><a href={p.store_url} target="_blank" rel="noreferrer"><ExternalLink size={14} />{p.store === "google_play" ? "Google Play" : "App Store"}</a></Button>}
          {p.website && <Button size="sm" asChild><a href={p.website} target="_blank" rel="noreferrer"><ExternalLink size={14} />Website</a></Button>}
        </>} />
      {refresh.error && <ErrorState error={refresh.error} />}
      {refresh.data?.job.error && <p className="text-sm text-red-600">{refresh.data.job.error}</p>}
      {refresh.data && <p className="text-xs text-muted">Portfolio job #{refresh.data.job.id}: {refresh.data.job.status}, {refresh.data.job.records} apps.</p>}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Kpi label="Apps tracked" value={p.summary.apps} provenance="observed" />
        <Kpi label="Games" value={p.summary.games} provenance="observed" />
        <Kpi label="Total ratings" value={fmtInt(p.summary.total_ratings)} provenance="observed" />
        <Kpi label="Charting apps" value={p.summary.charting_apps} provenance="observed" />
        {p.store === "google_play" ? <PlayInstallsKpi id={id!} summary={p.summary} /> : <Kpi label="Est. downloads (lifetime, US)" value={<DownloadsCell m={p.summary.downloads_lifetime} />} provenance={p.summary.downloads_lifetime.provenance} />}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
        <PublisherMetricsCard id={id!} store={p.store} />
        <Card id="portfolio" className="overflow-hidden">
          <CardHeader title="Portfolio" actions={<Select className="h-8 text-xs" value={filter} onChange={(e) => setFilter(e.target.value as any)}><option value="all">All apps</option><option value="games">Games only</option></Select>} />
          {apps.length === 0 ? <EmptyState title="No apps" /> : (
            <div className="max-h-[520px] overflow-auto">
              <table className="data-table w-full text-sm">
                <thead><tr className="text-left text-xs text-muted"><th>App</th><th>Category</th><th>Rating</th><th className="text-right">Ratings</th><th>{p.store === "google_play" ? "Installs (worldwide, ≥)" : "Est. downloads"}</th><th>Price</th><th>Released</th><th>Best rank</th></tr></thead>
                <tbody>{apps.map((a: any) => (
                  <tr key={a.id}><td><AppCell a={a} size={28} /></td><td className="text-xs">{a.primary_genre}</td><td className="text-xs"><Stars v={a.rating} /></td>
                    <td className="text-right text-xs tabular-nums">{fmtInt(a.rating_count)}</td><td>{a.store === "google_play" ? <PlayInstallsCell m={a.play_installs} /> : <DownloadsCell m={a.downloads_lifetime} />}</td><td className="text-xs">{fmtPrice(a.price, a.currency)}</td>
                    <td className="text-xs">{fmtDate(a.release_date)}</td><td className="text-xs">{a.best_rank_ever ? <Badge tone="teal">#{a.best_rank_ever}</Badge> : "—"}</td></tr>
                ))}</tbody>
              </table>
            </div>
          )}
        </Card>
        </div>
        <div className="space-y-4">
          <PublisherAdsCard id={id!} />
          <Card id="categories"><CardHeader title="Categories" /><div className="p-3">{genres.length ? <EChart option={pieOption(genres)} height={220} dark={dark} /> : <EmptyState title="No data" />}</div></Card>
          <PublisherCompetitors id={id!} />
          <LaunchPattern id={id!} />
          <Card id="launches">
            <CardHeader title="Launch history" />
            <ul className="max-h-64 space-y-1 overflow-y-auto p-4 text-xs">
              {p.launch_history.slice().reverse().map((l: any) => <li key={l.id} className="flex justify-between gap-2"><Link to={`/apps/${l.id}`} className="truncate hover:underline">{l.name}</Link><span className="text-muted">{fmtDate(l.release_date)}</span></li>)}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
}


function PublisherCompetitors({ id }: { id: string }) {
  const q = useQuery({ queryKey: ["pub-competitors", id], queryFn: () => api(`/publishers/${id}/competitors`) });
  return <Card id="competitors"><CardHeader title="Competing publishers" subtitle={q.data?.meta?.basis ?? "Same store categories"} />
    <ul className="max-h-64 space-y-1 overflow-y-auto p-4 text-xs">{(q.data?.data ?? []).map((c: any) => <li key={c.id} className="flex justify-between gap-2"><Link className="truncate hover:underline" to={`/publishers/${c.id}`}>{c.name}</Link><span className="text-muted">overlap {c.overlap_score}</span></li>)}
      {q.data && !q.data.data.length && <li className="text-muted">{q.data.meta?.message ?? "No overlapping publishers collected yet."}</li>}</ul></Card>;
}

function LaunchPattern({ id }: { id: string }) {
  const q = useQuery({ queryKey: ["pub-launches", id], queryFn: () => api(`/publishers/${id}/launches`) });
  const d = q.data;
  return <Card><CardHeader title="Launch pattern" subtitle="From release dates of collected apps" />
    {d ? <div className="space-y-1 p-4 text-xs"><div>Launches: <b>{d.launches}</b> · last: <b>{d.last_launch ? fmtDate(d.last_launch) : "—"}</b> · median gap: <b>{d.median_days_between_launches ?? "—"} days</b></div>
      <div className="text-muted">Recent months: {d.by_month.slice(-8).map(([m, n]: any) => `${m} (${n})`).join(", ") || "—"}</div></div> : <div className="p-4 text-xs text-muted">Loading…</div>}</Card>;
}

export function PublisherCompare() {
  const [sp, setSp] = useSearchParams();
  const ids = sp.getAll("ids");
  const [q, setQ] = useState("");
  const setIds = (next: string[]) => { const n = new URLSearchParams(); next.slice(0, 6).forEach((i) => n.append("ids", i)); setSp(n, { replace: true }); };
  const found = useQuery({ queryKey: ["pubs-find", q], queryFn: () => api<any>("/publishers", { params: { q, page_size: 8 } }), enabled: q.trim().length >= 2 });
  const cmp = useQuery({ queryKey: ["pub-compare", ids], queryFn: () => api("/publishers-compare", { params: { ids } }), enabled: ids.length >= 2 });
  const metrics = useQueries({ queries: ids.map((id) => ({ queryKey: ["pub-metrics", id], queryFn: () => api(`/publisher-intel/${id}/metrics`) })) });
  const ads = useQueries({ queries: ids.map((id) => ({ queryKey: ["pub-ads-one", id], queryFn: () => api(`/publisher-intel/${id}/ads`), staleTime: 10 * 60_000 })) });
  const byId = (arr: any[], id: string) => arr[ids.indexOf(String(id))]?.data;
  const compact = (v?: number | null) => (v === null || v === undefined ? "—" : Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(v));
  const range = (r?: number[]) => (r ? (r[0] === r[1] ? fmtInt(r[0]) : `${fmtInt(r[0])}–${fmtInt(r[1])}`) : "—");
  const rows: [string, (p: any) => any][] = [["Store", (p) => p.store === "google_play" ? "Google Play" : "App Store"], ["Apps collected", (p) => p.apps], ["Games", (p) => p.games],
    ["Total ratings", (p) => fmtInt(p.total_ratings)], ["Avg rating", (p) => p.avg_rating ?? "—"], ["Charting apps", (p) => p.charting_apps],
    ["Revenue · 30d (est.)", (p) => { const m = byId(metrics, p.id); return m ? <>{m.revenue.value === null ? "—" : `$${compact(m.revenue.value)}`} <span className="text-muted">({m.revenue.apps_estimated}/{m.revenue.apps} apps)</span></> : "…"; }],
    ["Downloads · 30d (est.)", (p) => { const m = byId(metrics, p.id); return m ? compact(m.revenue.downloads) : "…"; }],
    ["Lifetime installs (exact counters)", (p) => { const m = byId(metrics, p.id); return m ? (m.installs_counter ? fmtInt(m.installs_counter) : p.store === "ios" ? "Not public on the App Store" : "—") : "…"; }],
    ["Growth per day", (p) => { const g = byId(metrics, p.id)?.growth; return g ? (g.per_day !== null && g.per_day !== undefined ? `${fmtInt(Math.round(g.per_day))} ${g.metric}/day` : "Needs 2 days") : "…"; }],
    ["Chart positions now (prev.)", (p) => { const g = byId(metrics, p.id)?.growth; return g ? `${g.chart_positions ?? 0}${g.chart_positions_prev !== null && g.chart_positions_prev !== undefined ? ` (${g.chart_positions_prev})` : ""}` : "…"; }],
    ["Google ads · US 30d / PK 30d", (p) => { const a = byId(ads, p.id); return !a ? "…" : a.status === "matched" ? `${range(a.regions?.us)} / ${range(a.regions?.pk)}` : a.status === "no_match" ? "No verified advertiser" : a.status === "ambiguous" ? "Name shared by several advertisers" : "Retry later"; }],
    ["Top categories", (p) => p.categories.map((c: any) => `${c[0]} (${c[1]})`).join(", ")],
    ["Launches by year", (p) => p.launches_by_year.slice(-5).map((y: any) => `${y[0]}: ${y[1]}`).join(" · ")],
    ["Latest release", (p) => p.latest_release ? fmtDate(p.latest_release) : "—"]];
  return <div className="space-y-4"><PageHeader title="Publisher Comparison" subtitle="Compare 2–6 publishers: portfolio, estimated revenue, growth, chart presence and advertising" />
    <Card className="space-y-3 p-4">
      <div className="flex flex-wrap items-center gap-2">
        {(cmp.data?.data ?? []).map((p: any) => <Badge key={p.id} tone="teal" className="text-xs">{p.name}<button className="ml-1" aria-label={`Remove ${p.name}`} onClick={() => setIds(ids.filter((i) => i !== String(p.id)))}>×</button></Badge>)}
        {ids.length < 2 && <span className="text-sm text-muted">Add at least two publishers ({ids.length}/6 selected).</span>}
      </div>
      {ids.length < 6 && <Input placeholder="Search collected publishers to add" value={q} onChange={(e) => setQ(e.target.value)} />}
      {q.trim().length >= 2 && <div className="flex flex-wrap gap-2">{(found.data?.data ?? []).filter((p: any) => !ids.includes(String(p.id))).map((p: any) =>
        <Button key={p.id} size="sm" onClick={() => { setIds([...ids, String(p.id)]); setQ(""); }}>+ {p.name} <span className="text-[10px] text-muted">{p.store === "google_play" ? "Play" : "iOS"} · {p.apps} apps</span></Button>)}</div>}
    </Card>
    {ids.length >= 2 && (cmp.error ? <ErrorState error={cmp.error} /> : <Card className="overflow-x-auto">{!cmp.data ? <TableSkeleton rows={6} /> : <table className="data-table w-full text-sm">
      <thead><tr><th></th>{cmp.data.data.map((p: any) => <th key={p.id} className="text-left"><Link className="hover:underline" to={`/publishers/${p.id}`}>{p.name}</Link></th>)}</tr></thead>
      <tbody>{rows.map(([l, f]) => <tr key={l}><td className="text-xs text-muted">{l}</td>{cmp.data.data.map((p: any) => <td key={p.id} className="whitespace-normal text-xs">{f(p)}</td>)}</tr>)}</tbody></table>}</Card>)}
    {cmp.data && <p className="text-xs text-muted">{cmp.data.meta.note} Revenue/downloads: AppGazers 30-day bands. Growth: daily public counters. Ads: Google Ads Transparency Center.</p>}</div>;
}


const COUNTRY_SOURCE: Record<string, string> = {
  google_play_legal_address: "From the developer's legal address on Google Play (EU DSA disclosure)",
  google_play_address: "From the developer's address on Google Play",
  matched_google_play_developer_name: "Matched to the Google Play developer with the same name",
  google_ads_verified_advertiser: "Country of the matching verified advertiser in Google Ads Transparency Center",
};
export function PublisherCountry({ p }: { p: { country?: string | null; country_source?: string; store?: string } }) {
  if (!p.country) return <span className="text-muted" title={p.store === "ios" ? "Apple doesn't publish developer countries" : "No address published on Google Play"}>
    {p.store === "ios" ? "Not published by Apple" : "No address published"}</span>;
  return <span title={COUNTRY_SOURCE[p.country_source ?? ""] ?? p.country_source}>{flag(p.country)} {p.country}</span>;
}


function PlayInstallsKpi({ id, summary }: { id: string; summary: any }) {
  const m = useQuery({ queryKey: ["pub-metrics", id], queryFn: () => api(`/publisher-intel/${id}/metrics`) }).data;
  if (m?.installs_counter) return <Kpi label="Play installs · lifetime (exact counters)" value={fmtInt(m.installs_counter)} provenance="observed" hint={`${m.installs_counter_apps}/${summary.apps} apps have a public install counter`} />;
  return <Kpi label="Play installs · worldwide lower bound" value={fmtInt(summary.play_installs?.value)} provenance={summary.play_installs?.provenance} hint={`${summary.play_installs?.covered_apps ?? 0}/${summary.apps} listings have install brackets`} />;
}
