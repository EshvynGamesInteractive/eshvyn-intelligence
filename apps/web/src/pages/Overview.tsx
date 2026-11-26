import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { fmtDateTime, fmtInt } from "@/lib/utils";
import { Card, CardHeader, ErrorState, Kpi, PageHeader, Skeleton, StatusBadge } from "@/components/ui";
import { AppCell } from "@/components/AppCells";
import { ALL_FEATURES } from "@eshvyn/shared";

export function Overview() {
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["overview"], queryFn: () => api("/overview") });
  const statusCounts = ALL_FEATURES.reduce<Record<string, number>>((acc, f) => ({ ...acc, [f.status]: (acc[f.status] ?? 0) + 1 }), {});
  if (error) return <ErrorState error={error} onRetry={refetch} />;
  const c = data?.counts;
  return (
    <div className="space-y-5">
      <PageHeader title="Overview" subtitle={<>Data as of {data ? fmtDateTime(data.data_as_of) : "…"} · Apple App Store public data (observed)</>} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {isLoading ? Array.from({ length: 6 }).map((_, i) => <Card key={i} className="p-4"><Skeleton className="h-12" /></Card>) : (
          <>
            <Kpi label="Apps tracked" value={fmtInt(c.apps)} provenance="observed" />
            <Kpi label="Games" value={fmtInt(c.games)} provenance="observed" />
            <Kpi label="Publishers" value={fmtInt(c.publishers)} provenance="observed" />
            <Kpi label="Rank observations" value={fmtInt(c.rank_snapshots)} provenance="observed" />
            <Kpi label="Reviews" value={fmtInt(c.reviews)} provenance="observed" />
            <Kpi label="Watchlists" value={fmtInt(c.watchlists)} />
          </>
        )}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="🇵🇰 Top free games in Pakistan (App Store)" subtitle="Latest observed chart snapshot" actions={<Link to="/pakistan" className="text-xs text-brand-700 hover:underline">Pakistan Games →</Link>} />
          <div className="divide-y divide-[var(--border)]">
            {(data?.pk_top_free_games ?? []).map((a: any, i: number) => (
              <div key={a.id} className="flex items-center gap-3 px-4 py-2.5">
                <span className="w-5 text-sm font-semibold text-muted">{i + 1}</span>
                <AppCell a={a} />
                <span className="ml-auto text-xs text-muted">{a.primary_genre}</span>
              </div>
            ))}
            {data && data.pk_top_free_games.length === 0 && <p className="p-4 text-sm text-muted">No Pakistan chart collected yet. Run a collection job in Admin → Jobs.</p>}
          </div>
        </Card>
        <Card>
          <CardHeader title="Data sources" subtitle="Provider status" actions={<Link to="/admin/providers" className="text-xs text-brand-700 hover:underline">Manage →</Link>} />
          <ul className="space-y-1.5 p-4 text-xs">
            {(data?.sources ?? []).map((s: any) => (
              <li key={s.key} className="flex items-center justify-between gap-2">
                <span className="truncate">{s.name}</span><StatusBadge s={s.status} />
              </li>
            ))}
          </ul>
        </Card>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Recent collection jobs" />
          <table className="data-table w-full text-xs">
            <thead><tr className="text-left text-muted"><th>#</th><th>Source</th><th>Type</th><th>Records</th><th>Status</th><th>Finished</th></tr></thead>
            <tbody>
              {(data?.recent_jobs ?? []).map((j: any) => (
                <tr key={j.id}><td>{j.id}</td><td>{j.source}</td><td>{j.type}</td><td>{fmtInt(j.records)}</td><td><StatusBadge s={j.status} /></td><td>{fmtDateTime(j.finished_at)}</td></tr>
              ))}
            </tbody>
          </table>
        </Card>
        <Card>
          <CardHeader title="Build progress" subtitle="Feature status across all 326 tracked features (FEATURE_MATRIX.json)" />
          <div className="flex flex-wrap gap-2 p-4">
            {Object.entries(statusCounts).map(([s, n]) => (
              <div key={s} className="flex items-center gap-2 rounded-lg border border-app px-3 py-2 text-sm"><StatusBadge s={s} /><span className="font-semibold">{n}</span></div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
