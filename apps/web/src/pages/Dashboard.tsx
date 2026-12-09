import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { EChart, barOption } from "@eshvyn/charts";
import { api } from "@/lib/api";
import { useUi } from "@/lib/store";
import { fmtDate, fmtDateTime, fmtInt } from "@/lib/utils";
import { AppCell, DownloadsCell, ObservedInt, RankDelta, Stars } from "@/components/AppCells";
import { InstallWindows } from "@/components/InstallCells";
import { RevenueCell } from "@/pages/RevenueModel";
import { Badge, Card, CardHeader, EmptyState, ErrorState, Field, Kpi, Notice, PageHeader, Select, SourceTag, TableSkeleton } from "@/components/ui";

export function Dashboard() {
  const { data, isLoading, error } = useQuery({ queryKey: ["dashboard"], queryFn: () => api("/dashboard") });
  if (error) return <ErrorState error={error} />;
  const s = data?.summary;
  return (
    <div className="space-y-4">
      <PageHeader title="Executive Dashboard" subtitle="Your apps and competitors at a glance: observed public data and your imported actuals only" />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Kpi label="My apps" value={s?.own ?? "…"} />
        <Kpi label="Competitors" value={s?.competitors ?? "…"} />
        <Kpi label="In collected charts now" value={s?.charting ?? "…"} provenance="observed" />
        <Kpi label="Unread alerts" value={<Link to="/alerts" className="hover:underline">{s?.unread_alerts ?? "…"}</Link>} />
      </div>
      <Card className="overflow-x-auto">
        <CardHeader title="Tracked apps" subtitle={data?.meta.note} />
        {isLoading ? <TableSkeleton /> : !data.apps.length ? <EmptyState title="Nothing tracked yet">Use <Link className="text-brand-700 underline" to="/search">Live search</Link> to add your apps and competitors.</EmptyState> : (
          <table className="data-table w-full text-sm">
            <thead><tr className="text-left text-xs text-muted"><th>App</th><th>Tracked as</th><th>Rating</th><th className="text-right">Ratings</th><th>+Ratings 7d</th><th>+Ratings 30d</th><th>Installs (Play)</th><th>Installs day / 7d / 30d</th><th>Est. revenue (period shown)</th><th>Best chart rank</th><th>Est. downloads (iOS, US)</th><th>Actual downloads 30d</th></tr></thead>
            <tbody>{data.apps.map((a: any) => {
              const o = a.observed;
              const act = a.actual_downloads_30d?.find((x: any) => x.value !== null);
              return (
                <tr key={a.id}>
                  <td><AppCell a={a} /></td>
                  <td><Badge tone={a.tracked_kind === "own" ? "teal" : "violet"}>{a.tracked_kind === "own" ? "My app" : "Competitor"}</Badge></td>
                  <td className="text-xs"><Stars v={a.rating} tag /></td>
                  <td className="text-right text-xs tabular-nums"><ObservedInt v={a.rating_count} /></td>
                  <td className="text-xs">{o.ratings_delta_7d === null ? <span className="text-muted" title="Needs about 7 days of daily snapshots">{o.history_days}d history<SourceTag p="unavailable" /></span> : <span className="whitespace-nowrap">+{fmtInt(o.ratings_delta_7d)}<SourceTag p="observed" /></span>}</td>
                  <td className="text-xs">{o.ratings_delta_30d === null ? <span className="text-muted" title="Needs about 30 days of daily snapshots">—<SourceTag p="unavailable" /></span> : <span className="whitespace-nowrap">+{fmtInt(o.ratings_delta_30d)}<SourceTag p="observed" /></span>}</td>
                  <td className="text-xs">{o.install_bracket ? <span className="whitespace-nowrap">{o.install_bracket}<SourceTag p="observed" /></span> : <span className="text-muted" title={a.store === "ios" ? "Apple publishes no install counts" : "Not collected yet"}>n/a<SourceTag p="unavailable" /></span>}</td><td><InstallWindows m={a.play_install_counter} store={a.store} /></td><td>{a.tracked_kind === "competitor" ? <RevenueCell r={a.revenue_estimate} ag={a.appgazers_estimate} /> : <span className="text-xs text-muted">see Actuals</span>}</td>
                  <td className="text-xs">{o.best_rank ? <span>#{o.best_rank.rank} {o.best_rank.country.toUpperCase()} {o.best_rank.chart} <RankDelta change={o.best_rank.change} /><SourceTag p="observed" /></span> : <span className="text-muted">not charting</span>}</td>
                  <td>{a.store === "ios" ? <DownloadsCell m={a.downloads_lifetime} /> : <span className="text-xs text-muted">n/a for Play<SourceTag p="unavailable" /></span>}</td>
                  <td className="text-xs">{act ? <b className="whitespace-nowrap">{fmtInt(act.value)} <span className="font-normal text-muted">imported</span><SourceTag p="first_party" /></b> : <span className="text-muted">{a.tracked_kind === "own" ? "import CSV" : "not public"}<SourceTag p="unavailable" /></span>}</td>
                </tr>);
            })}</tbody>
          </table>)}
      </Card>
      <CompetitorLaunches />
      <Card>
        <CardHeader title="Recent observed changes" subtitle="Versions, install-bracket moves, prices, renames across tracked apps" />
        <ul className="divide-y divide-[var(--border)] text-sm">{(data?.changes ?? []).map((c: any, i: number) => (
          <li key={i} className="flex flex-wrap items-center gap-2 px-4 py-2"><span className="w-24 text-xs text-muted">{fmtDate(c.date)}</span>
            <Link to={`/apps/${c.app_id}`} className="font-medium hover:underline">{c.app}</Link><Badge>{c.kind.replace("_", " ")}</Badge><span className="text-xs">{c.text}</span></li>))}
          {data && !data.changes.length && <li className="p-4 text-xs text-muted">No changes yet. They appear once two daily snapshots of a tracked app differ.</li>}
        </ul>
      </Card>
    </div>
  );
}

export function Market() {
  const [sp, setSp] = useSearchParams();
  const store = sp.get("store") ?? "google_play";
  const country = sp.get("country") ?? "pk";
  const chart = sp.get("chart") ?? "free";
  const dark = useUi((s) => s.theme === "dark");
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); n.set(k, v); setSp(n, { replace: true }); };
  const ov = useQuery({ queryKey: ["market", store, country, chart], queryFn: () => api("/market/overview", { params: { store, country, chart } }) });
  const br = useQuery({ queryKey: ["breakouts", store, country], queryFn: () => api("/market/breakouts", { params: { store, country, days: 7 } }) });
  const m = ov.data?.data;
  return (
    <div className="space-y-4">
      <PageHeader title="Market Analysis" subtitle="Who occupies the observed game charts, and who is breaking out. Counts of chart positions, not downloads or revenue." />
      <Card className="flex flex-wrap gap-3 p-3">
        <Field label="Store"><Select value={store} onChange={(e) => set("store", e.target.value)}><option value="google_play">Google Play</option><option value="ios">App Store</option></Select></Field>
        <Field label="Country"><Select value={country} onChange={(e) => set("country", e.target.value)}>{["pk", "us"].map((c) => <option key={c} value={c}>{c.toUpperCase()}</option>)}</Select></Field>
        <Field label="Chart"><Select value={chart} onChange={(e) => set("chart", e.target.value)}><option value="free">Top Free games</option><option value="grossing">Top Grossing games</option><option value="paid">Top Paid games</option></Select></Field>
      </Card>
      {ov.error && <ErrorState error={ov.error} />}
      {ov.isLoading ? <TableSkeleton /> : !m ? <Card><EmptyState title="No chart data for this selection">{ov.data?.meta.message}</EmptyState></Card> : (<>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Chart size" value={m.chart_size} provenance="observed" hint={`Captured ${fmtDateTime(m.captured_at)}`} />
          <Kpi label="Top-5 publisher concentration" value={`${Math.round(m.concentration_top5_publishers * 100)}%`} hint="Share of chart positions" />
          <Kpi label="Released in last 12 months" value={m.released_last_12_months} hint="Games currently in this chart" />
          <Kpi label="Median install bracket" value={m.median_install_bracket ? `${fmtInt(m.median_install_bracket)}+` : "n/a"} hint="Play only, lower bounds" />
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          <Card><CardHeader title="Genre share of chart positions" /><div className="p-3"><EChart option={barOption(m.genre_share.slice(0, 12).map((g: any) => g.name), m.genre_share.slice(0, 12).map((g: any) => g.apps), true)} height={320} dark={dark} /></div></Card>
          <Card><CardHeader title="Publisher share of chart positions" /><div className="p-3"><EChart option={barOption(m.publisher_share.slice(0, 12).map((g: any) => g.name), m.publisher_share.slice(0, 12).map((g: any) => g.apps), true)} height={320} dark={dark} /></div></Card>
        </div>
        <Card className="overflow-x-auto"><CardHeader title="Newest games in this chart" subtitle="Released within 12 months" />
          <table className="data-table w-full text-sm"><tbody>{m.new_entrants.map((a: any) => <tr key={a.id}><td><AppCell a={a} /></td><td className="text-xs">{a.primary_genre}</td><td className="text-xs">{fmtDate(a.release_date)}</td><td className="text-xs"><Stars v={a.rating} /></td></tr>)}</tbody></table>
          {!m.new_entrants.length && <EmptyState title="No games released in the last 12 months are in this chart" />}</Card>
      </>)}
      <Card className="overflow-x-auto">
        <CardHeader title="Breakout apps (7 days)" subtitle={br.data?.meta.rule ?? "New chart entries or 10+ place climbs, across all collected categories"} />
        {br.isLoading ? <TableSkeleton rows={4} /> : !br.data?.data.length ? <EmptyState title="No breakouts yet">{br.data?.meta.message}</EmptyState> : (
          <table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>App</th><th>Chart</th><th>Now</th><th>Before</th></tr></thead>
            <tbody>{br.data.data.map((a: any) => <tr key={a.id}><td><AppCell a={a} /></td><td className="text-xs">{a.category_id} · {a.chart}</td><td className="font-semibold">#{a.rank}</td><td className="text-xs">{a.entered ? <Badge tone="violet">New entry</Badge> : `#${a.previous_rank}`}</td></tr>)}</tbody></table>)}
      </Card>
      <Notice>All figures are counts from the public top charts Eshvyn collected. They show visibility, not download or revenue share.</Notice>
    </div>
  );
}


function CompetitorLaunches() {
  const q = useQuery({ queryKey: ["competitor-launches"], queryFn: () => api("/competitor-launches", { params: { days: 365 } }) });
  return <Card className="overflow-x-auto"><CardHeader title="Competitor launch patterns (12 months)" subtitle={q.data?.meta.note} />
    {!q.data?.data.length ? <p className="p-4 text-xs text-muted">{q.data ? `No releases in the last 12 months among ${q.data.meta.studios} tracked competitor studio(s).` : "Loading…"}</p> :
      <table className="data-table w-full text-sm"><tbody>{q.data.data.slice(0, 15).map((a: any) => <tr key={a.id}><td><AppCell a={a} /></td><td className="text-xs">{a.primary_genre}</td><td className="text-xs">{fmtDate(a.release_date)}</td></tr>)}</tbody></table>}</Card>;
}
