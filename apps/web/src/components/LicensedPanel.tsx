import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { flag, fmtDate, fmtInt } from "@/lib/utils";
import { Button, Card, CardHeader, ProvenanceBadge, Skeleton } from "@/components/ui";

export function useLicensed(appId: number | string) {
  return useQuery({ queryKey: ["licensed", String(appId)], queryFn: () => api(`/apps/${appId}/licensed-estimates`), staleTime: 5 * 60_000 });
}

const money = (v: number, c = "USD") => `${Math.round(v).toLocaleString()} ${c}`;

/** Appfigures licensed estimates: downloads + revenue per day / 7d / 30d / month, top countries. */
export function LicensedPanel({ appId }: { appId: number }) {
  const qc = useQueryClient();
  const { data, isLoading } = useLicensed(appId);
  const refresh = useMutation({ mutationFn: () => api(`/apps/${appId}/licensed-estimates`, { params: { refresh: true } }),
    onSuccess: (d) => qc.setQueryData(["licensed", String(appId)], d) });
  if (isLoading) return <Skeleton className="h-24" />;
  if (!data) return null;
  if (!data.configured) return (
    <Card className="border-dashed p-3 text-xs text-muted">
      <b className="text-current">Revenue & downloads for any app (Appfigures):</b> not connected. Add your Appfigures Personal Access Token to <code>.env</code> as <code>ESHVYN_APPFIGURES_TOKEN</code> and restart the API.
    </Card>);
  if (!data.available) return <Card className="p-3 text-xs"><b>Appfigures estimates:</b> <span className="text-red-600">{data.error || data.reason || "No data"}</span>
    <Button size="sm" className="ml-2" onClick={() => refresh.mutate()} disabled={refresh.isPending}>Retry</Button></Card>;
  const k = (label: string, w: any, sub?: string) => (
    <div><div className="text-xs text-muted">{label}</div>
      <div className="text-lg font-semibold">{money(w.revenue, data.currency)}</div>
      <div className="text-xs text-muted">{fmtInt(w.downloads)} downloads{sub ? ` · ${sub}` : ""}</div></div>);
  return (
    <Card>
      <CardHeader title="Downloads & revenue (Appfigures)" subtitle={<>{data.label} · data to {fmtDate(data.as_of)} <ProvenanceBadge p="licensed" /></>}
        actions={<Button size="sm" onClick={() => refresh.mutate()} disabled={refresh.isPending}><RefreshCw size={14} className={refresh.isPending ? "animate-spin" : ""} />Refresh</Button>} />
      {data.error && <p className="px-4 pt-2 text-xs text-red-600">Last refresh failed: {data.error} (showing previous data)</p>}
      <div className="grid grid-cols-3 gap-3 p-4">
        {k("Last day", data.last_day, fmtDate(data.last_day.date))}
        {k("Last 7 days", data.last_7d)}
        {k("Last 30 days", data.last_30d)}
      </div>
      <div className="grid gap-4 px-4 pb-4 md:grid-cols-2">
        <table className="data-table text-xs"><thead><tr className="text-left text-muted"><th>Month</th><th className="text-right">Downloads</th><th className="text-right">Revenue</th></tr></thead>
          <tbody>{data.by_month.slice().reverse().map((m: any) => <tr key={m.month}><td>{m.month}{m.days < 28 ? ` (${m.days}d)` : ""}</td><td className="text-right">{fmtInt(m.downloads)}</td><td className="text-right">{money(m.revenue, data.currency)}</td></tr>)}</tbody></table>
        <table className="data-table text-xs"><thead><tr className="text-left text-muted"><th>Top countries (30d)</th><th className="text-right">Downloads</th><th className="text-right">Revenue</th></tr></thead>
          <tbody>{data.by_country_30d.slice(0, 10).map((c: any) => <tr key={c.country}><td>{flag(c.country)} {c.country.toUpperCase()}</td><td className="text-right">{fmtInt(c.downloads)}</td><td className="text-right">{money(c.revenue, data.currency)}</td></tr>)}</tbody></table>
      </div>
      <p className="px-4 pb-3 text-[11px] text-muted">{data.revenue_note} {data.currency_note} These are Appfigures' model estimates, not figures from Google or Apple.</p>
    </Card>
  );
}
