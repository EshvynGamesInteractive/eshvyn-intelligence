import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, Plus, RefreshCw, Search, Trash2, Upload } from "lucide-react";
import { EChart, barOption } from "@eshvyn/charts";
import { api, post } from "@/lib/api";
import { useUi } from "@/lib/store";
import { useAuth } from "@/lib/auth";
import { flag, fmtCompact, fmtDate, fmtDateTime, fmtInt } from "@/lib/utils";
import {
  AppIcon, Badge, Button, Card, CardHeader, Dialog, EmptyState, ErrorState, Field, Input, Kpi, Notice, PageHeader,
  ProvenanceBadge, Select, TableSkeleton,
} from "@/components/ui";

const pct = (v?: number | null, d = 1) => (v === null || v === undefined ? "—" : `${(v * 100).toFixed(d)}%`);
const signed = (v?: number | null) => (v === null || v === undefined ? "—" : `${v > 0 ? "+" : ""}${(v * 100).toFixed(1)}%`);
const money = (v?: number | null) => (v === null || v === undefined ? "—" : `$${fmtCompact(v)}`);
const COUNTRY_NAME = (cc: string) => { try { return new Intl.DisplayNames(["en"], { type: "region" }).of(cc.toUpperCase()) ?? cc; } catch { return cc; } };
const STORE_COUNTRIES = ["pk", "us"];

function useStoreParams(defaults: Record<string, string> = {}) {
  const [sp, setSp] = useSearchParams();
  const get = (k: string, d: string) => sp.get(k) ?? defaults[k] ?? d;
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); setSp(n, { replace: true }); };
  return { store: get("store", "google_play"), country: get("country", "pk"), get, set };
}

function StorePicker({ p, extra }: { p: ReturnType<typeof useStoreParams>; extra?: React.ReactNode }) {
  return (
    <Card className="flex flex-wrap items-end gap-3 p-3">
      <Field label="Store"><Select value={p.store} onChange={(e) => p.set("store", e.target.value)}><option value="google_play">Google Play</option><option value="ios">Apple App Store</option></Select></Field>
      <Field label="Chart country"><Select value={p.country} onChange={(e) => p.set("country", e.target.value)}>
        {STORE_COUNTRIES.map((c) => <option key={c} value={c}>{flag(c)} {COUNTRY_NAME(c)}</option>)}
      </Select></Field>
      {extra}
    </Card>
  );
}

const AppLink = ({ a, sub }: { a: any; sub?: React.ReactNode }) => a ? (
  <Link to={`/apps/${a.id}`} className="flex min-w-0 items-center gap-2 hover:text-brand-700">
    <AppIcon src={a.icon_url} name={a.name} size={28} />
    <span className="min-w-0"><span className="block truncate font-medium">{a.name}</span>
      <span className="block truncate text-[11px] text-muted">{sub ?? [a.publisher?.name, a.primary_genre].filter(Boolean).join(" · ")}</span></span>
  </Link>
) : null;

const MetaLine = ({ m, extra }: { m: any; extra?: React.ReactNode }) => m ? (
  <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
    {m.provenance && m.provenance.split("+").map((p: string) => <ProvenanceBadge key={p} p={p as any} />)}
    <span>{m.source}</span>{extra}
  </div>
) : null;

