import { useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, RefreshCw, Search } from "lucide-react";
import { EChart, barOption } from "@eshvyn/charts";
import { api, post } from "@/lib/api";
import { useUi } from "@/lib/store";
import { useAuth } from "@/lib/auth";
import { flag, fmtCompact, fmtDate, fmtDateTime, fmtInt } from "@/lib/utils";
import { AppIcon, Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, Input, Kpi, Notice, PageHeader, ProvenanceBadge, Select, TableSkeleton } from "@/components/ui";
import { PublisherCountry } from "./Publishers";

const pct = (v?: number | null, d = 1) => (v === null || v === undefined ? "—" : `${(v * 100).toFixed(d)}%`);
const money = (v?: number | null) => (v === null || v === undefined ? "—" : `$${fmtCompact(v)}`);
const cname = (cc: string) => { if (!cc || cc === "??") return "Unknown"; try { return new Intl.DisplayNames(["en"], { type: "region" }).of(cc) ?? cc; } catch { return cc; } };
const adsRange = (lo?: number | null, hi?: number | null) => (lo === null || lo === undefined ? "—" : lo === hi ? fmtInt(lo) : `${fmtInt(lo)}–${fmtInt(hi)}`);

function useP(defaults: Record<string, string> = {}) {
  const [sp, setSp] = useSearchParams();
  const get = (k: string, d: string) => sp.get(k) ?? defaults[k] ?? d;
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); setSp(n, { replace: true }); };
  return { store: get("store", "google_play"), country: get("country", "pk"), games: get("games", "1") === "1", get, set };
}

function Picker({ p, games = true, extra }: { p: ReturnType<typeof useP>; games?: boolean; extra?: React.ReactNode }) {
  return (
    <Card className="flex flex-wrap items-end gap-3 p-3">
      <Field label="Store"><Select value={p.store} onChange={(e) => p.set("store", e.target.value)}><option value="google_play">Google Play</option><option value="ios">Apple App Store</option></Select></Field>
      <Field label="Chart country"><Select value={p.country} onChange={(e) => p.set("country", e.target.value)}>{["pk", "us"].map((c) => <option key={c} value={c}>{flag(c)} {cname(c.toUpperCase())}</option>)}</Select></Field>
      {games && <label className="flex h-9 items-center gap-2 text-sm"><input type="checkbox" checked={p.games} onChange={(e) => p.set("games", e.target.checked ? "1" : "0")} />Games only</label>}
      {extra}
    </Card>
  );
}

const PubLink = ({ p, sub }: { p: any; sub?: React.ReactNode }) => (
  <span className="min-w-0">
    {p?.id ? <Link to={`/publishers/${p.id}`} className="block truncate font-medium hover:text-brand-700 hover:underline">{p.name}</Link> : <span className="block truncate">{p?.name ?? "Unknown"}</span>}
    <span className="block truncate text-[11px] text-muted">{sub ?? <PublisherCountry p={p ?? {}} />}</span>
  </span>
);

const Meta = ({ m, extra }: { m: any; extra?: React.ReactNode }) => m ? (
  <div className="flex flex-wrap items-center gap-2 text-xs text-muted">{(m.provenance ?? "").split("+").filter(Boolean).map((x: string) => <ProvenanceBadge key={x} p={x as any} />)}<span>{m.source}</span>{extra}</div>
) : null;

