import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQueries, useQuery } from "@tanstack/react-query";
import { EChart, barOption, rankOption } from "@eshvyn/charts";
import { api, type AppRow } from "@/lib/api";
import { useUi } from "@/lib/store";
import { flag, fmtDate, fmtDateTime, fmtInt, fmtPrice } from "@/lib/utils";
import { AppIcon, Card, CardHeader, EmptyState, ErrorState, Field, Notice, PageHeader, ProvenanceBadge, Select, TableSkeleton } from "@/components/ui";
import { AppCell, DownloadsCell, PlayInstallsCell, RankDelta, Stars } from "@/components/AppCells";
import { useMeta } from "./Charts";

// ------------------------------------------------------------------ Trending
export function Trending() {
  const [sp, setSp] = useSearchParams();
  const store = sp.get("store") ?? "ios";
  const country = sp.get("country") ?? "pk";
  const category_id = sp.get("category_id") ?? (store === "google_play" ? "GAME" : "6014");
  const chart = sp.get("chart") ?? "free";
  const days = sp.get("days") ?? "7";
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); n.set(k, v); if (k === "store") n.delete("category_id"); setSp(n, { replace: true }); };
  const { countries, categories } = useMeta(store);
  const { data, isLoading, error } = useQuery({ queryKey: ["trending", store, country, category_id, chart, days], queryFn: () => api("/trending", { params: { store, country, category_id, chart, days } }) });
  return (
    <div className="space-y-4">
      <PageHeader title="Trending Apps" subtitle="Biggest observed rank gains inside the selected window" />
      <Card className="flex flex-wrap gap-3 p-3"><Field label="Store"><Select value={store} onChange={(e) => set("store", e.target.value)}><option value="ios">Apple App Store</option><option value="google_play">Google Play</option></Select></Field>
        <Field label="Country"><Select value={country} onChange={(e) => set("country", e.target.value)}>{countries.map((c) => <option key={c.code} value={c.code}>{flag(c.code)} {c.name}</option>)}</Select></Field>
        <Field label="Category"><Select value={category_id} onChange={(e) => set("category_id", e.target.value)}>{categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Field>
        <Field label="Chart"><Select value={chart} onChange={(e) => set("chart", e.target.value)}><option value="free">Free</option><option value="paid">Paid</option><option value="grossing">Grossing</option></Select></Field>
        <Field label="Window"><Select value={days} onChange={(e) => set("days", e.target.value)}>{[1, 7, 30, 90].map((d) => <option key={d} value={d}>{d} days</option>)}</Select></Field>
      </Card>
      {error && <ErrorState error={error} />}
      <Card className="overflow-hidden">
        {isLoading ? <TableSkeleton /> : !data?.data.length ? <EmptyState title="Not enough history yet">{data?.meta.message}</EmptyState> : (
          <table className="data-table w-full text-sm">
            <thead><tr className="text-left text-xs text-muted"><th>Change</th><th>Now</th><th>Before</th><th>App</th><th>Category</th><th>{store === "google_play" ? "Installs (worldwide, ≥)" : "Est. downloads"}</th></tr></thead>
            <tbody>{data.data.map((a: any) => (
              <tr key={a.id}><td><RankDelta change={a.change} isNew={a.previous_rank === null} /></td><td className="font-semibold">#{a.rank}</td><td className="text-xs">{a.previous_rank ? `#${a.previous_rank}` : ">100"}</td><td><AppCell a={a} /></td><td className="text-xs">{a.primary_genre}</td><td>{store === "google_play" ? <PlayInstallsCell m={a.play_installs} /> : <DownloadsCell m={a.downloads_lifetime} />}</td></tr>
            ))}</tbody>
          </table>
        )}
      </Card>
    </div>
  );
}