// ------------------------------------------------------------------ Store Featuring Analysis
export function StoreFeaturing() {
  const p = useStoreParams({ store: "ios", country: "us" });
  const surface = p.get("surface", p.store === "ios" ? "today" : "games");
  const day = p.get("day", "");
  const qc = useQueryClient();
  const { canWrite } = useAuth();
  const q = useQuery({ queryKey: ["featuring", p.store, p.country, surface, day], queryFn: () => api("/store-intel/featuring", { params: { store: p.store, country: p.country, surface, day } }) });
  const hist = useQuery({ queryKey: ["featuring-hist", p.store, p.country], queryFn: () => api("/store-intel/featuring/history", { params: { store: p.store, country: p.country, days: 30 } }) });
  const capture = useMutation({ mutationFn: () => post("/store-intel/featuring/capture"), onSuccess: () => { qc.invalidateQueries({ queryKey: ["featuring"] }); qc.invalidateQueries({ queryKey: ["featuring-hist"] }); } });
  const d = q.data;
  return (
    <div className="space-y-4">
      <PageHeader title="Store Featuring Analysis" subtitle="Which apps the stores' editors put on the App Store Today tab and the Google Play home pages, captured daily"
        actions={canWrite && <Button size="sm" onClick={() => capture.mutate()} disabled={capture.isPending}><RefreshCw size={14} className={capture.isPending ? "animate-spin" : ""} />{capture.isPending ? "Capturing…" : "Capture now"}</Button>} />
      <StorePicker p={p} extra={<>
        <Field label="Surface"><Select value={surface} onChange={(e) => p.set("surface", e.target.value)}>
          {p.store === "ios" ? <option value="today">Today tab</option> : <><option value="games">Games home</option><option value="apps">Apps home</option></>}
        </Select></Field>
        <Field label="Day"><Select value={day || d?.meta.day || ""} onChange={(e) => p.set("day", e.target.value)}>
          {(d?.days ?? []).map((x: string) => <option key={x} value={x}>{fmtDate(x)}</option>)}
        </Select></Field>
      </>} />
      {capture.data?.errors?.length > 0 && <Notice>{capture.data.errors.join("; ")}</Notice>}
      {q.error ? <ErrorState error={q.error} onRetry={q.refetch} /> : !d ? <TableSkeleton /> : !d.summary ? (
        <Card><EmptyState title="Nothing captured for this store yet">Use Capture now. The daily collection also captures it automatically.</EmptyState></Card>
      ) : <>
        <MetaLine m={d.meta} extra={<span>· {fmtDate(d.meta.day)}</span>} />
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Featured sections" value={d.summary.sections} provenance="observed" />
          <Kpi label="Unique apps featured" value={d.summary.unique_apps} provenance="observed" hint={`${d.summary.placements} placements`} />
          <Kpi label="Games share" value={pct(d.summary.games_share, 0)} provenance="observed" hint="Of featured apps Eshvyn knows" />
          <Kpi label="Your tracked apps featured" value={d.summary.tracked_featured.length} provenance="observed"
            hint={d.summary.tracked_featured.slice(0, 3).join(", ") || "None today"} />
        </div>
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="space-y-3 lg:col-span-2">
            {d.sections.map((s: any) => (
              <Card key={s.position}>
                <CardHeader title={<span className="flex flex-wrap items-center gap-2">{s.label && <Badge tone="violet">{s.label}</Badge>}{s.title}</span>}
                  subtitle={`${s.kind === "cluster" ? "Home-page cluster" : s.kind === "appEvent" ? "In-app event" : s.kind === "list" ? "Editorial list" : s.kind === "brandedSingleApp" ? "Single-app story" : "Story"} · ${s.apps.length} app${s.apps.length === 1 ? "" : "s"}`}
                  actions={s.url && <a href={s.url} target="_blank" rel="noreferrer" className="text-xs text-brand-700 hover:underline">Open on store <ExternalLink size={10} className="inline" /></a>} />
                <div className="grid gap-2 p-3 sm:grid-cols-2 xl:grid-cols-3">
                  {s.apps.map((a: any) => (
                    <div key={a.external_id + a.position} className={`flex items-center gap-2 rounded-lg border p-2 ${a.tracked ? "border-brand-600 bg-brand-50/40 dark:bg-brand-500/10" : "border-app"}`}>
                      {a.app ? <AppLink a={a.app} /> : <span className="truncate text-sm">{a.name}</span>}
                      <span className="ml-auto flex shrink-0 flex-col items-end gap-0.5">
                        {a.tracked && <Badge tone="teal">{a.tracked === "own" ? "Your app" : "Competitor"}</Badge>}
                        {a.days_featured > 1 && <span className="text-[10px] text-muted">{a.days_featured} days</span>}
                      </span>
                    </div>
                  ))}
                </div>
              </Card>
            ))}
          </div>
          <div className="space-y-3">
            <Card><CardHeader title="Featured by genre" subtitle="Placements today" />
              <ul className="space-y-1 p-4 text-xs">{d.summary.genres.slice(0, 12).map((g: any) => <li key={g.genre} className="flex justify-between"><span>{g.genre}</span><b>{g.placements}</b></li>)}</ul></Card>
            <Card><CardHeader title="Most featured · last 30 days" subtitle={`${hist.data?.captured_days ?? 0} days captured on this store`} />
              <ul className="max-h-[480px] space-y-1.5 overflow-y-auto p-4 text-xs">
                {(hist.data?.apps ?? []).slice(0, 30).map((a: any) => <li key={a.external_id} className="flex items-center justify-between gap-2">
                  {a.app ? <AppLink a={a.app} /> : <span className="truncate">{a.name}</span>}
                  <span className="shrink-0 text-muted">{a.days}d · {a.placements}×</span></li>)}
              </ul></Card>
          </div>
        </div>
      </>}
    </div>
  );
}

// ------------------------------------------------------------------ Country Performance
function AppFinder({ onPick }: { onPick: (id: number) => void }) {
  const [q, setQ] = useState("");
  const found = useQuery({ queryKey: ["apps-find", q], queryFn: () => api<any>("/apps", { params: { q, page_size: 9 } }), enabled: q.trim().length >= 2 });
  const tracked = useQuery({ queryKey: ["my-apps-all"], queryFn: async () => {
    const [own, comp] = await Promise.all([api<any>("/my-apps", { params: { kind: "own" } }), api<any>("/my-apps", { params: { kind: "competitor" } })]);
    return [...(own.data ?? []), ...(comp.data ?? [])];
  } });
  const list = q.trim().length >= 2 ? found.data?.data ?? [] : tracked.data ?? [];
  return (
    <Card className="space-y-3 p-4">
      <div className="relative"><Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
        <Input className="pl-8" placeholder="Search collected apps by name, package or App Store ID" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <div className="text-xs text-muted">{q.trim().length >= 2 ? "Search results" : "Your tracked apps"}</div>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {list.map((a: any) => <button key={a.id} onClick={() => onPick(a.id)} className="flex min-w-0 items-center gap-2 rounded-lg border border-app p-2 text-left hover:bg-gray-50 dark:hover:bg-white/5">
          <AppIcon src={a.icon_url} name={a.name} size={32} /><span className="min-w-0"><span className="block truncate text-sm font-medium">{a.name}</span>
            <span className="block text-[11px] text-muted">{a.store === "google_play" ? "Google Play" : "App Store"}</span></span></button>)}
        {list.length === 0 && <p className="text-sm text-muted">{q.trim().length >= 2 ? "No collected app matches." : "No tracked apps yet. Search above."}</p>}
      </div>
    </Card>
  );
}