// ------------------------------------------------------------------ Publisher Revenue
export function PublisherRevenue() {
  const p = useP();
  const dark = useUi((s) => s.theme === "dark");
  const q = useQuery({ queryKey: ["pub-revenue", p.store, p.country, p.games], queryFn: () => api("/publisher-intel/revenue", { params: { store: p.store, country: p.country, games_only: p.games } }) });
  const d = q.data;
  const top = (d?.publishers ?? []).filter((x: any) => x.revenue > 0);
  return (
    <div className="space-y-4">
      <PageHeader title="Publisher Revenue" subtitle="Estimated 30-day in-app revenue per publisher, from the apps they have in today's charts" />
      <Picker p={p} />
      {q.error ? <ErrorState error={q.error} onRetry={q.refetch} /> : !d ? <TableSkeleton /> : <>
        <Meta m={d.meta} extra={<span>· {d.summary.apps_estimated}/{d.summary.apps} apps estimated ({pct(d.summary.coverage, 0)})</span>} />
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Revenue of charting publishers (30d)" value={money(d.summary.total_revenue)} provenance="estimated" />
          <Kpi label="Publishers in charts" value={d.summary.publishers} provenance="observed" />
          <Kpi label="Top publisher" value={<span className="text-base">{top[0]?.publisher.name ?? "—"}</span>} provenance="estimated" hint={top[0] ? `${money(top[0].revenue)} · ${pct(top[0].share)}` : undefined} />
          <Kpi label="Top 10 share" value={pct(top.slice(0, 10).reduce((s: number, x: any) => s + (x.share ?? 0), 0))} provenance="estimated" />
        </div>
        <div className="grid gap-4 lg:grid-cols-5">
          <Card className="lg:col-span-2"><CardHeader title="Top 12 publishers ($M, 30 days)" />
            <div className="p-3">{top.length ? <EChart option={barOption(top.slice(0, 12).map((x: any) => x.publisher.name), top.slice(0, 12).map((x: any) => Math.round(x.revenue / 1e5) / 10), true)} height={Math.max(240, Math.min(12, top.length) * 26)} dark={dark} /> : <EmptyState title="No estimates yet" />}</div></Card>
          <Card className="overflow-hidden lg:col-span-3"><CardHeader title="Publishers" />
            <div className="max-h-[560px] overflow-y-auto"><table className="data-table w-full table-fixed text-xs">
              <thead><tr className="text-left text-muted"><th className="w-8">#</th><th className="w-1/3">Publisher</th><th className="text-right" title="Apps with an estimate / apps charting">Apps</th><th className="text-right">Revenue</th><th className="text-right">Share</th><th className="text-right">$/dl</th><th>Top apps</th></tr></thead>
              <tbody>{d.publishers.map((x: any, i: number) => <tr key={i}><td className="text-xs text-muted">{i + 1}</td><td><PubLink p={x.publisher} /></td>
                <td className="text-right text-xs">{x.apps_estimated}/{x.apps}</td><td className="text-right tabular-nums">{x.apps_estimated ? money(x.revenue) : <span className="text-xs text-muted">Not estimated</span>}</td>
                <td className="text-right text-xs">{pct(x.share)}</td><td className="text-right text-xs">{x.rpd ? `$${x.rpd.toFixed(2)}` : "—"}</td>
                <td><div className="flex -space-x-1">{x.top.map((a: any) => <Link key={a.id} to={`/apps/${a.id}`} title={`${a.name} · ${a.revenue_display}`}><AppIcon src={a.icon_url} name={a.name} size={22} /></Link>)}</div></td></tr>)}</tbody>
            </table></div></Card>
        </div>
        <p className="text-[11px] text-muted">Scope: {d.meta.scope}. A publisher's full portfolio revenue (all its apps) is on its profile page. Revenue is gross in-app spend, excluding ads.</p>
      </>}
    </div>
  );
}

