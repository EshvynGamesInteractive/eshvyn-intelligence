import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { EChart } from "@eshvyn/charts";
import { api } from "@/lib/api";
import { useUi } from "@/lib/store";
import { flag, fmtDate, fmtInt } from "@/lib/utils";
import { Badge, Card, CardHeader, EmptyState, Notice, ProvenanceBadge, Select, Skeleton } from "@/components/ui";

const METRICS: Record<string, string> = { rating_count: "Ratings count", max_installs: "Install counter (Play)", min_installs: "Install bracket (Play, lower bound)", rating: "Rating" };

/** Observed daily history: ratings count, install bracket, rating, change log, 7/30-day growth. */
export function HistoryTab({ appId }: { appId: string }) {
  const dark = useUi((s) => s.theme === "dark");
  const [days, setDays] = useState(90);
  const [metric, setMetric] = useState("rating_count");
  const { data, isLoading, error } = useQuery({ queryKey: ["history", appId, days], queryFn: () => api(`/apps/${appId}/history`, { params: { days } }) });
  const option = useMemo(() => {
    const series = Object.entries<any[]>(data?.series ?? {}).map(([cc, pts]) => ({
      name: cc.toUpperCase(), type: "line", step: metric === "min_installs" ? "end" : undefined, showSymbol: pts.length < 30,
      data: pts.filter((p) => p[metric] !== null && p[metric] !== undefined).map((p) => [p.date, p[metric]]),
    })).filter((s) => s.data.length);
    return { tooltip: { trigger: "axis" }, legend: { bottom: 0 }, grid: { left: 70, right: 16, top: 16, bottom: 40 },
      xAxis: { type: "time" }, yAxis: { type: metric === "min_installs" ? "log" : "value", scale: true,
        axisLabel: { formatter: (v: number) => Intl.NumberFormat("en", { notation: "compact" }).format(v) } }, series };
  }, [data, metric]);
  if (isLoading) return <Skeleton className="h-72" />;
  if (error) return <Notice>{String((error as any).message)}</Notice>;
  const hasPoints = (option.series as any[]).length > 0;
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card className="lg:col-span-2">
        <CardHeader title="Observed history" subtitle={<>Daily snapshots of the public listing <ProvenanceBadge p="observed" /></>} actions={<>
          <Select className="h-8 text-xs" value={metric} onChange={(e) => setMetric(e.target.value)}>{Object.entries(METRICS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>
          <Select className="h-8 text-xs" value={days} onChange={(e) => setDays(Number(e.target.value))}>{[30, 90, 365].map((d) => <option key={d} value={d}>{d} days</option>)}</Select>
        </>} />
        <div className="p-3">{hasPoints ? <EChart option={option} height={300} dark={dark} /> : <EmptyState title="No values for this metric yet">Install brackets exist only for Google Play apps. History starts on the first day Eshvyn collected this app.</EmptyState>}</div>
        <div className="px-4 pb-4 text-xs text-muted">{data.meta.note}</div>
      </Card>
      <div className="space-y-4">
        <Card>
          <CardHeader title="Rating-count growth" subtitle="Observed, per storefront" />
          <div className="space-y-2 p-4 text-sm">{Object.entries<any>(data.metrics).map(([cc, m]) => (
            <div key={cc} className="rounded-lg border border-app p-2">
              <div className="flex justify-between text-xs"><span>{flag(cc)} {cc.toUpperCase()} · {m.days_of_history} days of history</span><span className="text-muted">as of {fmtDate(m.as_of)}</span></div>
              <div className="mt-1 grid grid-cols-2 gap-2 text-xs">
                <div>7 days: <b>{m.ratings_delta_7d === null ? <span className="font-normal text-muted">needs ≥4 days</span> : `+${fmtInt(m.ratings_delta_7d)}`}</b></div>
                <div>30 days: <b>{m.ratings_delta_30d === null ? <span className="font-normal text-muted">needs ≥15 days</span> : `+${fmtInt(m.ratings_delta_30d)}`}</b></div>
              </div>
            </div>))}
            {!Object.keys(data.metrics).length && <p className="text-xs text-muted">No rating counts recorded yet.</p>}
          </div>
        </Card>
        <Card>
          <CardHeader title="Change log" subtitle="Versions, install brackets, price, renames" />
          <ul className="max-h-72 space-y-1.5 overflow-y-auto p-4 text-xs">{data.changes.map((c: any, i: number) => (
            <li key={i} className="flex gap-2"><span className="w-20 shrink-0 text-muted">{fmtDate(c.date)}</span><Badge tone={c.kind === "version" ? "blue" : c.kind === "installs_bracket" ? "green" : "gray"}>{c.kind.replace("_", " ")}</Badge><span>{c.text}</span></li>))}
            {!data.changes.length && <li className="text-muted">No changes observed yet. Changes appear once two daily snapshots differ.</li>}
          </ul>
        </Card>
      </div>
    </div>
  );
}

function windowText(w: any) {
  if (!w || w.value === null || w.value === undefined) return <span className="text-sm font-normal italic text-muted">{w?.reason ?? "Not enough history"}</span>;
  return <>{fmtInt(w.value)}{!w.complete && <span className="ml-1 text-xs font-normal text-muted">({w.days_covered}d so far)</span>}</>;
}

/** Google Play installs per day / 7d / 30d / month from the public page install counter. */
export function InstallsPanel({ appId }: { appId: string }) {
  const dark = useUi((s) => s.theme === "dark");
  const { data } = useQuery({ queryKey: ["history", appId, 365], queryFn: () => api(`/apps/${appId}/history`, { params: { days: 365 } }) });
  const m = data?.installs;
  const option = useMemo(() => ({ tooltip: { trigger: "axis" }, grid: { left: 60, right: 16, top: 16, bottom: 28 }, xAxis: { type: "time" },
    yAxis: { type: "value", axisLabel: { formatter: (v: number) => Intl.NumberFormat("en", { notation: "compact" }).format(v) } },
    series: [{ name: "Installs/day", type: "bar", data: (m?.daily ?? []).filter((d: any) => d.installs !== null).map((d: any) => [d.date, d.installs]) }] }), [m]);
  if (!data) return null;
  if (!m) return null;
  return (
    <Card>
      <CardHeader title="Installs (Google Play, worldwide)" subtitle={<>{m.source} <ProvenanceBadge p="observed" /></>} />
      <div className="grid grid-cols-2 gap-3 p-4 md:grid-cols-4">
        <div><div className="text-xs text-muted">Last day{m.last_day?.averaged_over_days ? ` (avg of ${m.last_day.averaged_over_days}d)` : ""}</div><div className="text-xl font-semibold">{m.last_day?.value !== null && m.last_day?.value !== undefined ? fmtInt(m.last_day.value) : <span className="text-sm font-normal italic text-muted">{m.last_day?.reason ?? "Not enough history"}</span>}</div></div>
        <div><div className="text-xs text-muted">Last 7 days</div><div className="text-xl font-semibold">{windowText(m.last_7d)}</div></div>
        <div><div className="text-xs text-muted">Last 30 days</div><div className="text-xl font-semibold">{windowText(m.last_30d)}</div></div>
        <div><div className="text-xs text-muted">Lifetime counter</div><div className="text-xl font-semibold">{fmtInt(m.counter)}</div><div className="text-[11px] text-muted">as of {fmtDate(m.as_of)}</div></div>
      </div>
      <RevenueEstimateRow appId={appId} />
      {m.daily.length > 0 && <div className="px-3"><EChart option={option} height={200} dark={dark} /></div>}
      {m.by_month.length > 0 && <table className="data-table mx-4 mb-2 text-xs"><thead><tr className="text-left text-muted"><th>Month</th><th className="text-right">Installs</th><th className="text-right">Days covered</th></tr></thead>
        <tbody>{m.by_month.map((r: any) => <tr key={r.month}><td>{r.month}</td><td className="text-right">{fmtInt(r.installs)}</td><td className="text-right">{r.days_covered}</td></tr>)}</tbody></table>}
      <p className="px-4 pb-4 text-[11px] text-muted">{m.note} Earlier months aren't available from free sources; history starts the first day Eshvyn collected this app.</p>
    </Card>
  );
}

/** First-party imported downloads/revenue by day / week / month (own apps only). */
export function ActualsTab({ appId }: { appId: string }) {
  const dark = useUi((s) => s.theme === "dark");
  const [g, setG] = useState("month");
  const { data, error } = useQuery({ queryKey: ["actuals", appId, g], queryFn: () => api(`/my-apps/${appId}/actuals`, { params: { granularity: g } }) });
  const option = useMemo(() => ({ tooltip: { trigger: "axis" }, legend: { bottom: 0 }, grid: { left: 60, right: 60, top: 16, bottom: 40 },
    xAxis: { type: "category", data: (data?.data ?? []).map((r: any) => r.period) },
    yAxis: [{ type: "value", name: "Downloads" }, { type: "value", name: "Revenue" }],
    series: [{ name: "Downloads", type: "bar", data: (data?.data ?? []).map((r: any) => r.downloads) },
      { name: "Revenue", type: "line", yAxisIndex: 1, data: (data?.data ?? []).map((r: any) => r.revenue) }] }), [data]);
  if (error) return <Notice>{String((error as any).message)}</Notice>;
  return (
    <Card>
      <CardHeader title="Your actual downloads & revenue (imported)" subtitle={<>From your console exports <ProvenanceBadge p="first_party" /></>}
        actions={<Select className="h-8 text-xs" value={g} onChange={(e) => setG(e.target.value)}><option value="day">Per day</option><option value="week">Per week</option><option value="month">Per month</option></Select>} />
      {!data ? <Skeleton className="m-4 h-40" /> : !data.data.length ? <EmptyState title="No imported data yet">In My Applications, use “Import downloads” with columns date,country,downloads (optional revenue,currency). You can import past months from your console exports.</EmptyState> : <>
        <div className="p-3"><EChart option={option} height={260} dark={dark} /></div>
        <table className="data-table mx-4 mb-3 text-xs"><thead><tr className="text-left text-muted"><th>Period</th><th className="text-right">Downloads</th><th className="text-right">Revenue</th><th className="text-right">Days with data</th><th>Countries</th></tr></thead>
          <tbody>{data.data.slice().reverse().map((r: any) => <tr key={r.period}><td>{r.period}</td><td className="text-right">{fmtInt(r.downloads)}</td>
            <td className="text-right">{r.revenue !== null ? `${r.revenue.toLocaleString()} ${r.revenue_currency}` : r.revenue_currency === "mixed" ? "mixed currencies" : "—"}</td>
            <td className="text-right">{r.days_with_data}</td><td>{r.countries.join(", ").toUpperCase()}</td></tr>)}</tbody></table>
        <p className="px-4 pb-4 text-[11px] text-muted">{data.meta.note}</p></>}
    </Card>
  );
}


function RevenueEstimateRow({ appId }: { appId: string }) {
  const { data: r } = useQuery({ queryKey: ["rev-est", appId], queryFn: () => api(`/apps/${appId}/revenue-estimate`) });
  if (!r) return null;
  const cell = (k: string, label: string) => {
    const w = r[k];
    return <div><div className="text-xs text-muted">{label}</div><div className="text-lg font-semibold">{w && w.value !== null
      ? <>~{Math.round(w.value).toLocaleString()} {r.currency}<div className="text-[11px] font-normal text-muted">{Math.round(w.low).toLocaleString()}–{Math.round(w.high).toLocaleString()}{w.complete === false ? ` · ${w.days_covered}d so far` : ""}</div></>
      : <span className="text-sm font-normal italic text-muted">{w?.reason ?? "—"}</span>}</div></div>;
  };
  return <div className="mx-4 mb-3 rounded-lg border border-sky-200 bg-sky-50/50 p-3 dark:border-sky-500/30 dark:bg-sky-500/5">
    <div className="mb-2 flex items-center gap-2 text-xs font-semibold">Revenue (estimated) <ProvenanceBadge p="estimated" />
      <a href="/revenue" className="font-normal text-brand-700 hover:underline">how it's calculated</a></div>
    {r.available ? <div className="grid grid-cols-3 gap-3">{cell("last_day", "Last day")}{cell("last_7d", "Last 7 days")}{cell("last_30d", "Last 30 days")}</div>
      : r.appgazers?.available ? <div className="flex flex-wrap items-baseline justify-between gap-2">
          <div><div className="text-xs text-muted">Worldwide gross in-app spend ({r.appgazers.period_label || "30d"})</div><div className="text-lg font-semibold">{r.appgazers.revenue_display}</div></div>
          {r.appgazers.downloads_display && <div className="text-xs text-muted">Est. downloads: <b>{r.appgazers.downloads_display}</b> (AppGazers 80% band)</div>}
        </div>
      : <p className="text-xs text-muted">{r.reason}</p>}
  </div>;
}