export function CountryPerformance() {
  const [sp, setSp] = useSearchParams();
  const appId = sp.get("app");
  const dark = useUi((s) => s.theme === "dark");
  const q = useQuery({ queryKey: ["country-perf", appId], queryFn: () => api(`/store-intel/country-performance/${appId}`), enabled: !!appId, staleTime: 30 * 60_000 });
  const d = q.data;
  const ios = d?.app?.store === "ios";
  const listed = (d?.rows ?? []).filter((r: any) => r.listed);
  return (
    <div className="space-y-4">
      <PageHeader title="Country Performance" subtitle="One app across 34 storefronts: where it's listed, local ratings or reviews, local chart badge and release date"
        actions={appId && <Button size="sm" onClick={() => setSp({}, { replace: true })}>Pick another app</Button>} />
      {!appId ? <AppFinder onPick={(id) => setSp({ app: String(id) }, { replace: true })} />
        : q.error ? <ErrorState error={q.error} onRetry={q.refetch} /> : !d ? <TableSkeleton /> : <>
        <Card className="flex items-center justify-between gap-3 p-4"><AppLink a={d.app} /><MetaLine m={{ source: d.source, provenance: "observed" }} extra={<span>· {fmtDateTime(d.fetched_at)}</span>} /></Card>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Listed in" value={`${d.listed} / ${d.countries_checked}`} provenance="observed" hint={d.unlisted ? `Not available in ${d.unlisted}` : "Available everywhere checked"} />
          <Kpi label={ios ? "Ratings (these storefronts)" : "Written reviews (these countries)"} value={fmtCompact(d.total)} provenance="observed" />
          <Kpi label="Top country" value={listed[0] ? `${flag(listed[0].country)} ${COUNTRY_NAME(listed[0].country)}` : "—"} provenance="observed" hint={listed[0] ? `${pct(listed[0].share)} of ${d.metric}` : undefined} />
          <Kpi label="Charting in Eshvyn's charts" value={d.chart_ranks.length ? `${d.chart_ranks.length} chart${d.chart_ranks.length === 1 ? "" : "s"}` : "None"} provenance="observed"
            hint={d.chart_ranks.slice(0, 2).map((c: any) => `#${c.rank} ${c.country.toUpperCase()} ${c.chart}`).join(" · ") || "Charts collected for US and PK"} />
        </div>
        <div className="grid gap-4 lg:grid-cols-3">
          <Card className="lg:col-span-2 overflow-hidden"><CardHeader title="By country" subtitle={ios ? "Local rating count and average from each App Store storefront" : "Local written-review count, average and the store's own chart badge in each country"} />
            <table className="data-table w-full text-sm">
              <thead><tr className="text-left text-xs text-muted"><th>Country</th><th>Status</th><th className="text-right">{ios ? "Ratings" : "Reviews"}</th><th className="text-right">Share</th><th className="text-right">Rating</th>
                {ios ? <><th>Price</th><th>Version</th></> : <><th>Store chart badge</th><th>Released there</th></>}</tr></thead>
              <tbody>{d.rows.map((r: any) => <tr key={r.country}>
                <td>{flag(r.country)} {COUNTRY_NAME(r.country)}</td>
                <td>{r.listed ? <Badge tone="green">Listed</Badge> : r.listed === false ? <Badge tone="red">Not available</Badge> : <Badge tone="amber">Couldn't check</Badge>}</td>
                <td className="text-right tabular-nums">{r.listed ? fmtInt(r[d.metric]) : ""}</td>
                <td className="text-right tabular-nums text-xs">{r.listed ? pct(r.share) : ""}</td>
                <td className="text-right text-xs">{r.rating ? `★ ${r.rating.toFixed(2)}` : r.listed ? <span className="text-muted">No ratings</span> : ""}</td>
                {ios ? <><td className="text-xs">{r.price}</td><td className="text-xs">{r.version}</td></>
                  : <><td className="text-xs">{r.chart || (r.listed ? <span className="text-muted">Not on a chart</span> : "")}</td><td className="text-xs">{r.released ? fmtDate(r.released) : r.listed ? <span className="text-muted">Not published</span> : ""}</td></>}
              </tr>)}</tbody>
            </table></Card>
          <Card><CardHeader title={`Share of ${d.metric}`} subtitle="Top 12 countries" />
            <div className="p-3">{listed.length ? <EChart option={barOption(listed.slice(0, 12).map((r: any) => COUNTRY_NAME(r.country)), listed.slice(0, 12).map((r: any) => Math.round((r.share ?? 0) * 1000) / 10), true)} height={360} dark={dark} /> : <EmptyState title="Not listed anywhere checked" />}</div>
            <p className="px-4 pb-3 text-[11px] text-muted">{ios ? "Apple keeps a separate rating count per storefront." : "Google Play shows a worldwide rating total; the written-review count is per country, so it's the best public signal of where an app is used."}</p></Card>
        </div>
      </>}
    </div>
  );
}

// ------------------------------------------------------------------ Market Size
export function MarketSize() {
  const p = useStoreParams();
  const dark = useUi((s) => s.theme === "dark");
  const [metric, setMetric] = useState<"est_revenue" | "est_downloads">("est_revenue");
  const q = useQuery({ queryKey: ["market-size", p.store, p.country], queryFn: () => api("/store-intel/market-size", { params: { store: p.store, country: p.country } }) });
  const d = q.data;
  const genres = useMemo(() => (d?.genres ?? []).slice().sort((a: any, b: any) => b[metric] - a[metric]), [d, metric]);
  return (
    <div className="space-y-4">
      <PageHeader title="Market Size" subtitle="Estimated 30-day revenue and downloads of the games in today's top charts, by genre" />
      <StorePicker p={p} />
      {q.error ? <ErrorState error={q.error} onRetry={q.refetch} /> : !d ? <TableSkeleton /> : !genres.length ? <Card><EmptyState title="No charts collected for this store and country yet" /></Card> : <>
        <MetaLine m={d.meta} extra={<span>· charts {fmtDateTime(d.meta.captured_at)} · {d.summary.apps_estimated}/{d.summary.apps} games estimated ({pct(d.summary.coverage, 0)})</span>} />
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Revenue · 30 days" value={money(d.summary.est_revenue)} provenance="estimated" hint="Worldwide gross in-app spend" />
          <Kpi label="Downloads · 30 days" value={fmtCompact(d.summary.est_downloads)} provenance="estimated" hint="Worldwide" />
          <Kpi label="Games in scope" value={d.summary.apps} provenance="observed" hint={`${d.summary.genres} genres`} />
          {p.store === "google_play"
            ? <Kpi label="Lifetime installs (counters)" value={fmtCompact(d.summary.installs_counter)} provenance="observed" hint="Σ public install counters" />
            : <Kpi label="Revenue per download" value={d.summary.est_downloads ? `$${(d.summary.est_revenue / d.summary.est_downloads).toFixed(2)}` : "—"} provenance="estimated" />}
        </div>
        <div className="flex gap-2">{(["est_revenue", "est_downloads"] as const).map((m) => <Button key={m} size="sm" variant={metric === m ? "primary" : undefined} onClick={() => setMetric(m)}>{m === "est_revenue" ? "By revenue" : "By downloads"}</Button>)}</div>
        <div className="grid gap-4 lg:grid-cols-5">
          <Card className="lg:col-span-2"><CardHeader title={metric === "est_revenue" ? "Revenue by genre ($M)" : "Downloads by genre (M)"} />
            <div className="p-3"><EChart option={barOption(genres.map((g: any) => g.genre), genres.map((g: any) => Math.round(g[metric] / 1e5) / 10), true)} height={Math.max(240, genres.length * 26)} dark={dark} /></div></Card>
          <Card className="overflow-hidden lg:col-span-3"><CardHeader title="Genres" />
            <table className="data-table w-full text-sm">
              <thead><tr className="text-left text-xs text-muted"><th>Genre</th><th className="text-right">Games</th><th className="text-right">Revenue (30d)</th><th className="text-right">Share</th><th className="text-right">Downloads (30d)</th><th className="text-right">$/download</th><th>Biggest earners</th></tr></thead>
              <tbody>{genres.map((g: any) => <tr key={g.genre}><td className="font-medium">{g.genre}</td>
                <td className="text-right text-xs">{g.apps_estimated}/{g.apps}</td><td className="text-right tabular-nums">{money(g.est_revenue)}</td>
                <td className="text-right text-xs tabular-nums">{pct(g.revenue_share)}</td><td className="text-right tabular-nums">{fmtCompact(g.est_downloads)}</td>
                <td className="text-right text-xs">{g.rpd ? `$${g.rpd.toFixed(2)}` : "—"}</td>
                <td><div className="flex -space-x-1">{g.top_apps.map((a: any) => <Link key={a.id} to={`/apps/${a.id}`} title={`${a.name} · ${a.revenue_display}`}><AppIcon src={a.icon_url} name={a.name} size={22} /></Link>)}</div></td></tr>)}</tbody>
            </table></Card>
        </div>
        <p className="text-[11px] text-muted">Scope: {d.meta.scope}. "Games" counts show estimated/total; genres sum only the games AppGazers estimates. Revenue excludes ads.</p>
      </>}
    </div>
  );
}

// ------------------------------------------------------------------ Market Growth
export function MarketGrowth() {
  const p = useStoreParams();
  const dark = useUi((s) => s.theme === "dark");
  const q = useQuery({ queryKey: ["market-growth", p.store, p.country], queryFn: () => api("/store-intel/market-growth", { params: { store: p.store, country: p.country } }) });
  const d = q.data;
  const obs = (d?.genres ?? []).filter((g: any) => g.observed_per_day).sort((a: any, b: any) => b.observed_per_day - a.observed_per_day);
  return (
    <div className="space-y-4">
      <PageHeader title="Market Growth" subtitle="How fast each genre is growing: observed daily installs or ratings, chart turnover and the estimated market size over time" />
      <StorePicker p={p} />
      {q.error ? <ErrorState error={q.error} onRetry={q.refetch} /> : !d ? <TableSkeleton /> : <>
        <MetaLine m={d.meta} extra={<span>· {d.meta.snapshot_days} daily market snapshot{d.meta.snapshot_days === 1 ? "" : "s"} since {fmtDate(d.meta.first_snapshot)}</span>} />
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label={p.store === "google_play" ? "Installs per day (chart games)" : `Ratings per day in ${p.country.toUpperCase()}`} value={fmtCompact(d.observed.total_per_day)} provenance="observed"
            hint={d.observed.from ? `${fmtDate(d.observed.from)} → ${fmtDate(d.observed.to)}` : "Needs two days of counters"} />
          <Kpi label="Chart turnover" value={d.churn?.entered !== undefined ? `${d.churn.entered} in · ${d.churn.dropped} out` : "—"} provenance="observed"
            hint={d.churn?.previous ? `Apps entering/leaving all collected charts · ${fmtDateTime(d.churn.previous)} → ${fmtDateTime(d.churn.latest)}` : "Needs two collection runs"} />
          <Kpi label="Est. revenue now (30d)" value={money(d.totals.at(-1)?.est_revenue)} provenance="estimated" hint="Games in today's charts" />
          <Kpi label="Est. revenue change" value={d.totals.length > 1 ? signed((d.totals.at(-1).est_revenue - d.totals[0].est_revenue) / d.totals[0].est_revenue) : "Builds daily"} provenance="estimated"
            hint={d.totals.length > 1 ? `Since ${fmtDate(d.totals[0].day)}` : "First snapshot today; change appears from the next daily collection"} />
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          <Card><CardHeader title={`Fastest-growing genres · ${d.observed.metric}`} subtitle="Sum over the games in today's charts, from daily public counters" />
            <div className="p-3">{obs.length ? <EChart option={barOption(obs.slice(0, 12).map((g: any) => g.genre), obs.slice(0, 12).map((g: any) => Math.round(g.observed_per_day)), true)} height={Math.max(220, Math.min(12, obs.length) * 26)} dark={dark} />
              : <EmptyState title="Needs two days of counters">Daily collection records them; growth appears from the second day.</EmptyState>}</div></Card>
          <Card className="overflow-hidden"><CardHeader title="Genres" />
            <table className="data-table w-full text-sm">
              <thead><tr className="text-left text-xs text-muted"><th>Genre</th><th className="text-right">{p.store === "google_play" ? "Installs/day" : "Ratings/day"}</th><th className="text-right">Share of growth</th><th className="text-right">Est. revenue (30d)</th><th className="text-right">Revenue change</th></tr></thead>
              <tbody>{d.genres.map((g: any) => <tr key={g.genre}><td>{g.genre}</td>
                <td className="text-right tabular-nums">{g.observed_per_day ? fmtInt(Math.round(g.observed_per_day)) : "—"}</td>
                <td className="text-right text-xs">{pct(g.observed_share)}</td><td className="text-right">{money(g.est_revenue)}</td>
                <td className="text-right text-xs">{g.revenue_change === null ? <span className="text-muted" title="Appears after the second daily market snapshot">Next day</span> : signed(g.revenue_change)}</td></tr>)}</tbody>
            </table></Card>
        </div>
        {d.totals.length > 1 && <Card><CardHeader title="Estimated market revenue over time (30-day window, $M)" />
          <div className="p-3"><EChart option={barOption(d.totals.map((t: any) => fmtDate(t.day)), d.totals.map((t: any) => Math.round(t.est_revenue / 1e5) / 10))} height={240} dark={dark} /></div></Card>}
      </>}
    </div>
  );
}

// ------------------------------------------------------------------ Revenue Growth
export function RevenueGrowth() {
  const p = useStoreParams();
  const q = useQuery({ queryKey: ["revenue-growth", p.store, p.country], queryFn: () => api("/store-intel/revenue-growth", { params: { store: p.store, country: p.country } }) });
  const d = q.data;
  const Row = ({ x }: { x: any }) => <tr>
    <td className="text-xs">{x.rank ? `#${x.rank}` : "—"}</td><td><AppLink a={x.app} /></td>
    <td className="text-right text-xs">{x.status === "entered" ? <Badge tone="violet">New</Badge> : x.status === "dropped" ? <Badge tone="red">Dropped out</Badge> : x.change ? <span className={x.change > 0 ? "text-emerald-600" : "text-red-600"}>{x.change > 0 ? "↑" : "↓"}{Math.abs(x.change)}</span> : "="}</td>
    <td className="text-right text-xs">{x.revenue_display || "—"}</td>
    <td className="text-right text-xs">{x.revenue_change === null ? <span className="text-muted">{x.revenue_points ? `since ${fmtDate(x.revenue_from)}` : ""}</span> : signed(x.revenue_change)}</td>
  </tr>;
  const Table = ({ rows, title, subtitle }: { rows: any[]; title: string; subtitle: string }) => (
    <Card className="overflow-hidden"><CardHeader title={title} subtitle={subtitle} />
      {rows.length ? <table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>Now</th><th>App</th><th className="text-right">Grossing move</th><th className="text-right">Revenue (30d)</th><th className="text-right">Revenue change</th></tr></thead>
        <tbody>{rows.map((x) => <Row key={x.app.id} x={x} />)}</tbody></table> : <EmptyState title="No moves in this window" />}
    </Card>
  );
  return (
    <div className="space-y-4">
      <PageHeader title="Revenue Growth" subtitle="Whose revenue is rising or falling: Top Grossing rank moves (observed) with each game's estimated 30-day revenue" />
      <StorePicker p={p} />
      {q.error ? <ErrorState error={q.error} onRetry={q.refetch} /> : !d ? <TableSkeleton /> : !d.apps.length ? <Card><EmptyState title={d.meta.message ?? "No data"} /></Card> : <>
        <MetaLine m={d.meta} extra={<span>· {d.meta.previous ? `${fmtDateTime(d.meta.previous)} → ${fmtDateTime(d.meta.latest)}` : "one snapshot so far"}</span>} />
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Climbing Top Grossing" value={d.summary.risers} provenance="observed" />
          <Kpi label="Falling" value={d.summary.fallers} provenance="observed" />
          <Kpi label="Median revenue (30d)" value={money(d.summary.median_revenue)} provenance="estimated" hint="Games in this grossing chart" />
          <Kpi label="Games with revenue history" value={d.summary.with_revenue_history} provenance="estimated" hint="A revenue % change needs 2+ daily estimates; recorded every day from now" />
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          <Table rows={d.risers} title="Rising" subtitle="Climbed or entered Top Grossing" />
          <Table rows={d.fallers} title="Falling" subtitle="Lost places or dropped out" />
        </div>
        <Table rows={d.apps.filter((x: any) => x.rank).slice(0, 50)} title="Top Grossing now" subtitle="Current rank with revenue band" />
      </>}
    </div>
  );
}

// ------------------------------------------------------------------ Custom Market Segments
const EMPTY_FILTERS = { store: "all", games_only: true, genres: "", keywords: "", exclude_keywords: "", price: "any", min_ratings: "", chart_countries: "", released_after: "" };

function SegmentEditor({ initial, onClose }: { initial?: any; onClose: () => void }) {
  const qc = useQueryClient();
  const [name, setName] = useState(initial?.name ?? "");
  const [f, setF] = useState<any>(() => {
    const x = { ...EMPTY_FILTERS, ...(initial?.filters ?? {}) };
    for (const k of ["genres", "keywords", "exclude_keywords", "chart_countries"]) if (Array.isArray(x[k])) x[k] = x[k].join(", ");
    return x;
  });
  const set = (k: string, v: any) => setF((o: any) => ({ ...o, [k]: v }));
  const body = () => ({ name: name || "Untitled segment", filters: { ...f, min_ratings: f.min_ratings === "" ? undefined : Number(f.min_ratings), store: f.store === "all" ? undefined : f.store, price: f.price === "any" ? undefined : f.price } });
  const preview = useMutation({ mutationFn: () => post("/store-intel/segments/preview", body()) });
  const save = useMutation({ mutationFn: () => initial?.id ? api(`/store-intel/segments/${initial.id}`, { method: "PUT", body: JSON.stringify(body()) }) : post("/store-intel/segments", body()),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["segments"] }); qc.invalidateQueries({ queryKey: ["segment-report"] }); onClose(); } });
  return (
    <div className="space-y-3">
      <Field label="Segment name"><Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Ludo & board games in Pakistan" /></Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Store"><Select value={f.store} onChange={(e) => set("store", e.target.value)}><option value="all">Both stores</option><option value="google_play">Google Play</option><option value="ios">App Store</option></Select></Field>
        <Field label="Price"><Select value={f.price} onChange={(e) => set("price", e.target.value)}><option value="any">Any</option><option value="free">Free</option><option value="paid">Paid</option></Select></Field>
        <Field label="Genres (comma separated)"><Input value={f.genres} onChange={(e) => set("genres", e.target.value)} placeholder="Board, Casual" /></Field>
        <Field label="Charting in (country codes)"><Input value={f.chart_countries} onChange={(e) => set("chart_countries", e.target.value)} placeholder="pk, us" /></Field>
        <Field label="Name or description contains"><Input value={f.keywords} onChange={(e) => set("keywords", e.target.value)} placeholder="ludo, carrom" /></Field>
        <Field label="Exclude names containing"><Input value={f.exclude_keywords} onChange={(e) => set("exclude_keywords", e.target.value)} placeholder="puzzle" /></Field>
        <Field label="Minimum ratings"><Input type="number" min={0} value={f.min_ratings} onChange={(e) => set("min_ratings", e.target.value)} /></Field>
        <Field label="Released after"><Input type="date" value={f.released_after} onChange={(e) => set("released_after", e.target.value)} /></Field>
      </div>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!f.games_only} onChange={(e) => set("games_only", e.target.checked)} />Games only</label>
      {preview.data && <Notice>{fmtInt(preview.data.summary.apps)} apps match · {preview.data.summary.charting} charting · est. revenue {money(preview.data.summary.est_revenue)} (30d, {preview.data.summary.estimated_apps} estimated)</Notice>}
      {(preview.error || save.error) && <ErrorState error={preview.error || save.error} />}
      <div className="flex justify-end gap-2">
        <Button onClick={() => preview.mutate()} disabled={preview.isPending}>{preview.isPending ? "Counting…" : "Preview"}</Button>
        <Button variant="primary" onClick={() => save.mutate()} disabled={save.isPending || !name.trim()}>{initial?.id ? "Save changes" : "Create segment"}</Button>
      </div>
    </div>
  );
}