// ------------------------------------------------------------------ Publisher Growth
export function PublisherGrowth() {
  const p = useP();
  const q = useQuery({ queryKey: ["pub-growth", p.store, p.country, p.games], queryFn: () => api("/publisher-intel/growth", { params: { store: p.store, country: p.country, games_only: p.games } }) });
  const d = q.data;
  const [sort, setSort] = useState<"per_day" | "positions_change" | "launches_90d">("per_day");
  const rows = useMemo(() => (d?.publishers ?? []).slice().sort((a: any, b: any) => (b[sort] ?? -1e18) - (a[sort] ?? -1e18)), [d, sort]);
  const unit = p.store === "google_play" ? "Installs/day" : "Ratings/day";
  return (
    <div className="space-y-4">
      <PageHeader title="Publisher Growth" subtitle="Which publishers are growing: daily installs or ratings across their charting apps, chart positions gained and recent launches" />
      <Picker p={p} extra={<Field label="Sort by"><Select value={sort} onChange={(e) => setSort(e.target.value as any)}><option value="per_day">{unit}</option><option value="positions_change">Chart positions gained</option><option value="launches_90d">Launches (90 days)</option></Select></Field>} />
      {q.error ? <ErrorState error={q.error} onRetry={q.refetch} /> : !d ? <TableSkeleton /> : !d.publishers.length ? <Card><EmptyState title={d.meta.message ?? "No data"} /></Card> : <>
        <Meta m={d.meta} extra={<span>· {d.meta.metric} since {fmtDate(d.meta.since)} · positions {d.meta.previous ? `${fmtDateTime(d.meta.previous)} → ${fmtDateTime(d.meta.latest)}` : "need a second run"}</span>} />
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Publishers in charts" value={d.summary.publishers} provenance="observed" hint={`${d.summary.measured} with counter history`} />
          <Kpi label="Fastest growing" value={<span className="text-base">{rows[0]?.publisher.name ?? "—"}</span>} provenance="observed" hint={rows[0]?.per_day ? `${fmtCompact(rows[0].per_day)} ${unit.toLowerCase()}` : undefined} />
          <Kpi label="Gaining chart positions" value={d.summary.gaining_positions} provenance="observed" />
          <Kpi label="Losing chart positions" value={d.summary.losing_positions} provenance="observed" />
        </div>
        <Card className="overflow-hidden"><CardHeader title="Publishers" subtitle={`${unit} = gain in the public counter between the first and last daily snapshot, summed over the publisher's charting apps`} />
          <table className="data-table w-full text-sm">
            <thead><tr className="text-left text-xs text-muted"><th>Publisher</th><th className="text-right">Charting apps</th><th className="text-right">{unit}</th><th className="text-right">Chart positions</th><th className="text-right">Change</th><th className="text-right">Launches (90d)</th></tr></thead>
            <tbody>{rows.slice(0, 80).map((x: any, i: number) => <tr key={i}><td><PubLink p={x.publisher} /></td><td className="text-right text-xs">{x.apps_charting}</td>
              <td className="text-right tabular-nums">{x.per_day === null ? <span className="text-xs text-muted">Needs 2 days</span> : fmtInt(Math.round(x.per_day))}</td>
              <td className="text-right text-xs">{x.positions}</td>
              <td className="text-right text-xs">{x.positions_change === null ? "—" : x.positions_change > 0 ? <span className="text-emerald-600">+{x.positions_change}</span> : x.positions_change < 0 ? <span className="text-red-600">{x.positions_change}</span> : "="}</td>
              <td className="text-right text-xs">{x.launches_90d || "—"}</td></tr>)}</tbody>
          </table></Card>
      </>}
    </div>
  );
}