// ------------------------------------------------------------------ Pakistan
export function Pakistan() {
  const [sp, setSp] = useSearchParams();
  const store = sp.get("store") ?? "ios";
  const chart = sp.get("chart") ?? "free";
  const exclude = (sp.get("exclude_puzzle") ?? "true") === "true";
  const dark = useUi((s) => s.theme === "dark");
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); n.set(k, v); if (k === "store") n.delete("category_id"); setSp(n, { replace: true }); };
  const { data, isLoading, error } = useQuery({ queryKey: ["pk", store, chart, exclude], queryFn: () => api("/pakistan/games", { params: { store, chart, exclude_puzzle: exclude } }) });
  const mix = data?.meta.genre_mix ?? [];
  return (
    <div className="space-y-4">
      <PageHeader title="🇵🇰 Pakistan Games Intelligence" subtitle={<>Games charting in Pakistan · {store === "google_play" ? "Google Play" : "Apple App Store"} · captured {fmtDateTime(data?.meta.captured_at)} <ProvenanceBadge p="observed" /></>} />
      <Card className="flex flex-wrap items-end gap-3 p-3"><Field label="Store"><Select value={store} onChange={(e) => set("store", e.target.value)}><option value="ios">Apple App Store</option><option value="google_play">Google Play</option></Select></Field>
        <Field label="Chart"><Select value={chart} onChange={(e) => set("chart", e.target.value)}><option value="free">Top Free (download proxy)</option><option value="paid">Top Paid</option><option value="grossing">Top Grossing (revenue proxy)</option></Select></Field>
        <label className="flex items-center gap-2 pb-2 text-sm"><input type="checkbox" checked={exclude} onChange={(e) => set("exclude_puzzle", String(e.target.checked))} />Exclude puzzle games</label>
        <span className="ml-auto pb-2 text-xs text-muted">{data?.data.length ?? 0} unique games across collected charts</span>
      </Card>
      {error && <ErrorState error={error} />}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2 overflow-hidden">
          <CardHeader title="Charting games" subtitle="Sorted by overall Games rank, then best sub-genre rank" />
          {isLoading ? <TableSkeleton /> : !data?.data.length ? <EmptyState title="No Pakistan chart data yet">Run a chart collection including country “pk”.</EmptyState> : (
            <div className="max-h-[620px] overflow-auto">
              <table className="data-table w-full text-sm">
                <thead><tr className="text-left text-xs text-muted"><th>Games rank</th><th>Game</th><th>Sub-genre</th><th>Best sub-genre rank</th><th>Rating</th><th className="text-right">Ratings</th><th>{store === "google_play" ? "Installs (worldwide, ≥)" : "Est. downloads (PK)"}</th><th>Released</th></tr></thead>
                <tbody>{data.data.map((a: any) => {
                  const sub = Object.entries(a.ranks).filter(([k]) => k !== "overall_games").sort((x: any, y: any) => x[1] - y[1])[0] as [string, number] | undefined;
                  return (
                    <tr key={a.id}><td className="font-semibold">{a.ranks.overall_games ? `#${a.ranks.overall_games}` : "—"}</td><td><AppCell a={a} size={28} /></td>
                      <td className="text-xs">{a.primary_genre}</td><td className="text-xs">{sub ? `#${sub[1]}` : "—"}</td><td className="text-xs"><Stars v={a.rating} /></td>
                      <td className="text-right text-xs tabular-nums">{fmtInt(a.rating_count)}</td><td>{store === "google_play" ? <PlayInstallsCell m={a.play_installs} /> : <DownloadsCell m={a.downloads_lifetime} />}</td><td className="text-xs">{fmtDate(a.release_date)}</td></tr>
                  );
                })}</tbody>
              </table>
            </div>
          )}
        </Card>
        <div className="space-y-4">
          <Card><CardHeader title="Genre mix" subtitle="Share of charting games by primary genre" />
            <div className="p-3">{mix.length ? <EChart option={barOption(mix.slice(0, 12).map((m: any) => m[0]), mix.slice(0, 12).map((m: any) => m[1]), true)} height={300} dark={dark} /> : <EmptyState title="No data" />}</div></Card>
          <Card><CardHeader title="Most present publishers" />
            <ul className="space-y-1 p-4 text-xs">{(data?.meta.top_publishers ?? []).map(([n, c]: [string, number]) => <li key={n} className="flex justify-between"><span className="truncate">{n}</span><b>{c}</b></li>)}</ul></Card>
          <EmergingStudios />
          <Card className="p-4"><div className="space-y-1.5 text-xs text-muted"><b className="text-current">Limitations</b>{(data?.meta.limitations ?? []).map((l: string) => <p key={l}>• {l}</p>)}</div></Card>
        </div>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ Compare
export function Compare() {
  const ids = useUi((s) => s.compare);
  const dark = useUi((s) => s.theme === "dark");
  const apps = useQueries({ queries: ids.map((id) => ({ queryKey: ["app", String(id)], queryFn: () => api(`/apps/${id}`) })) });
  const loaded = apps.map((q) => q.data).filter(Boolean) as any[];
  const ranks = useQueries({
    queries: loaded.map((a) => {
      const p = a.chart_presence.find((c: any) => c.category_id === "0") ?? a.chart_presence[0];
      return { queryKey: ["ranks-cmp", a.id, p?.country, p?.category_id, p?.chart], enabled: !!p,
        queryFn: () => api(`/apps/${a.id}/ranks`, { params: { country: p.country, category_id: p.category_id, chart: p.chart, days: 90 } }).then((r) => ({ name: `${a.name} (${p.country.toUpperCase()} ${p.chart})`, points: r.data.map((x: any) => [x.t + "Z", x.rank]) })) };
    }),
  });
  const series = ranks.map((r) => r.data).filter(Boolean) as any[];
  const option = useMemo(() => rankOption(series), [JSON.stringify(series)]);
  if (!ids.length) return <><PageHeader title="Competitor Comparison" /><Card><EmptyState title="Nothing to compare yet">Select 2–6 apps in the <Link to="/apps" className="text-brand-700 underline">App Explorer</Link> and click Compare.</EmptyState></Card></>;
  const rows: [string, (a: any) => React.ReactNode][] = [
    ["Store", (a) => a.store === "google_play" ? "Google Play" : "Apple App Store"], ["Play installs (worldwide, ≥)", (a) => a.store === "google_play" ? <PlayInstallsCell m={a.play_installs} /> : "—"],
    ["Publisher", (a) => a.publisher?.name ?? "—"], ["Category", (a) => a.primary_genre], ["Rating", (a) => <Stars v={a.rating} />],
    ["Ratings count", (a) => fmtInt(a.rating_count)], ["Price", (a) => fmtPrice(a.price, a.currency)], ["Released", (a) => fmtDate(a.release_date)],
    ["Last update", (a) => fmtDate(a.current_version_date)], ["Version", (a) => a.current_version], ["Size", (a) => a.file_size_bytes ? `${(a.file_size_bytes / 1e6).toFixed(0)} MB` : "—"],
    ["Best rank", (a) => a.chart_presence[0] ? `#${a.chart_presence[0].best_rank} ${a.chart_presence[0].country.toUpperCase()} ${a.chart_presence[0].chart}` : "—"],
    ["Est. downloads (lifetime, US)", (a) => <DownloadsCell m={a.downloads_lifetime} compact={false} />], ["Est. downloads (lifetime, PK)", (a) => <DownloadsCell m={a.estimates_by_country?.pk?.downloads_lifetime} compact={false} />],
    ["Est. downloads (30d)", (a) => <DownloadsCell m={a.downloads_30d} />], ["Revenue (30d)", () => <span className="text-xs italic text-muted">Insufficient data</span>],
  ];
  return (
    <div className="space-y-4">
      <PageHeader title="Competitor Comparison" subtitle={`${loaded.length} apps · observed metadata and rank history`} />
      <Card className="overflow-x-auto">
        <table className="data-table w-full text-sm">
          <thead><tr><th></th>{loaded.map((a) => <th key={a.id} className="text-left"><div className="flex items-center gap-2"><AppIcon src={a.icon_url} name={a.name} size={28} /><Link to={`/apps/${a.id}`} className="max-w-[180px] truncate hover:underline">{a.name}</Link></div></th>)}</tr></thead>
          <tbody>{rows.map(([label, fn]) => <tr key={label}><td className="text-xs text-muted">{label}</td>{loaded.map((a) => <td key={a.id} className="text-xs">{fn(a)}</td>)}</tr>)}</tbody>
        </table>
      </Card>
      <Card><CardHeader title="Rank history (90 days)" subtitle="Each app's primary observed chart" /><div className="p-3">{series.length ? <EChart option={option} height={320} dark={dark} /> : <EmptyState title="No chart presence for these apps" />}</div></Card>
      <Notice>Downloads are uncalibrated v0 estimates (EST) from real Apple rating counts. Revenue comparisons unlock with the revenue model (Milestone 3).</Notice>
    </div>
  );
}



function EmergingStudios() {
  const q = useQuery({ queryKey: ["pk-emerging"], queryFn: () => api("/pakistan/emerging-studios") });
  return <Card><CardHeader title="Emerging studios in PK charts" subtitle={q.data?.meta.rule} />
    <ul className="max-h-80 space-y-1.5 overflow-y-auto p-4 text-xs">{(q.data?.data ?? []).slice(0, 15).map((s: any) => (
      <li key={s.publisher_id}><a className="font-medium hover:underline" href={`/publishers/${s.publisher_id}`}>{s.name}</a> <span className="text-muted">· best PK #{s.best_pk_rank} · {s.portfolio_size} apps · since {s.first_release}</span>
        <div className="text-muted">{s.charting_games.map((g: any) => g.name).join(", ")}</div></li>))}
      {q.data && !q.data.data.length && <li className="text-muted">No studios match yet.</li>}</ul>
    {q.data && <p className="px-4 pb-3 text-[11px] text-muted">{q.data.meta.caveat}</p>}</Card>;
}