export function MarketSegments() {
  const [sp, setSp] = useSearchParams();
  const sel = sp.get("segment");
  const { canWrite } = useAuth();
  const qc = useQueryClient();
  const dark = useUi((s) => s.theme === "dark");
  const [editing, setEditing] = useState<any>(null);
  const list = useQuery({ queryKey: ["segments"], queryFn: () => api("/store-intel/segments") });
  const segs = list.data?.data ?? [];
  const active = sel ?? (segs[0] ? String(segs[0].id) : null);
  const rep = useQuery({ queryKey: ["segment-report", active], queryFn: () => api(`/store-intel/segments/${active}/report`), enabled: !!active });
  const del = useMutation({ mutationFn: (id: number) => api(`/store-intel/segments/${id}`, { method: "DELETE" }), onSuccess: () => { setSp({}, { replace: true }); qc.invalidateQueries({ queryKey: ["segments"] }); } });
  const r = rep.data;
  return (
    <div className="space-y-4">
      <PageHeader title="Custom Market Segments" subtitle="Define your own market with filters, save it, and see its size, players and charting apps"
        actions={canWrite && <Button size="sm" variant="primary" onClick={() => setEditing({})}><Plus size={14} />New segment</Button>} />
      {list.isLoading ? <TableSkeleton /> : !segs.length ? (
        <Card><EmptyState title="No segments yet">Create one, for example "Board games charting in Pakistan" or "Ludo games on both stores".</EmptyState></Card>
      ) : <div className="grid gap-4 lg:grid-cols-4">
        <Card className="h-fit"><CardHeader title="Your segments" />
          <ul className="divide-y divide-[var(--border)] text-sm">{segs.map((s: any) => <li key={s.id}>
            <button onClick={() => setSp({ segment: String(s.id) }, { replace: true })} className={`flex w-full justify-between gap-2 px-4 py-2 text-left hover:bg-gray-50 dark:hover:bg-white/5 ${String(s.id) === active ? "font-semibold text-brand-700" : ""}`}>
              <span className="truncate">{s.name}</span><span className="shrink-0 text-xs text-muted">{fmtInt(s.apps)}</span></button></li>)}</ul></Card>
        <div className="space-y-4 lg:col-span-3">
          {rep.error ? <ErrorState error={rep.error} /> : !r ? <TableSkeleton /> : <>
            <Card className="flex flex-wrap items-center justify-between gap-2 p-4">
              <div><div className="font-semibold">{r.name}</div>
                <div className="mt-1 flex flex-wrap gap-1">{Object.entries(r.filters).map(([k, v]: any) => <Badge key={k}>{k.replace(/_/g, " ")}: {Array.isArray(v) ? v.join(", ") : String(v)}</Badge>)}</div></div>
              {canWrite && <div className="flex gap-2"><Button size="sm" onClick={() => setEditing(segs.find((s: any) => String(s.id) === active))}>Edit</Button>
                <Button size="sm" variant="ghost" onClick={() => { if (confirm(`Delete segment "${r.name}"?`)) del.mutate(r.id); }}><Trash2 size={14} /></Button></div>}
            </Card>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Kpi label="Apps in segment" value={fmtInt(r.summary.apps)} provenance="observed" hint={`${r.summary.publishers} publishers`} />
              <Kpi label="Charting now" value={r.summary.charting} provenance="observed" hint="In collected charts, last 3 days" />
              <Kpi label="Est. revenue (30d)" value={money(r.summary.est_revenue)} provenance="estimated" hint={`${r.summary.estimated_apps} apps estimated`} />
              <Kpi label={r.summary.play_installs ? "Play lifetime installs" : "Total ratings"} value={fmtCompact(r.summary.play_installs ?? r.summary.total_ratings)} provenance="observed" />
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              <Card><CardHeader title="Publishers" subtitle="By estimated revenue, then ratings" />
                <ul className="space-y-1 p-4 text-xs">{r.publishers.slice(0, 12).map((p: any) => <li key={p.name} className="flex justify-between gap-2">
                  {p.id ? <Link to={`/publishers/${p.id}`} className="truncate hover:underline">{p.name}</Link> : <span>{p.name}</span>}
                  <span className="shrink-0 text-muted">{p.apps} app{p.apps === 1 ? "" : "s"} · {p.revenue ? money(p.revenue) : `${fmtCompact(p.ratings)} ratings`}</span></li>)}</ul></Card>
              <Card><CardHeader title="Genres in segment" />
                <div className="p-3">{r.genres.length ? <EChart option={barOption(r.genres.slice(0, 10).map((g: any) => g.genre), r.genres.slice(0, 10).map((g: any) => g.apps), true)} height={Math.max(180, Math.min(10, r.genres.length) * 26)} dark={dark} /> : <EmptyState title="No apps" />}</div></Card>
            </div>
            <Card className="overflow-hidden"><CardHeader title="Apps" subtitle="Top 100 by estimated revenue, then ratings" />
              <table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>App</th><th className="text-right">Best rank</th><th className="text-right">Rating</th><th className="text-right">Ratings</th><th className="text-right">Revenue (30d)</th><th className="text-right">Downloads (30d)</th></tr></thead>
                <tbody>{r.apps.map((a: any) => <tr key={a.id}><td><AppLink a={a} sub={`${a.store === "google_play" ? "Google Play" : "App Store"} · ${a.publisher?.name ?? ""}`} /></td>
                  <td className="text-right text-xs">{a.best_rank ? `#${a.best_rank}` : "—"}</td><td className="text-right text-xs">{a.rating ? `★ ${a.rating.toFixed(2)}` : "—"}</td>
                  <td className="text-right text-xs tabular-nums">{fmtInt(a.rating_count)}</td><td className="text-right text-xs">{a.revenue_display || "—"}</td><td className="text-right text-xs">{a.downloads_display || "—"}</td></tr>)}</tbody></table>
            </Card>
          </>}
        </div>
      </div>}
      <Dialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)} title={editing?.id ? "Edit segment" : "New market segment"} className="max-w-2xl">
        {editing && <SegmentEditor initial={editing.id ? editing : undefined} onClose={() => setEditing(null)} />}
      </Dialog>
    </div>
  );
}