// ------------------------------------------------------------------ Publisher Market Share
export function PublisherMarketShare() {
  const p = useP({ store: "ios", country: "us" });
  const chart = p.get("chart", "free");
  const dark = useUi((s) => s.theme === "dark");
  const [metric, setMetric] = useState<"weighted_share" | "positions_share" | "revenue_share" | "downloads_share">("weighted_share");
  const q = useQuery({ queryKey: ["pub-share", p.store, p.country, chart], queryFn: () => api("/publisher-intel/market-share", { params: { store: p.store, country: p.country, chart } }) });
  const d = q.data;
  const rows = useMemo(() => (d?.publishers ?? []).slice().sort((a: any, b: any) => (b[metric] ?? 0) - (a[metric] ?? 0)), [d, metric]);
  const LABEL = { weighted_share: "Rank-weighted chart share", positions_share: "Share of chart positions", revenue_share: "Revenue share (est.)", downloads_share: "Download share (est.)" };
  return (
    <div className="space-y-4">
      <PageHeader title="Publisher Market Share" subtitle="How much of the charts each publisher owns: chart positions (observed, rank-weighted) and estimated revenue/download share" />
      <Picker p={p} games={false} extra={<Field label="Chart"><Select value={chart} onChange={(e) => p.set("chart", e.target.value)}><option value="free">Top Free</option><option value="paid">Top Paid</option><option value="grossing">Top Grossing</option><option value="all">All charts</option></Select></Field>} />
      {q.error ? <ErrorState error={q.error} onRetry={q.refetch} /> : !d ? <TableSkeleton /> : !d.summary ? <Card><EmptyState title={d.meta.message} /></Card> : <>
        <Meta m={d.meta} extra={<span>· {fmtDateTime(d.meta.captured_at)} · all collected categories</span>} />
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Chart positions" value={fmtInt(d.summary.positions)} provenance="observed" hint={`${d.summary.apps} apps · ${d.summary.publishers} publishers`} />
          <Kpi label="Top 5 publishers (rank-weighted)" value={pct(d.summary.top5_share)} provenance="observed" />
          <Kpi label="Concentration (HHI)" value={d.summary.hhi} provenance="observed" hint={d.summary.hhi > 2500 ? "Highly concentrated" : d.summary.hhi > 1500 ? "Moderately concentrated" : "Competitive (<1,500)"} />
          <Kpi label="Apps with revenue estimate" value={`${d.summary.estimated_apps}/${d.summary.apps}`} provenance="estimated" hint="Used for revenue/download share" />
        </div>
        <div className="flex flex-wrap gap-2">{(Object.keys(LABEL) as (keyof typeof LABEL)[]).map((k) => <Button key={k} size="sm" variant={metric === k ? "primary" : undefined} onClick={() => setMetric(k)}>{LABEL[k]}</Button>)}</div>
        <div className="grid gap-4 lg:grid-cols-2">
          <Card><CardHeader title={`${LABEL[metric]} · top 12 (%)`} />
            <div className="p-3"><EChart option={barOption(rows.slice(0, 12).map((x: any) => x.publisher.name), rows.slice(0, 12).map((x: any) => Math.round((x[metric] ?? 0) * 1000) / 10), true)} height={340} dark={dark} /></div></Card>
          <Card className="overflow-hidden"><CardHeader title="Publishers" />
            <div className="max-h-[400px] overflow-y-auto"><table className="data-table w-full table-fixed text-xs">
              <thead><tr className="text-left text-muted"><th className="w-2/5">Publisher</th><th className="text-right">Positions</th><th className="text-right">Best</th><th className="text-right">Weighted</th><th className="text-right">Revenue</th></tr></thead>
              <tbody>{rows.slice(0, 100).map((x: any, i: number) => <tr key={i}><td className="truncate">{x.publisher.id ? <Link to={`/publishers/${x.publisher.id}`} className="hover:underline">{x.publisher.name}</Link> : x.publisher.name}</td>
                <td className="text-right">{x.positions} <span className="text-muted">({x.top10} top 10)</span></td><td className="text-right">#{x.best_rank}</td>
                <td className="text-right tabular-nums">{pct(x.weighted_share)}</td><td className="text-right tabular-nums">{pct(x.revenue_share)}</td></tr>)}</tbody>
            </table></div></Card>
        </div>
        <p className="text-[11px] text-muted">Rank-weighted share gives each position 1/rank (a #1 counts 100× a #100), so it reflects visibility rather than raw counts.</p>
      </>}
    </div>
  );
}

// ------------------------------------------------------------------ Publisher Countries
export function PublisherCountries() {
  const p = useP({ store: "" });
  const dark = useUi((s) => s.theme === "dark");
  const q = useQuery({ queryKey: ["pub-countries", p.store, p.country], queryFn: () => api("/publisher-intel/countries", { params: { store: p.store || undefined, country: p.country } }) });
  const d = q.data;
  const known = (d?.chart_share ?? []).filter((x: any) => x.country !== "??");
  const unknownShare = (d?.chart_share ?? []).find((x: any) => x.country === "??");
  return (
    <div className="space-y-4">
      <PageHeader title="Publisher Countries" subtitle="Where developers are based, and which countries' studios own the chart positions" />
      <Card className="flex flex-wrap items-end gap-3 p-3">
        <Field label="Store"><Select value={p.store} onChange={(e) => p.set("store", e.target.value)}><option value="">Both stores</option><option value="google_play">Google Play</option><option value="ios">Apple App Store</option></Select></Field>
        <Field label="Charts in"><Select value={p.country} onChange={(e) => p.set("country", e.target.value)}>{["pk", "us"].map((c) => <option key={c} value={c}>{flag(c)} {cname(c.toUpperCase())}</option>)}</Select></Field>
      </Card>
      {q.error ? <ErrorState error={q.error} onRetry={q.refetch} /> : !d ? <TableSkeleton /> : <>
        <Meta m={d.meta} />
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Publishers with a known country" value={`${fmtInt(d.summary.with_country)} / ${fmtInt(d.summary.publishers)}`} provenance="observed" hint={`${d.summary.countries} countries`} />
          <Kpi label="Top HQ country" value={d.countries[0] ? `${flag(d.countries[0].country)} ${cname(d.countries[0].country)}` : "—"} provenance="observed" hint={d.countries[0] ? `${fmtInt(d.countries[0].publishers)} publishers` : undefined} />
          <Kpi label={`Biggest chart owner in ${p.country.toUpperCase()}`} value={known[0] ? `${flag(known[0].country)} ${cname(known[0].country)}` : "—"} provenance="observed" hint={known[0] ? `${pct(known[0].weighted_share)} of rank-weighted positions` : undefined} />
          <Kpi label="Chart positions with known HQ" value={pct(d.summary.chart_positions ? d.summary.chart_positions_known / d.summary.chart_positions : null, 0)} provenance="observed" hint="Apple doesn't publish developer countries; coverage grows as ads/legal data match more developers" />
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          <Card><CardHeader title={`Who owns the ${p.country.toUpperCase()} charts · by developer HQ (%)`} subtitle={`Rank-weighted; ${pct(unknownShare?.weighted_share)} of positions belong to developers with no published country`} />
            <div className="p-3">{known.length ? <EChart option={barOption(known.slice(0, 12).map((x: any) => cname(x.country)), known.slice(0, 12).map((x: any) => Math.round(x.weighted_share * 1000) / 10), true)} height={340} dark={dark} /> : <EmptyState title="No charts collected" />}</div></Card>
          <Card className="overflow-hidden"><CardHeader title="Chart share by HQ country" />
            <div className="max-h-[400px] overflow-y-auto"><table className="data-table w-full text-xs">
              <thead><tr className="text-left text-muted"><th>Country</th><th className="text-right">Positions</th><th className="text-right">Weighted</th><th className="text-right">Publishers</th><th>Biggest</th></tr></thead>
              <tbody>{d.chart_share.map((x: any) => <tr key={x.country}><td>{x.country === "??" ? <span className="text-muted">Not published</span> : <>{flag(x.country)} {cname(x.country)}</>}</td>
                <td className="text-right">{fmtInt(x.positions)}</td><td className="text-right tabular-nums">{pct(x.weighted_share)}</td><td className="text-right">{x.publishers}</td>
                <td className="truncate text-muted">{x.top_publishers.join(", ")}</td></tr>)}</tbody>
            </table></div></Card>
        </div>
        <Card className="overflow-hidden"><CardHeader title="Publishers by HQ country" subtitle="All collected publishers with a known country" />
          <div className="grid gap-x-6 gap-y-1 p-4 text-xs sm:grid-cols-2 lg:grid-cols-4">{d.countries.map((c: any) => <div key={c.country} className="flex justify-between gap-2"><span>{flag(c.country)} {cname(c.country)}</span><b>{fmtInt(c.publishers)}</b></div>)}</div></Card>
      </>}
    </div>
  );
}

// ------------------------------------------------------------------ Publisher Advertising Activity
export function PublisherAds() {
  const p = useP();
  const qc = useQueryClient();
  const { canWrite } = useAuth();
  const q = useQuery({ queryKey: ["pub-ads", p.store, p.country], queryFn: () => api("/publisher-intel/ads", { params: { store: p.store, country: p.country } }) });
  const scan = useMutation({ mutationFn: () => post(`/publisher-intel/ads/scan?store=${p.store}&country=${p.country}&limit=40`), onSuccess: () => qc.invalidateQueries({ queryKey: ["pub-ads"] }) });
  const d = q.data;
  const region = d?.summary.region ?? "us";
  const rows = (d?.publishers ?? []).slice().sort((a: any, b: any) => ((b.ads?.regions?.[region]?.[1] ?? -1) - (a.ads?.regions?.[region]?.[1] ?? -1)) || b.positions - a.positions);
  return (
    <div className="space-y-4">
      <PageHeader title="Publisher Advertising Activity" subtitle="Which chart publishers are buying ads on Google (Search, YouTube, Display, Play), how many and in what formats"
        actions={canWrite && <Button size="sm" onClick={() => scan.mutate()} disabled={scan.isPending}><RefreshCw size={14} className={scan.isPending ? "animate-spin" : ""} />{scan.isPending ? "Scanning (≈1 min)…" : "Scan top 40 publishers"}</Button>} />
      <Picker p={p} games={false} />
      {q.error ? <ErrorState error={q.error} onRetry={q.refetch} /> : !d ? <TableSkeleton /> : <>
        <Meta m={d.meta} />
        {d.summary.scanned === 0 && <Notice>No publishers scanned for this store yet. Use "Scan top 40 publishers" (the daily collection also does it).</Notice>}
        {scan.data?.stopped && <Notice>{scan.data.message}</Notice>}
        {scan.data && !scan.data.stopped && <Notice>Scanned {scan.data.scanned} publishers (others were scanned in the last 7 days).</Notice>}
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Publishers scanned" value={`${d.summary.scanned} / ${d.summary.publishers}`} provenance="observed" hint="Top publishers by chart positions" />
          <Kpi label="Verified advertisers found" value={d.summary.matched} provenance="observed" />
          <Kpi label={`Advertising in ${region.toUpperCase()} (last 30 days)`} value={d.summary.advertising_in_region} provenance="observed" />
          <Kpi label="Formats in recent ads" value={<span className="text-base">{Object.entries(d.summary.formats).map(([f, n]: any) => `${f} ${n}`).join(" · ") || "—"}</span>} provenance="observed" />
        </div>
        <Card className="overflow-hidden"><CardHeader title="Publishers" subtitle="Matched by legal/seller name; check the advertiser name column" />
          <div className="overflow-x-auto"><table className="data-table w-full text-xs">
            <thead><tr className="text-left text-muted"><th>Publisher</th><th className="text-right" title="Chart positions">Pos.</th><th>Verified advertiser</th><th className="text-right">Ads (all time)</th><th className="text-right">US · 30d</th><th className="text-right">PK · 30d</th><th>Formats</th><th>Last seen</th></tr></thead>
            <tbody>{rows.map((x: any, i: number) => { const a = x.ads; return <tr key={i}><td><PubLink p={x.publisher} /></td><td className="text-right text-xs">{x.positions}</td>
              {!a ? <td colSpan={6} className="text-xs text-muted">Not scanned yet</td>
                : a.status === "no_match" ? <td colSpan={6} className="text-xs text-muted">No verified Google advertiser named "{a.query}"</td>
                : a.status === "ambiguous" ? <td colSpan={6} className="text-xs text-muted">Several Google advertisers share this name ({a.candidates?.slice(0, 3).map((c: any) => `${c.name} ${c.country}`).join(", ")}); not matched to avoid a wrong answer</td>
                : a.status === "error" || a.status === "rate_limited" ? <td colSpan={6} className="text-xs text-amber-600">{a.status === "rate_limited" ? "Google paused requests; retried on the next scan" : "Scan failed; retried on the next scan"}</td>
                : <><td className="text-xs"><a href={a.url} target="_blank" rel="noreferrer" className="text-brand-700 hover:underline">{a.advertiser_name}</a> <span className="text-muted">{flag(a.advertiser_country)}</span></td>
                  <td className="text-right text-xs tabular-nums">{adsRange(a.ads_low, a.ads_high)}</td>
                  <td className="text-right text-xs tabular-nums">{adsRange(a.regions?.us?.[0], a.regions?.us?.[1])}</td><td className="text-right text-xs tabular-nums">{adsRange(a.regions?.pk?.[0], a.regions?.pk?.[1])}</td>
                  <td className="text-xs">{Object.keys(a.formats || {}).join(", ") || "—"}</td><td className="text-xs">{fmtDate(a.last_shown)}</td></>}
            </tr>; })}</tbody>
          </table></div></Card>
        <p className="text-[11px] text-muted">Google Ads Transparency Center lists ads from verified advertisers. Meta, TikTok and Apple Search Ads aren't included (their libraries need an approved account). Counts are Google's own ranges.</p>
      </>}
    </div>
  );
}

/** Per-publisher advertising card used on the publisher profile. */
export function PublisherAdsCard({ id }: { id: string }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["pub-ads-one", id], queryFn: () => api(`/publisher-intel/${id}/ads`), staleTime: 10 * 60_000 });
  const refresh = useMutation({ mutationFn: () => api(`/publisher-intel/${id}/ads`, { params: { refresh: true } }), onSuccess: (r) => qc.setQueryData(["pub-ads-one", id], r) });
  const a = q.data;
  return (
    <Card id="ads"><CardHeader title="Advertising activity" subtitle="Google Ads Transparency Center"
      actions={<Button size="sm" variant="ghost" onClick={() => refresh.mutate()} disabled={refresh.isPending}><RefreshCw size={12} className={refresh.isPending ? "animate-spin" : ""} /></Button>} />
      <div className="space-y-2 p-4 text-xs">{!a ? <span className="text-muted">Checking…</span> : a.status === "matched" ? <>
        <div><a href={a.url} target="_blank" rel="noreferrer" className="font-medium text-brand-700 hover:underline">{a.advertiser_name} <ExternalLink size={10} className="inline" /></a> <span className="text-muted">{flag(a.advertiser_country)} verified advertiser</span></div>
        <div className="grid grid-cols-3 gap-2 text-center">
          <div className="rounded border border-app p-2"><div className="text-muted">All time</div><b>{adsRange(a.ads_low, a.ads_high)}</b></div>
          <div className="rounded border border-app p-2"><div className="text-muted">US · 30d</div><b>{adsRange(a.regions?.us?.[0], a.regions?.us?.[1])}</b></div>
          <div className="rounded border border-app p-2"><div className="text-muted">PK · 30d</div><b>{adsRange(a.regions?.pk?.[0], a.regions?.pk?.[1])}</b></div>
        </div>
        <div className="text-muted">Formats: {Object.entries(a.formats || {}).map(([f, n]: any) => `${f} ${n}`).join(" · ") || "—"} · last seen {fmtDate(a.last_shown)}</div>
      </> : a.status === "no_match" ? <span className="text-muted">No verified Google advertiser found for "{a.query}".{a.candidates?.length ? ` Closest: ${a.candidates.slice(0, 3).map((c: any) => c.name).join(", ")}.` : ""}</span>
        : a.status === "ambiguous" ? <span className="text-muted">Several Google advertisers share the name "{a.query}" in different countries; not matched, to avoid showing the wrong company's ads.</span>
        : a.status === "rate_limited" ? <span className="text-amber-600">Google paused requests from this network for a while; use the refresh button later.</span>
        : <span className="text-amber-600">Couldn't reach Google Ads Transparency; retry later.</span>}</div>
    </Card>
  );
}

