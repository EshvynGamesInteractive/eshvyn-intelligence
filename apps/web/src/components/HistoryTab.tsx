import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { EChart } from "@eshvyn/charts";
import { api } from "@/lib/api";
import { useUi } from "@/lib/store";
import { flag, fmtDate, fmtInt } from "@/lib/utils";
import { Badge, Card, CardHeader, EmptyState, Notice, ProvenanceBadge, Select, Skeleton } from "@/components/ui";

const METRICS: Record<string, string> = { rating_count: "Ratings count", min_installs: "Install bracket (Play, lower bound)", rating: "Rating" };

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