// ------------------------------------------------------------------ Downloads by Acquisition Source
export function AcquisitionSources() {
  const [sp, setSp] = useSearchParams();
  const { canWrite } = useAuth();
  const qc = useQueryClient();
  const dark = useUi((s) => s.theme === "dark");
  const [gran, setGran] = useState("week");
  const [importOpen, setImportOpen] = useState(false);
  const apps = useQuery({ queryKey: ["acq-apps"], queryFn: () => api("/store-intel/acquisition") });
  const list = apps.data?.data ?? [];
  const appId = sp.get("app") ?? (list[0] ? String(list[0].id) : null);
  const q = useQuery({ queryKey: ["acq", appId, gran], queryFn: () => api(`/store-intel/acquisition/${appId}`, { params: { granularity: gran } }), enabled: !!appId });
  const d = q.data;
  const seriesOption = useMemo(() => {
    if (!d?.series?.length) return null;
    const periods = d.series.map((s: any) => s.period);
    const sources = d.sources.map((s: any) => s.source);
    return {
      tooltip: { trigger: "axis" }, legend: { type: "scroll", bottom: 0 }, grid: { left: 48, right: 16, top: 12, bottom: 48 },
      xAxis: { type: "category", data: periods }, yAxis: { type: "value" },
      series: sources.map((src: string) => ({ name: src, type: "bar", stack: "a", data: d.series.map((s: any) => s[src] ?? 0) })),
    };
  }, [d]);
  return (
    <div className="space-y-4">
      <PageHeader title="Downloads by Acquisition Source" subtitle="Where your own apps' installs come from (store search, browse, referrals, ads), from your Play Console / App Store Connect exports"
        actions={canWrite && appId && <Button size="sm" variant="primary" onClick={() => setImportOpen(true)}><Upload size={14} />Import CSV</Button>} />
      <Notice>First-party only: no store publishes acquisition sources for other developers' apps, so this works for apps you add as your own in My Applications.</Notice>
      {apps.isLoading ? <TableSkeleton /> : !list.length ? (
        <Card><EmptyState title="Add your own app first">Go to <Link to="/my-apps" className="text-brand-700 underline">My Applications</Link> and add an app as your own, then import its acquisition report here.</EmptyState></Card>
      ) : <>
        <Card className="flex flex-wrap items-end gap-3 p-3">
          <Field label="Your app"><Select value={appId ?? ""} onChange={(e) => setSp({ app: e.target.value }, { replace: true })}>
            {list.map((a: any) => <option key={a.id} value={a.id}>{a.name} ({a.store === "google_play" ? "Play" : "iOS"}) · {a.rows ? `${a.rows} rows` : "no data"}</option>)}
          </Select></Field>
          <Field label="Group by"><Select value={gran} onChange={(e) => setGran(e.target.value)}><option value="day">Day</option><option value="week">Week</option><option value="month">Month</option></Select></Field>
        </Card>
        {q.error ? <ErrorState error={q.error} /> : !d ? <TableSkeleton /> : !d.sources.length ? (
          <Card><EmptyState title="No acquisition data imported for this app">
            <div className="space-y-2 text-left text-xs">
              <p><b>Google Play Console:</b> Statistics → Acquisition reports → Store listing acquisition → choose a date range → Export (CSV). Columns used: Date, Acquisition channel (or Traffic source), Store listing acquirers, Store listing visitors.</p>
              <p><b>App Store Connect:</b> App Analytics → Sources → export. Columns used: Date, Source Type, First-time downloads (or Units), Product page views.</p>
              <p>Or any CSV with <code>date,source,downloads[,visitors]</code>.</p>
              {canWrite && <Button size="sm" variant="primary" onClick={() => setImportOpen(true)}><Upload size={14} />Import CSV</Button>}
            </div>
          </EmptyState></Card>
        ) : <>
          <MetaLine m={{ provenance: "first_party", source: d.summary.import_source }} extra={<span>· {fmtDate(d.summary.from)} → {fmtDate(d.summary.to)} ({d.summary.days} days)</span>} />
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Kpi label="Downloads" value={fmtInt(d.summary.total)} provenance="first_party" />
            <Kpi label="Top source" value={<span className="text-base">{d.sources[0].source}</span>} provenance="first_party" hint={pct(d.sources[0].share)} />
            <Kpi label="Sources" value={d.sources.length} provenance="first_party" />
            <Kpi label="Best conversion" value={(() => { const b = d.sources.filter((s: any) => s.conversion).sort((a: any, b: any) => b.conversion - a.conversion)[0]; return b ? pct(b.conversion) : "—"; })()} provenance="first_party" hint="Downloads ÷ store listing visitors" />
          </div>
          <div className="grid gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-2"><CardHeader title="Downloads by source over time" />
              <div className="p-3">{seriesOption && <EChart option={seriesOption} height={300} dark={dark} />}</div></Card>
            <Card className="overflow-hidden"><CardHeader title="Sources" />
              <table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>Source</th><th className="text-right">Downloads</th><th className="text-right">Share</th><th className="text-right">Conv.</th></tr></thead>
                <tbody>{d.sources.map((s: any) => <tr key={s.source}><td className="text-xs">{s.source}</td><td className="text-right tabular-nums">{fmtInt(s.downloads)}</td><td className="text-right text-xs">{pct(s.share)}</td><td className="text-right text-xs">{s.conversion ? pct(s.conversion) : "—"}</td></tr>)}</tbody></table></Card>
          </div>
        </>}
      </>}
      <Dialog open={importOpen} onOpenChange={setImportOpen} title="Import acquisition report" className="max-w-2xl">
        {appId && <AcqImport appId={appId} onDone={() => { setImportOpen(false); qc.invalidateQueries({ queryKey: ["acq"] }); qc.invalidateQueries({ queryKey: ["acq-apps"] }); }} />}
      </Dialog>
    </div>
  );
}