/** Revenue, installs and growth card used on the publisher profile. */
export function PublisherMetricsCard({ id, store }: { id: string; store: string }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["pub-metrics", id], queryFn: () => api(`/publisher-intel/${id}/metrics`) });
  const fetchMore = useMutation({ mutationFn: () => api(`/publisher-intel/${id}/metrics`, { params: { fetch: true } }), onSuccess: (r) => qc.setQueryData(["pub-metrics", id], r) });
  const m = q.data;
  if (!m) return <Card id="revenue" className="p-4 text-xs text-muted">Loading revenue and growth…</Card>;
  const g = m.growth ?? {};
  return (
    <Card id="revenue"><CardHeader title="Revenue & growth" subtitle={m.revenue.period ? `Revenue period ${m.revenue.period}` : "AppGazers 30-day bands + daily public counters"}
      actions={m.revenue.not_fetched > 0 && <Button size="sm" onClick={() => fetchMore.mutate()} disabled={fetchMore.isPending}>{fetchMore.isPending ? "Fetching…" : `Estimate ${m.revenue.not_fetched} more apps`}</Button>} />
      <div className="grid grid-cols-2 gap-3 p-4 text-xs md:grid-cols-4">
        <div><div className="text-muted">Revenue · 30d <ProvenanceBadge p="estimated" /></div><div className="text-lg font-semibold">{money(m.revenue.value)}</div><div className="text-muted">{m.revenue.apps_estimated}/{m.revenue.apps} apps estimated</div></div>
        <div><div className="text-muted">Downloads · 30d <ProvenanceBadge p="estimated" /></div><div className="text-lg font-semibold">{m.revenue.downloads ? fmtCompact(m.revenue.downloads) : "—"}</div></div>
        <div id="growth"><div className="text-muted">{g.metric === "installs" ? "Installs/day" : "Ratings/day"} <ProvenanceBadge p="observed" /></div><div className="text-lg font-semibold">{g.per_day === null || g.per_day === undefined ? "—" : fmtInt(Math.round(g.per_day))}</div>
          <div className="text-muted">{g.from ? `${fmtDate(g.from)} → ${fmtDate(g.to)} · ${g.apps} apps` : "Needs two daily snapshots"}</div></div>
        <div><div className="text-muted">Chart positions <ProvenanceBadge p="observed" /></div><div className="text-lg font-semibold">{g.chart_positions ?? "—"}</div>
          <div className="text-muted">{g.chart_positions_prev !== null && g.chart_positions_prev !== undefined ? `was ${g.chart_positions_prev} · launches 90d: ${m.launches.last_90d}` : `launches 90d: ${m.launches.last_90d}`}</div></div>
      </div>
      {store === "google_play" && m.installs_counter && <p className="px-4 text-xs">Lifetime installs (exact public counters, {m.installs_counter_apps} apps): <b>{fmtInt(m.installs_counter)}</b></p>}
      {m.revenue.by_app.length > 0 && <ul className="space-y-1 border-t border-app p-4 text-xs">{m.revenue.by_app.slice(0, 6).map((a: any) => <li key={a.id} className="flex items-center justify-between gap-2">
        <Link to={`/apps/${a.id}`} className="flex min-w-0 items-center gap-2 hover:underline"><AppIcon src={a.icon_url} name={a.name} size={20} /><span className="truncate">{a.name}</span></Link>
        <span className="shrink-0 text-muted">{a.revenue_display} · {a.downloads_display}</span></li>)}</ul>}
    </Card>
  );
}

