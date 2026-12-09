import { Link } from "react-router-dom";
import { AppIcon } from "@/components/ui";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { fmtInt } from "@/lib/utils";
import { Badge, Card, CardHeader, EmptyState, Kpi, Notice, PageHeader, ProvenanceBadge, Skeleton, SourceTag, Tip } from "@/components/ui";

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
      <MarketRevenue />
      <Card>
        <CardHeader title="How your calibrated model works" />
        <ol className="list-decimal space-y-2 py-4 pl-9 pr-4 text-xs leading-relaxed">
          <li><b>Calibration.</b> For each of your own apps with imported downloads and revenue (last {data.window_days} days): revenue per install = total revenue ÷ total downloads.</li>
          <li><b>Estimate.</b> A Google Play competitor's revenue in a window = its observed installs in that window (public install-counter change) × revenue per install. The rate is the median of your apps in the same category, else of all your apps. The range is the min–max across your apps (×0.5–×2 with a single app).</li>
          <li><b>Backtest.</b> With 2+ calibration apps, each of your apps is predicted from the others and the error is shown above.</li>
        </ol>
        <p className="border-t border-app px-4 py-2 text-[11px] text-muted">Assumes competitors monetize like your apps. Ignores country mix, price tiers and the ads vs IAP split. Your revenue stays private to your organization.</p>
      </Card>
      <Notice>Estimates appear on Google Play competitor pages (Installs panel), the Tracked Competitors list, the Dashboard and exports. App Store competitors can't be estimated this way: Apple publishes no install counts.</Notice>
    </div>
  );
}

const WINDOW_LABEL = { last_day: "1d", last_7d: "7d", last_30d: "30d" } as const;

/** Days spanned by a provider period label such as "Oct 27 – Nov 26, 2026"; null when it can't be read. */
export function periodDays(label?: string | null): number | null {
  if (!label) return null;
  const parts = label.split(/\s+[–-]\s+/);
  if (parts.length !== 2) return null;
  const year = (parts[1].match(/\d{4}/) || [])[0];
  const a = new Date(/\d{4}/.test(parts[0]) ? parts[0] : `${parts[0]}, ${year}`);
  const b = new Date(parts[1]);
  if (isNaN(+a) || isNaN(+b)) return null;
  let d = Math.round((+b - +a) / 86_400_000);
  if (d < 0) { a.setFullYear(a.getFullYear() - 1); d = Math.round((+b - +a) / 86_400_000); }
  return d > 0 ? d : null;
}

/**
 * Estimated revenue for one tracked app. Every value states its own period and source, so the
 * column heading must stay period-neutral ("Est. revenue"). The calibrated model is used for the
 * requested window; an AppGazers band is shown only with its own (≈30-day) period, never relabelled.
 */
export function RevenueCell({ r, ag, window = "last_7d" }: { r: any; ag?: any; window?: "last_day" | "last_7d" | "last_30d" }) {
  const wl = WINDOW_LABEL[window];
  if (r?.available) {
    const w = r[window];
    if (w && w.value !== null && w.value !== undefined) {
      return <Tip content={<>Eshvyn calibrated model, {wl}: {w.installs?.toLocaleString()} observed installs × {r.rpi} {r.currency}/install ({r.basis}). Range {w.low.toLocaleString()}–{w.high.toLocaleString()}. Confidence {Math.round(r.confidence * 100)}%.{w.complete === false ? ` Only ${w.days_covered} days covered.` : ""}</>}>
        <span className="whitespace-nowrap text-xs tabular-nums" data-revenue-period={wl}>~{Math.round(w.value).toLocaleString()} {r.currency}{w.complete === false ? "…" : ""}<SourceTag p="estimated" />
          <span className="block text-[10px] text-muted">{wl}{w.complete === false ? ` (${w.days_covered}d so far)` : ""} · Eshvyn model</span></span>
      </Tip>;
    }
  }
  if (ag?.available) {
    const days = periodDays(ag.period_label);
    const period = days ? `${days}d` : "period not stated";
    return <Tip content={<>AppGazers 80% band, worldwide gross in-app spend for {ag.period_label || "an unstated period"}. This is not a {wl} figure.{r?.available ? ` Eshvyn ${wl} estimate unavailable: ${r[window]?.reason ?? "needs history"}.` : ""}</>}>
      <span className="whitespace-nowrap text-xs tabular-nums" data-revenue-period={days ? `${days}d` : "unknown"}>{ag.revenue_display}<SourceTag p="estimated" />
        <span className="block text-[10px] text-muted">{period} · AppGazers{ag.period_label ? ` (${ag.period_label})` : ""}</span></span>
    </Tip>;
  }
  if (!r) return <span className="text-xs text-muted" title="No revenue estimate source for this app">—</span>;
  if (!r.available) return <Tip content={r.reason}><span className="text-xs italic text-muted">{r.reason?.startsWith("Import") ? "Import your revenue" : "n/a"}<SourceTag p="unavailable" /></span></Tip>;
  return <Tip content={r[window]?.reason}><span className="text-xs italic text-muted">{wl}: needs history<SourceTag p="unavailable" /></span></Tip>;
}


/** Market revenue that needs no imports: AppGazers 30-day bands for today's top-grossing games. */
function MarketRevenue() {
  const q = useQuery({ queryKey: ["mshare", "rev-page"], queryFn: () => api("/app-intel/market-share", { params: { store: "google_play", country: "pk", chart: "grossing" } }) });
  const d = q.data;
  if (!d) return <Skeleton className="h-40" />;
  const apps = (d.apps ?? []).slice(0, 10);
  return (
    <Card className="overflow-hidden">
      <CardHeader title="Market revenue now · Top Grossing games (Google Play, Pakistan chart)"
        subtitle={<>Worldwide 30-day in-app revenue bands for the chart's apps ({d.meta.covered}/{d.meta.chart_size} estimated) <ProvenanceBadge p="estimated" /></>}
        actions={<><Link to="/market-share?chart=grossing" className="text-xs text-brand-700 hover:underline">Market share →</Link><Link to="/revenue-per-download?chart=grossing" className="text-xs text-brand-700 hover:underline">Revenue per download →</Link></>} />
      {apps.length ? <table className="data-table w-full text-sm">
        <thead><tr className="text-left text-xs text-muted"><th>Rank</th><th>App</th><th className="text-right">Revenue (30d)</th><th className="text-right">Downloads (30d)</th><th className="text-right">Revenue share</th></tr></thead>
        <tbody>{apps.map((a: any) => <tr key={a.id}><td className="text-xs text-muted">#{a.rank}</td>
          <td><Link to={`/apps/${a.id}`} className="flex items-center gap-2 hover:text-brand-700"><AppIcon src={a.icon_url} name={a.name} size={24} /><span className="truncate">{a.name}</span></Link></td>
          <td className="text-right">{a.revenue_display}</td><td className="text-right text-xs">{a.downloads_display}</td>
          <td className="text-right tabular-nums">{a.revenue_share === null ? "—" : `${(a.revenue_share * 100).toFixed(1)}%`}</td></tr>)}</tbody>
      </table> : <EmptyState title="No estimates fetched for this chart yet"><Link to="/market-share?chart=grossing" className="text-brand-700 underline">Open Market Share</Link> and use Refresh data.</EmptyState>}
      <p className="px-4 py-2 text-[11px] text-muted">Source: {d.meta.source}. Period {d.summary.period}.</p>
    </Card>
  );
}