function AcqImport({ appId, onDone }: { appId: string; onDone: () => void }) {
  const [text, setText] = useState("");
  const [source, setSource] = useState("Google Play Console · Store listing acquisition");
  const run = useMutation({ mutationFn: (preview: boolean) => post(`/store-intel/acquisition/${appId}/import`, { csv: text, source, preview }),
    onSuccess: (r: any) => { if (!r.preview) onDone(); } });
  const r: any = run.data;
  return (
    <div className="space-y-3">
      <Field label="Report"><Select value={source} onChange={(e) => setSource(e.target.value)}>
        <option>Google Play Console · Store listing acquisition</option><option>App Store Connect · Sources</option><option>Other export</option></Select></Field>
      <Field label="CSV file"><input type="file" accept=".csv,text/csv" onChange={async (e) => { const f = e.target.files?.[0]; if (f) setText(await f.text()); }} /></Field>
      <Field label="…or paste CSV"><textarea className="h-40 w-full rounded-md border border-app bg-panel p-2 font-mono text-xs" value={text} onChange={(e) => setText(e.target.value)}
        placeholder={"date,source,downloads,visitors\n2026-11-01,Google Play search,1200,5300\n2026-11-01,Google Play explore,640,4100\n2026-11-01,Third-party referrers,90,"} /></Field>
      {run.error && <ErrorState error={run.error} />}
      {r?.preview && <Notice>{fmtInt(r.rows)} rows · {fmtDate(r.from)} → {fmtDate(r.to)} · {fmtInt(r.total)} downloads · sources: {r.sources.map(([s, n]: any) => `${s} (${fmtInt(n)})`).join(", ")}</Notice>}
      <div className="flex justify-end gap-2">
        <Button onClick={() => run.mutate(true)} disabled={!text || run.isPending}>Check file</Button>
        <Button variant="primary" onClick={() => run.mutate(false)} disabled={!r?.preview || run.isPending}>Import {r?.rows ? `${fmtInt(r.rows)} rows` : ""}</Button>
      </div>
    </div>
  );
}
