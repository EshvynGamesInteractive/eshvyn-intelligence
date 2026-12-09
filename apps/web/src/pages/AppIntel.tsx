import { useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, Search } from "lucide-react";
import { EChart, barOption } from "@eshvyn/charts";
import { api, post } from "@/lib/api";
import { useUi } from "@/lib/store";
import { useAuth } from "@/lib/auth";
import { flag, fmtCompact, fmtDateTime, fmtInt } from "@/lib/utils";
import { AppIcon, Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, Input, Kpi, Notice, PageHeader, ProvenanceBadge, Select, TableSkeleton } from "@/components/ui";
import { useMeta } from "./Charts";

const pct = (v?: number | null, d = 1) => (v === null || v === undefined ? "—" : `${(v * 100).toFixed(d)}%`);
const usd = (v?: number | null) => (v === null || v === undefined ? "—" : v < 0.01 ? `$${v.toFixed(4)}` : `$${v.toFixed(v < 1 ? 3 : 2)}`);

/** Store / country / category / chart picker shared by the three chart-based pages (state lives in the URL). */
function useChartParams() {
  const [sp, setSp] = useSearchParams();
  const store = sp.get("store") ?? "google_play";
  const p = {
    store, country: sp.get("country") ?? "pk", chart: sp.get("chart") ?? "free",
    category_id: sp.get("category_id") ?? (store === "google_play" ? "GAME" : "6014"),
  };
  const set = (k: string, v: string) => {
    const n = new URLSearchParams(sp);
    n.set(k, v);
    if (k === "store") n.delete("category_id");
    setSp(n, { replace: true });
  };
  return { p, set };
}

function ChartPicker({ p, set }: ReturnType<typeof useChartParams>) {
  const { countries, categories } = useMeta(p.store);
  return (
    <Card className="flex flex-wrap items-end gap-3 p-3">
      <Field label="Store"><Select value={p.store} onChange={(e) => set("store", e.target.value)}><option value="google_play">Google Play</option><option value="ios">Apple App Store</option></Select></Field>
      <Field label="Country"><Select value={p.country} onChange={(e) => set("country", e.target.value)}>
        {(countries.length ? countries : [{ code: "pk", name: "Pakistan" }, { code: "us", name: "United States" }]).map((c: any) => <option key={c.code} value={c.code}>{flag(c.code)} {c.name}</option>)}
      </Select></Field>
      <Field label="Category"><Select value={p.category_id} onChange={(e) => set("category_id", e.target.value)}>
        {categories.map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}
        {!categories.some((c: any) => c.id === p.category_id) && <option value={p.category_id}>{p.category_id === "GAME" || p.category_id === "6014" ? "All games" : p.category_id}</option>}
      </Select></Field>
      <Field label="Chart"><Select value={p.chart} onChange={(e) => set("chart", e.target.value)}><option value="free">Top Free</option><option value="paid">Top Paid</option><option value="grossing">Top Grossing</option></Select></Field>
    </Card>
  );
}

function Coverage({ meta, onRefresh, refreshing, label }: { meta: any; onRefresh?: () => void; refreshing?: boolean; label: string }) {
  const { canWrite } = useAuth();
  if (!meta) return null;
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
      <ProvenanceBadge p={meta.provenance} />
      <span>{meta.source}</span>
      <span>· chart captured {fmtDateTime(meta.captured_at)}</span>
      <span>· {label}: <b className="text-current">{meta.covered}/{meta.chart_size}</b> apps ({pct(meta.coverage, 0)})</span>
      {onRefresh && canWrite && <Button size="sm" onClick={onRefresh} disabled={refreshing}><RefreshCw size={12} className={refreshing ? "animate-spin" : ""} />{refreshing ? "Fetching…" : "Refresh data"}</Button>}
    </div>
  );
}

const AppLink = ({ a }: { a: any }) => (
  <Link to={`/apps/${a.id}`} className="flex min-w-0 items-center gap-2 hover:text-brand-700">
    <AppIcon src={a.icon_url} name={a.name} size={28} />
    <span className="min-w-0"><span className="block truncate font-medium">{a.name}</span><span className="block truncate text-[11px] text-muted">{a.publisher?.name}</span></span>
  </Link>
);

