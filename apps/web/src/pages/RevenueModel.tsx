import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { fmtInt } from "@/lib/utils";
import { Badge, Card, CardHeader, EmptyState, Kpi, Notice, PageHeader, ProvenanceBadge, Skeleton, Tip } from "@/components/ui";

export function RevenueModel() {
  const { data } = useQuery({ queryKey: ["revenue-model"], queryFn: () => api("/revenue-model") });
  if (!data) return <Skeleton className="h-64" />;
  const ready = data.status === "ready";
  return (
    <div className="space-y-4">
      <PageHeader title="Revenue Model" subtitle={<>Competitor revenue estimated from their real Play installs × your own revenue per install <ProvenanceBadge p="estimated" /></>} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Kpi label="Status" value={<Badge tone={ready ? "green" : "amber"}>{ready ? "Calibrated" : data.status === "mixed_currency" ? "Mixed currencies" : "Needs your revenue"}</Badge>} />
        <Kpi label="Calibration apps" value={data.apps.length} hint={`Last ${data.window_days} days of imports`} />
        <Kpi label="Currency" value={data.currency ?? "—"} />
        <Kpi label="Backtest error (median)" value={data.backtest?.available ? `${data.backtest.median_abs_pct_error}%` : "—"} hint={data.backtest?.available ? "Leave-one-out across your apps" : data.backtest?.reason ?? "Needs 2+ apps with revenue"} />
      </div>
      {!ready ? (
        <Card><EmptyState title="Import your own revenue to turn this on">
          {data.message} Go to <Link className="text-brand-700 underline" to="/my-apps">My Applications</Link> → <b>Import downloads</b>.
          Example row: <code>2026-10-01,ww,1520,12.40,USD</code>. Export daily installs and revenue from Play Console (Statistics / Earnings reports) and keep one currency.
        </EmptyState></Card>
      ) : (
        <Card className="overflow-x-auto">
          <CardHeader title="Your apps used for calibration" subtitle="Revenue per install = revenue ÷ downloads over the imported days" />
          <table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>App</th><th>Category</th><th className="text-right">Downloads</th><th className="text-right">Revenue</th><th className="text-right">Revenue / install</th><th className="text-right">Days</th></tr></thead>
            <tbody>{data.apps.map((a: any) => <tr key={a.app_id}><td><Link className="hover:underline" to={`/apps/${a.app_id}`}>{a.name}</Link></td><td className="text-xs">{a.genre}</td>
              <td className="text-right">{fmtInt(a.downloads)}</td><td className="text-right">{a.revenue.toLocaleString()} {a.currency}</td><td className="text-right font-semibold">{a.rpi} {a.currency}</td><td className="text-right">{a.days}</td></tr>)}</tbody></table>
          {data.backtest?.available && <table className="data-table mx-4 my-3 text-xs"><thead><tr className="text-left text-muted"><th>Backtest app</th><th className="text-right">Actual</th><th className="text-right">Predicted from your other apps</th><th className="text-right">Error</th></tr></thead>
            <tbody>{data.backtest.leave_one_out.map((b: any) => <tr key={b.app}><td>{b.app}</td><td className="text-right">{b.actual.toLocaleString()}</td><td className="text-right">{b.predicted.toLocaleString()}</td><td className="text-right">{b.abs_pct_error}%</td></tr>)}</tbody></table>}
        </Card>
      )}
      <Card className="p-4"><pre className="whitespace-pre-wrap text-xs leading-relaxed text-muted">{data.method}</pre></Card>
      <Notice>Estimates appear on Google Play competitor pages (Installs panel), the Tracked Competitors list, the Dashboard and exports. App Store competitors can't be estimated this way: Apple publishes no install counts.</Notice>
    </div>
  );
}

/** Small cell: estimated revenue for a window with range tooltip. */
export function RevenueCell({ r, window = "last_7d" }: { r: any; window?: "last_day" | "last_7d" | "last_30d" }) {
  if (!r) return <span className="text-xs text-muted">—</span>;
  if (!r.available) return <Tip content={r.reason}><span className="text-xs italic text-muted">{r.reason?.startsWith("Import") ? "Import your revenue" : "n/a"}</span></Tip>;
  const w = r[window];
  if (!w || w.value === null) return <Tip content={w?.reason}><span className="text-xs italic text-muted">needs history</span></Tip>;
  return <Tip content={<>Estimated: {w.installs?.toLocaleString()} installs × {r.rpi} {r.currency}/install ({r.basis}). Range {w.low.toLocaleString()}–{w.high.toLocaleString()}. Confidence {Math.round(r.confidence * 100)}%.{w.complete === false ? ` Only ${w.days_covered} days covered.` : ""}</>}>
    <span className="whitespace-nowrap text-xs tabular-nums">~{Math.round(w.value).toLocaleString()} {r.currency}{w.complete === false ? "…" : ""} <span className="rounded bg-sky-100 px-1 text-[9px] font-semibold text-sky-800 dark:bg-sky-500/15 dark:text-sky-300">EST</span></span>
  </Tip>;
}