// ------------------------------------------------------------------ section picker
const SECTIONS: Record<string, { title: string; anchor: string; blurb: string }> = {
  profile: { title: "Publisher Profile", anchor: "", blurb: "KPIs, portfolio, categories, competitors and launches for one publisher" },
  portfolio: { title: "Publisher Portfolio", anchor: "portfolio", blurb: "Every app of a publisher with rating, installs or downloads and best rank" },
  downloads: { title: "Publisher Downloads", anchor: "revenue", blurb: "Lifetime installs (exact counters), 30-day downloads and installs per day across a publisher's apps" },
  categories: { title: "Publisher Categories", anchor: "categories", blurb: "Category mix of a publisher's apps" },
  "top-apps": { title: "Top Publisher Applications", anchor: "portfolio", blurb: "A publisher's apps ranked by ratings, with installs and best chart rank" },
  launches: { title: "Publisher Launch History", anchor: "launches", blurb: "Release dates and launch cadence" },
  competitors: { title: "Publisher Competitors", anchor: "competitors", blurb: "Publishers competing in the same store categories" },
};

export function PublisherSection() {
  const { section = "profile" } = useParams();
  const s = SECTIONS[section] ?? SECTIONS.profile;
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const open = (id: number) => nav(`/publishers/${id}${s.anchor ? `#${s.anchor}` : ""}`);
  const found = useQuery({ queryKey: ["pubs-find", q], queryFn: () => api<any>("/publishers", { params: { q, page_size: 12 } }), enabled: q.trim().length >= 2 });
  const top = useQuery({ queryKey: ["pubs-top"], queryFn: () => api<any>("/publishers", { params: { sort: "ratings", page_size: 12 } }) });
  const tracked = useQuery({ queryKey: ["my-apps-all"], queryFn: async () => {
    const [own, comp] = await Promise.all([api<any>("/my-apps", { params: { kind: "own" } }), api<any>("/my-apps", { params: { kind: "competitor" } })]);
    return [...(own.data ?? []), ...(comp.data ?? [])];
  } });
  const trackedPubs = useMemo(() => { const m = new Map<number, any>(); for (const a of tracked.data ?? []) if (a.publisher?.id) m.set(a.publisher.id, { ...a.publisher, store: a.store }); return [...m.values()]; }, [tracked.data]);
  const Tile = ({ p }: { p: any }) => <button onClick={() => open(p.id)} className="flex min-w-0 flex-col rounded-lg border border-app p-2 text-left hover:bg-gray-50 dark:hover:bg-white/5">
    <span className="truncate text-sm font-medium">{p.name}</span><span className="text-[11px] text-muted">{p.store === "google_play" ? "Google Play" : p.store === "ios" ? "App Store" : ""}{p.apps ? ` · ${p.apps} apps` : ""}</span></button>;
  return (
    <div className="space-y-4">
      <PageHeader title={s.title} subtitle={`${s.blurb}. Pick a publisher to open it.`} />
      <Card className="p-4"><div className="relative"><Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
        <Input className="pl-8" autoFocus placeholder="Search collected publishers" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        {q.trim().length >= 2 && <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">{(found.data?.data ?? []).map((p: any) => <Tile key={p.id} p={p} />)}
          {found.data && !found.data.data.length && <p className="text-sm text-muted">No collected publisher matches. Use <Link to="/search" className="text-brand-700 underline">Live Search</Link> with "Developer portfolio".</p>}</div>}
      </Card>
      {trackedPubs.length > 0 && <Card><CardHeader title="Publishers of your tracked apps" /><div className="grid gap-2 p-4 sm:grid-cols-2 lg:grid-cols-4">{trackedPubs.map((p) => <Tile key={p.id} p={p} />)}</div></Card>}
      <Card><CardHeader title="Biggest publishers by ratings" /><div className="grid gap-2 p-4 sm:grid-cols-2 lg:grid-cols-4">{(top.data?.data ?? []).map((p: any) => <Tile key={p.id} p={p} />)}</div></Card>
    </div>
  );
}