// ------------------------------------------------------------------ Revenue per download
export function RevenuePerDownload() {
  const cp = useChartParams();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["rpd", cp.p], queryFn: () => api("/app-intel/revenue-per-download", { params: cp.p }) });
  const refresh = useMutation({ mutationFn: () => post(`/app-intel/estimates/refresh?store=${cp.p.store}&country=${cp.p.country}&category_id=${cp.p.category_id}&chart=${cp.p.chart}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["rpd"] }) });
  const d = q.data;
  const rows = (d?.data ?? []).filter((r: any) => r.rpd !== undefined && r.rpd !== null).sort((a: any, b: any) => b.rpd - a.rpd);
  const other = (d?.data ?? []).filter((r: any) => r.rpd === undefined || r.rpd === null);
  return (
    <div className="space-y-4">
      <PageHeader title="Revenue Per Download" subtitle="Worldwide in-app revenue ÷ downloads over the last 30 days, for every app in an observed chart" />
      <ChartPicker {...cp} />
      {q.error ? <ErrorState error={q.error} onRetry={q.refetch} /> : !d ? <TableSkeleton /> : <>
        <Coverage meta={d.meta} label="with an estimate" onRefresh={() => refresh.mutate()} refreshing={refresh.isPending} />
        {d.meta.not_fetched > 0 && <Notice>{d.meta.not_fetched} chart apps haven't been looked up yet. Use Refresh data to fetch their estimates (about 1 second per app).</Notice>}
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Median revenue / download" value={usd(d.summary.median_rpd)} provenance="estimated" hint={`Across ${d.summary.apps_with_rpd} chart apps with revenue`} />
          <Kpi label="Highest" value={rows[0] ? usd(rows[0].rpd) : "—"} provenance="estimated" hint={rows[0]?.name} />
          <Kpi label="Lowest" value={rows.length ? usd(rows[rows.length - 1].rpd) : "—"} provenance="estimated" hint={rows[rows.length - 1]?.name} />
          <Kpi label="Your apps (imported)" provenance={d.summary.own_apps.length ? "first_party" : "unavailable"}
            value={d.summary.own_apps.length ? usd(d.summary.own_apps[0].rpi) : <Link to="/my-apps" className="text-sm font-normal text-brand-700 hover:underline">Import revenue to compare</Link>}
            hint={d.summary.own_apps.length ? `${d.summary.own_apps[0].name} · ${d.summary.own_apps[0].currency}` : "Your own revenue ÷ downloads, from your console export"} />
        </div>
        <div className="grid gap-4 lg:grid-cols-3">
          <Card className="overflow-hidden lg:col-span-2">
            <CardHeader title="Apps by revenue per download" subtitle={`Period ${rows[0]?.period ?? ""} · range uses the low/high ends of both bands`} />
            {rows.length ? <table className="data-table w-full text-sm">
              <thead><tr className="text-left text-xs text-muted"><th>#</th><th>App</th><th className="text-right">Rev / download</th><th className="text-right">Range</th><th className="text-right">Revenue (30d)</th><th className="text-right">Downloads (30d)</th></tr></thead>
              <tbody>{rows.map((r: any) => <tr key={r.id}>
                <td className="text-xs text-muted">{r.rank}</td><td><AppLink a={r} /></td>
                <td className="text-right font-semibold tabular-nums">{usd(r.rpd)}</td>
                <td className="text-right text-xs tabular-nums text-muted">{usd(r.rpd_low)} – {usd(r.rpd_high)}</td>
                <td className="text-right text-xs">{r.revenue.display}</td><td className="text-right text-xs">{r.downloads.display}</td>
              </tr>)}</tbody>
            </table> : <EmptyState title="No revenue estimates for this chart yet">Use Refresh data to fetch them.</EmptyState>}
          </Card>
          <div className="space-y-4">
            <Card>
              <CardHeader title="Median by genre" />
              <ul className="space-y-1 p-4 text-xs">{d.by_genre.map((g: any) => <li key={g.genre} className="flex justify-between"><span>{g.genre} <span className="text-muted">({g.apps})</span></span><b className="tabular-nums">{usd(g.median_rpd)}</b></li>)}
                {!d.by_genre.length && <li className="text-muted">No estimates yet.</li>}</ul>
            </Card>
            {other.length > 0 && <Card>
              <CardHeader title="No revenue estimate" subtitle="Below AppGazers' floor, an open-ended band (e.g. < 5K downloads), or too few public signals" />
              <ul className="max-h-80 space-y-1 overflow-y-auto p-4 text-xs">{other.map((r: any) => <li key={r.id} className="flex items-center justify-between gap-2">
                <span className="truncate">#{r.rank} {r.name}</span>
                <span className="shrink-0 text-muted">{r.status === "below_floor" ? `${r.revenue?.display ?? "< $5K"} · ${r.downloads?.display ?? ""}` : r.status === "not_fetched" ? "Not fetched yet" : r.status === "open_band" ? `Open-ended band · ${r.revenue?.display} / ${r.downloads?.display}` : "Not estimated"}</span></li>)}</ul>
            </Card>}
            <Card className="p-4 text-xs leading-relaxed text-muted">
              Revenue is AppGazers' worldwide gross in-app spend (before store fees) and downloads are their 30-day estimate; both are 80% bands. Ads revenue isn't included, so ad-funded games show a low value.
            </Card>
          </div>
        </div>
      </>}
    </div>
  );
}

// ------------------------------------------------------------------ Market share
export function MarketShare() {
  const cp = useChartParams();
  const qc = useQueryClient();
  const dark = useUi((s) => s.theme === "dark");
  const [metric, setMetric] = useState<"revenue" | "downloads">("revenue");
  const q = useQuery({ queryKey: ["mshare", cp.p], queryFn: () => api("/app-intel/market-share", { params: cp.p }) });
  const refresh = useMutation({ mutationFn: () => post(`/app-intel/estimates/refresh?store=${cp.p.store}&country=${cp.p.country}&category_id=${cp.p.category_id}&chart=${cp.p.chart}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["mshare"] }) });
  const d = q.data;
  const share = `${metric}_share` as const;
  const pubs = useMemo(() => (d?.publishers ?? []).slice().sort((a: any, b: any) => (b[share] ?? 0) - (a[share] ?? 0)), [d, share]);
  const apps = useMemo(() => (d?.apps ?? []).slice().sort((a: any, b: any) => (b[share] ?? 0) - (a[share] ?? 0)), [d, share]);
  const pie = useMemo(() => {
    const top = pubs.slice(0, 8).map((p: any) => ({ name: p.publisher.name, value: Math.round((p[share] ?? 0) * 1000) / 10 }));
    const rest = pubs.slice(8).reduce((s: number, p: any) => s + (p[share] ?? 0), 0);
    return rest > 0 ? [...top, { name: "Others", value: Math.round(rest * 1000) / 10 }] : top;
  }, [pubs, share]);
  return (
    <div className="space-y-4">
      <PageHeader title="Market Share" subtitle="Share of estimated 30-day revenue and downloads among the apps in an observed chart" />
      <ChartPicker {...cp} />
      {q.error ? <ErrorState error={q.error} onRetry={q.refetch} /> : !d ? <TableSkeleton /> : <>
        <Coverage meta={d.meta} label="included" onRefresh={() => refresh.mutate()} refreshing={refresh.isPending} />
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Estimated revenue (30d)" value={`$${fmtCompact(d.summary.total_revenue)}`} provenance="estimated" hint={d.summary.period} />
          <Kpi label="Estimated downloads (30d)" value={fmtCompact(d.summary.total_downloads)} provenance="estimated" hint="Sum of band midpoints" />
          <Kpi label="Top-3 publishers' revenue share" value={pct(d.summary.top3_revenue_share)} provenance="estimated" />
          <Kpi label="Concentration (HHI, revenue)" value={d.summary.hhi_revenue ?? "—"} provenance="estimated"
            hint={d.summary.hhi_revenue === null ? undefined : d.summary.hhi_revenue > 2500 ? "Highly concentrated (>2,500)" : d.summary.hhi_revenue > 1500 ? "Moderately concentrated (1,500–2,500)" : "Competitive (<1,500)"} />
        </div>
        <div className="flex gap-2">
          {(["revenue", "downloads"] as const).map((m) => <Button key={m} size="sm" variant={metric === m ? "primary" : undefined} onClick={() => setMetric(m)}>{m === "revenue" ? "Revenue share" : "Download share"}</Button>)}
        </div>
        {!pubs.length ? <EmptyState title="No estimates for this chart yet">Use Refresh data to fetch them.</EmptyState> : <div className="grid gap-4 lg:grid-cols-2">
          <Card><CardHeader title={`Publisher ${metric} share (%)`} subtitle="Top 8 publishers, the rest grouped as Others" />
            <div className="p-3"><EChart option={barOption(pie.map((x: any) => x.name), pie.map((x: any) => x.value), true)} height={Math.max(220, pie.length * 30)} dark={dark} /></div></Card>
          <Card className="overflow-hidden"><CardHeader title="Publishers" />
            <div className="max-h-[340px] overflow-y-auto"><table className="data-table w-full table-fixed text-xs">
              <thead><tr className="text-left text-muted"><th className="w-2/5">Publisher</th><th className="text-right">Apps</th><th className="text-right">Revenue</th><th className="text-right">Downloads</th></tr></thead>
              <tbody>{pubs.map((p: any, i: number) => <tr key={i}><td className="truncate">{p.publisher.id ? <Link to={`/publishers/${p.publisher.id}`} className="hover:text-brand-700 hover:underline">{p.publisher.name}</Link> : p.publisher.name}</td>
                <td className="text-right">{p.apps}</td><td className="text-right tabular-nums">{pct(p.revenue_share)}</td><td className="text-right tabular-nums">{pct(p.downloads_share)}</td></tr>)}</tbody>
            </table></div></Card>
          <Card className="overflow-hidden lg:col-span-2"><CardHeader title={`Apps by ${metric} share`} />
            <table className="data-table w-full text-sm">
              <thead><tr className="text-left text-xs text-muted"><th>Rank</th><th>App</th><th className="w-1/3">{metric === "revenue" ? "Revenue" : "Download"} share</th><th className="text-right">Revenue (30d)</th><th className="text-right">Downloads (30d)</th></tr></thead>
              <tbody>{apps.map((a: any) => <tr key={a.id}><td className="text-xs text-muted">#{a.rank}</td><td><AppLink a={a} /></td>
                <td><div className="flex items-center gap-2"><span className="h-1.5 flex-1 rounded bg-gray-200 dark:bg-white/10"><span className="block h-1.5 rounded bg-brand-600" style={{ width: `${(a[share] ?? 0) * 100}%` }} /></span><span className="w-12 text-right text-xs tabular-nums">{pct(a[share])}</span></div></td>
                <td className="text-right text-xs">{a.revenue_display}</td><td className="text-right text-xs">{a.downloads_display}</td></tr>)}</tbody>
            </table></Card>
        </div>}
        <p className="text-[11px] text-muted">Shares are among chart apps that have an estimate ({d.meta.covered} of {d.meta.chart_size}); apps below AppGazers' $5K floor count as ~$0 revenue. Estimates are worldwide, not only the selected country.</p>
      </>}
    </div>
  );
}

// ------------------------------------------------------------------ SDK intelligence
export function SdkIntelligence() {
  const cp = useChartParams();
  const qc = useQueryClient();
  const dark = useUi((s) => s.theme === "dark");
  const [net, setNet] = useState<string>("");
  const q = useQuery({ queryKey: ["sdk", cp.p], queryFn: () => api("/app-intel/sdk", { params: cp.p }) });
  const scan = useMutation({ mutationFn: () => post(`/app-intel/sdk/scan?store=${cp.p.store}&country=${cp.p.country}&category_id=${cp.p.category_id}&chart=${cp.p.chart}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["sdk"] }) });
  const d = q.data;
  const nets = d?.networks ?? [];
  const apps = (d?.apps ?? []).filter((a: any) => !net || a.networks.some((n: any) => n.key === net));
  const STATE: Record<string, string> = { not_scanned: "Not scanned yet", no_website: "No developer website", not_found: "No app-ads.txt", unlocatable: "Website on a shared host", not_text: "app-ads.txt not plain text", forbidden: "app-ads.txt blocked", invalid: "No valid records", error: "Could not read" };
  return (
    <div className="space-y-4">
      <PageHeader title="SDK Intelligence" subtitle="Which ad networks the apps in a chart monetize with, read from each developer's app-ads.txt" />
      <ChartPicker {...cp} />
      {q.error ? <ErrorState error={q.error} onRetry={q.refetch} /> : !d ? <TableSkeleton /> : <>
        <Coverage meta={d.meta} label="app-ads.txt read" onRefresh={() => scan.mutate()} refreshing={scan.isPending} />
        {d.states.not_scanned > 0 && <Notice>{d.states.not_scanned} apps haven't been scanned yet. Use Refresh data (about a minute for 100 apps).</Notice>}
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Apps with app-ads.txt read" value={`${d.meta.covered} / ${d.meta.chart_size}`} provenance="observed" />
          <Kpi label="Ad networks found" value={nets.length} provenance="observed" />
          <Kpi label="Most used" value={<span className="text-base leading-tight">{nets[0]?.name ?? "—"}</span>} provenance="observed" hint={nets[0] ? `${pct(nets[0].adoption, 0)} of apps read` : undefined} />
          <Kpi label="Avg networks per app" value={d.meta.covered ? (apps.reduce((s: number, a: any) => s + a.networks.length, 0) / Math.max(1, apps.filter((a: any) => a.state === "ok").length)).toFixed(1) : "—"} provenance="observed" />
        </div>
        <div className="grid gap-4 lg:grid-cols-3">
          <Card className="lg:col-span-2"><CardHeader title="Ad network adoption" subtitle="Share of apps (with app-ads.txt read) whose developer holds a DIRECT account" />
            {nets.length ? <div className="p-3"><EChart option={barOption(nets.slice(0, 15).map((n: any) => n.name), nets.slice(0, 15).map((n: any) => Math.round((n.adoption ?? 0) * 100)), true)} height={Math.max(220, Math.min(15, nets.length) * 26)} dark={dark} /></div>
              : <EmptyState title="Nothing scanned yet">Use Refresh data to read the developers' app-ads.txt files.</EmptyState>}
          </Card>
          <Card className="overflow-hidden"><CardHeader title="Networks" subtitle="Click one to filter the apps" />
            <ul className="max-h-[420px] divide-y divide-[var(--border)] overflow-y-auto text-sm">
              <li><button className={`flex w-full justify-between px-4 py-1.5 text-left ${!net ? "font-semibold" : ""}`} onClick={() => setNet("")}><span>All apps</span><span className="text-xs text-muted">{d.apps.length}</span></button></li>
              {nets.map((n: any) => <li key={n.key}><button className={`flex w-full justify-between gap-2 px-4 py-1.5 text-left hover:bg-gray-50 dark:hover:bg-white/5 ${net === n.key ? "font-semibold text-brand-700" : ""}`} onClick={() => setNet(n.key)}>
                <span className="truncate">{n.name}</span><span className="shrink-0 text-xs text-muted">{n.apps} apps · {n.publishers} devs</span></button></li>)}
            </ul></Card>
        </div>
        <Card className="overflow-hidden"><CardHeader title={net ? `Apps using ${nets.find((n: any) => n.key === net)?.name}` : "Apps in this chart"} />
          <table className="data-table w-full text-sm">
            <thead><tr className="text-left text-xs text-muted"><th>Rank</th><th>App</th><th>Ad networks (direct accounts)</th><th className="text-right">Ad platforms listed</th></tr></thead>
            <tbody>{apps.map((a: any) => <tr key={a.id}><td className="text-xs text-muted">#{a.rank}</td><td><AppLink a={a} /></td>
              <td>{a.state === "ok" ? <div className="flex flex-wrap gap-1">{a.networks.map((n: any) => <Badge key={n.key} tone={n.key === net ? "teal" : "gray"}>{n.name}</Badge>)}{!a.networks.length && <span className="text-xs text-muted">Only exchanges/resellers listed</span>}</div>
                : <span className="text-xs text-muted">{STATE[a.state] ?? a.state}</span>}</td>
              <td className="text-right text-xs">{a.file_url ? <a href={a.file_url} target="_blank" rel="noreferrer" className="text-brand-700 hover:underline">{fmtInt(a.platforms)}</a> : "—"}</td></tr>)}</tbody>
          </table></Card>
        <p className="text-[11px] text-muted">app-ads.txt is the IAB file developers publish so ad buyers can verify authorized sellers. A DIRECT line means the developer holds its own account with that network, which in practice means its SDK or mediation adapter is integrated. Files are cached for 7 days per developer.</p>
      </>}
    </div>
  );
}

// ------------------------------------------------------------------ App sections (pick an app → open the right tab)
const SECTIONS: Record<string, { title: string; tab: string; blurb: string }> = {
  overview: { title: "App Overview", tab: "overview", blurb: "KPIs, store details, description and chart presence for one app" },
  details: { title: "App Details", tab: "overview", blurb: "Full listing details: availability, ratings, monetization, developer, privacy" },
  rankings: { title: "Historical Rankings", tab: "rankings", blurb: "Rank history per country, category and chart" },
  versions: { title: "App Update Timeline", tab: "versions", blurb: "Version history and release notes from daily snapshots" },
  metadata: { title: "App Metadata", tab: "overview", blurb: "Title, description, category, content rating, languages, size" },
  screenshots: { title: "App Screenshots", tab: "overview", blurb: "Current store screenshots" },
  ratings: { title: "Ratings", tab: "reviews", blurb: "Rating distribution, per-star counts and ratings by device" },
  reviews: { title: "Reviews", tab: "reviews", blurb: "Latest public reviews, filterable by star rating" },
  downloads: { title: "Download Growth", tab: "history", blurb: "Installs per day, 7 days and 30 days from the public install counter (Google Play), or estimated downloads (App Store)" },
  localization: { title: "Localization Opportunities", tab: "overview", blurb: "Languages competitors support that an App Store app doesn't (shown on the app's Overview tab)" },
  similar: { title: "Similar Applications", tab: "similar", blurb: "Store-recommended similar apps with installs, rating and developer" },
};

export function AppSection() {
  const { section = "overview" } = useParams();
  const s = SECTIONS[section] ?? SECTIONS.overview;
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const open = (id: number) => nav(`/apps/${id}?tab=${s.tab}`);
  const tracked = useQuery({ queryKey: ["my-apps-all"], queryFn: async () => {
    const [own, comp] = await Promise.all([api<any>("/my-apps", { params: { kind: "own" } }), api<any>("/my-apps", { params: { kind: "competitor" } })]);
    return [...(own.data ?? []), ...(comp.data ?? [])];
  } });
  const recent = useQuery({ queryKey: ["apps-recent"], queryFn: () => api<any>("/apps", { params: { sort: "last_viewed", order: "desc", page_size: 12 } }) });
  const found = useQuery({ queryKey: ["apps-find", q], queryFn: () => api<any>("/apps", { params: { q, page_size: 12 } }), enabled: q.trim().length >= 2 });
  const Tile = ({ a, tag }: { a: any; tag?: string }) => (
    <button onClick={() => open(a.id)} className="flex min-w-0 items-center gap-2 rounded-lg border border-app p-2 text-left hover:bg-gray-50 dark:hover:bg-white/5">
      <AppIcon src={a.icon_url} name={a.name} size={36} />
      <span className="min-w-0"><span className="block truncate text-sm font-medium">{a.name}</span>
        <span className="block truncate text-[11px] text-muted">{a.store === "google_play" ? "Google Play" : "App Store"}{a.publisher?.name ? ` · ${a.publisher.name}` : ""}{tag ? ` · ${tag}` : ""}</span></span>
    </button>
  );
  const trackedRows = (tracked.data ?? []).map((t: any) => t.app ?? t).filter((a: any) => a?.id);
  return (
    <div className="space-y-4">
      <PageHeader title={s.title} subtitle={`${s.blurb}. Pick an app to open it.`} />
      <Card className="p-4">
        <div className="relative"><Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <Input className="pl-8" autoFocus placeholder="Search collected apps by name, package or App Store ID" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        {q.trim().length >= 2 && <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {(found.data?.data ?? []).map((a: any) => <Tile key={a.id} a={a} />)}
          {found.data && !found.data.data.length && <p className="text-sm text-muted">No collected app matches. Use <Link to="/search" className="text-brand-700 hover:underline">Live App Search</Link> to add it from the store.</p>}
        </div>}
      </Card>
      {trackedRows.length > 0 && <Card><CardHeader title="Your tracked apps" />
        <div className="grid gap-2 p-4 sm:grid-cols-2 lg:grid-cols-3">{trackedRows.slice(0, 24).map((a: any) => <Tile key={a.id} a={a} />)}</div></Card>}
      <Card><CardHeader title="Recently opened" />
        <div className="grid gap-2 p-4 sm:grid-cols-2 lg:grid-cols-3">{(recent.data?.data ?? []).map((a: any) => <Tile key={a.id} a={a} />)}
          {recent.isLoading && [0, 1, 2].map((i) => <div key={i} className="h-14 animate-pulse rounded-lg bg-gray-100 dark:bg-white/5" />)}
          {recent.data && !recent.data.data.length && <p className="text-sm text-muted">Nothing opened yet.</p>}</div></Card>
    </div>
  );
}
