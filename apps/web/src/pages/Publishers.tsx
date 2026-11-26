import { LiveSearch } from "@/components/LiveSearch";
import { useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient, keepPreviousData } from "@tanstack/react-query";
import { ExternalLink, RefreshCw } from "lucide-react";
import { EChart, pieOption } from "@eshvyn/charts";
import { api, post } from "@/lib/api";
import { useUi } from "@/lib/store";
import { fmtDate, fmtInt, fmtPrice } from "@/lib/utils";
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Input, Kpi, MetricValue, PageHeader, Select, Skeleton, TableSkeleton } from "@/components/ui";
import { AppCell, DownloadsCell, PlayInstallsCell, Stars } from "@/components/AppCells";

export function PublisherList() {
  const [sel, setSel] = useState<number[]>([]);
  const navigate = useNavigate();
  const [sp, setSp] = useSearchParams();
  const q = sp.get("q") ?? "";
  const sort = sp.get("sort") ?? "apps";
  const page = Number(sp.get("page") ?? 1);
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); if (k !== "page") n.set("page", "1"); setSp(n, { replace: true }); };
  const { data, isLoading, error } = useQuery({ queryKey: ["publishers", q, sort, page], queryFn: () => api("/publishers", { params: { q, sort, page, page_size: 50 } }), placeholderData: keepPreviousData });
  const pages = data ? Math.ceil(data.meta.total / 50) : 1;
  return (
    <div className="space-y-4">
      <PageHeader actions={<Button size="sm" disabled={sel.length < 2} onClick={() => navigate(`/publishers/compare?${sel.map((x) => "ids=" + x).join("&")}`)}>Compare selected ({sel.length})</Button>} title="Publisher Explorer" subtitle={`${fmtInt(data?.meta.total)} publishers collected from Apple App Store and Google Play`} />
      <LiveSearch initialKind="publisher" />
      <Card className="flex flex-wrap gap-3 p-3">
        <Input className="w-72" placeholder="Filter collected publishers" defaultValue={q} onKeyDown={(e) => e.key === "Enter" && set("q", (e.target as HTMLInputElement).value)} />
        <Select value={sort} onChange={(e) => set("sort", e.target.value)}><option value="apps">Most apps</option><option value="ratings">Most ratings</option><option value="name">Name</option></Select>
      </Card>
      {error && <ErrorState error={error} />}
      <Card className="overflow-hidden">
        {isLoading ? <TableSkeleton /> : (
          <table className="data-table w-full text-sm">
            <thead><tr className="text-left text-xs text-muted"><th></th><th>Publisher</th><th className="text-right">Apps tracked</th><th className="text-right">Total ratings</th><th>Country</th></tr></thead>
            <tbody>{(data?.data ?? []).map((p: any) => (
              <tr key={p.id}><td><input type="checkbox" aria-label={`Select ${p.name}`} checked={sel.includes(p.id)} onChange={(e) => setSel(e.target.checked ? [...sel, p.id].slice(0, 6) : sel.filter((x: number) => x !== p.id))} /></td><td><Link to={`/publishers/${p.id}`} className="font-medium hover:text-brand-700 hover:underline">{p.name}</Link></td>
                <td className="text-right tabular-nums">{p.apps}</td><td className="text-right tabular-nums">{fmtInt(p.total_ratings)}</td>
                <td className="text-xs text-muted">{p.country ?? "Unknown"}</td></tr>
            ))}</tbody>
          </table>
        )}
        <div className="flex items-center justify-between border-t border-app px-3 py-2 text-xs">
          <span>Page {page} of {pages}</span>
          <div className="flex gap-2"><Button size="sm" disabled={page <= 1} onClick={() => set("page", String(page - 1))}>Previous</Button><Button size="sm" disabled={page >= pages} onClick={() => set("page", String(page + 1))}>Next</Button></div>
        </div>
      </Card>
    </div>
  );
}

export function PublisherProfile() {
  const { id } = useParams();
  const qc = useQueryClient();
  const dark = useUi((s) => s.theme === "dark");
  const { data: p, isLoading, error } = useQuery({ queryKey: ["publisher", id], queryFn: () => api(`/publishers/${id}`) });
  const refresh = useMutation({ mutationFn: () => post(`/publishers/${id}/refresh`), onSuccess: () => qc.invalidateQueries({ queryKey: ["publisher", id] }) });
  const [filter, setFilter] = useState<"all" | "games">("all");
  const genres = useMemo(() => (p?.genres ?? []).map(([name, value]: [string, number]) => ({ name, value })), [p]);
  if (error) return <ErrorState error={error} />;
  if (isLoading || !p) return <Skeleton className="h-64" />;
  const apps = p.apps.filter((a: any) => filter === "all" || a.is_game);
  return (
    <div className="space-y-4">
      <PageHeader title={p.name} subtitle={<>{p.store === "google_play" ? "Google Play developer" : "Apple developer ID"} {p.external_id}{p.seller_name && ` · Seller: ${p.seller_name}`} · Country: {p.country ?? "unknown"}</>}
        actions={<>
          <Button size="sm" onClick={() => refresh.mutate()} disabled={refresh.isPending}><RefreshCw size={14} className={refresh.isPending ? "animate-spin" : ""} />Fetch full portfolio</Button>
          {p.store_url && <Button size="sm" asChild><a href={p.store_url} target="_blank" rel="noreferrer"><ExternalLink size={14} />{p.store === "google_play" ? "Google Play" : "App Store"}</a></Button>}
          {p.website && <Button size="sm" asChild><a href={p.website} target="_blank" rel="noreferrer"><ExternalLink size={14} />Website</a></Button>}
        </>} />
      {refresh.error && <ErrorState error={refresh.error} />}
      {refresh.data?.job.error && <p className="text-sm text-red-600">{refresh.data.job.error}</p>}
      {refresh.data && <p className="text-xs text-muted">Portfolio job #{refresh.data.job.id}: {refresh.data.job.status}, {refresh.data.job.records} apps.</p>}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Kpi label="Apps tracked" value={p.summary.apps} provenance="observed" />
        <Kpi label="Games" value={p.summary.games} provenance="observed" />
        <Kpi label="Total ratings" value={fmtInt(p.summary.total_ratings)} provenance="observed" />
        <Kpi label="Charting apps" value={p.summary.charting_apps} provenance="observed" />
        {p.store === "google_play" ? <Kpi label="Play installs · worldwide lower bound" value={fmtInt(p.summary.play_installs?.value)} provenance={p.summary.play_installs?.provenance} hint={`${p.summary.play_installs?.covered_apps ?? 0}/${p.summary.apps} listings have install brackets`} /> : <Kpi label="Est. downloads (lifetime, US)" value={<DownloadsCell m={p.summary.downloads_lifetime} />} provenance={p.summary.downloads_lifetime.provenance} />}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2 overflow-hidden">
          <CardHeader title="Portfolio" actions={<Select className="h-8 text-xs" value={filter} onChange={(e) => setFilter(e.target.value as any)}><option value="all">All apps</option><option value="games">Games only</option></Select>} />
          {apps.length === 0 ? <EmptyState title="No apps" /> : (
            <div className="max-h-[520px] overflow-auto">
              <table className="data-table w-full text-sm">
                <thead><tr className="text-left text-xs text-muted"><th>App</th><th>Category</th><th>Rating</th><th className="text-right">Ratings</th><th>{p.store === "google_play" ? "Installs (worldwide, ≥)" : "Est. downloads"}</th><th>Price</th><th>Released</th><th>Best rank</th></tr></thead>
                <tbody>{apps.map((a: any) => (
                  <tr key={a.id}><td><AppCell a={a} size={28} /></td><td className="text-xs">{a.primary_genre}</td><td className="text-xs"><Stars v={a.rating} /></td>
                    <td className="text-right text-xs tabular-nums">{fmtInt(a.rating_count)}</td><td>{a.store === "google_play" ? <PlayInstallsCell m={a.play_installs} /> : <DownloadsCell m={a.downloads_lifetime} />}</td><td className="text-xs">{fmtPrice(a.price, a.currency)}</td>
                    <td className="text-xs">{fmtDate(a.release_date)}</td><td className="text-xs">{a.best_rank_ever ? <Badge tone="teal">#{a.best_rank_ever}</Badge> : "—"}</td></tr>
                ))}</tbody>
              </table>
            </div>
          )}
        </Card>
        <div className="space-y-4">
          <Card><CardHeader title="Categories" /><div className="p-3">{genres.length ? <EChart option={pieOption(genres)} height={220} dark={dark} /> : <EmptyState title="No data" />}</div></Card>
          <PublisherCompetitors id={id!} />
          <LaunchPattern id={id!} />
          <Card>
            <CardHeader title="Launch history" />
            <ul className="max-h-64 space-y-1 overflow-y-auto p-4 text-xs">
              {p.launch_history.slice().reverse().map((l: any) => <li key={l.id} className="flex justify-between gap-2"><Link to={`/apps/${l.id}`} className="truncate hover:underline">{l.name}</Link><span className="text-muted">{fmtDate(l.release_date)}</span></li>)}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
}


function PublisherCompetitors({ id }: { id: string }) {
  const q = useQuery({ queryKey: ["pub-competitors", id], queryFn: () => api(`/publishers/${id}/competitors`) });
  return <Card><CardHeader title="Competing publishers" subtitle={q.data?.meta?.basis ?? "Same store categories"} />
    <ul className="max-h-64 space-y-1 overflow-y-auto p-4 text-xs">{(q.data?.data ?? []).map((c: any) => <li key={c.id} className="flex justify-between gap-2"><Link className="truncate hover:underline" to={`/publishers/${c.id}`}>{c.name}</Link><span className="text-muted">overlap {c.overlap_score}</span></li>)}
      {q.data && !q.data.data.length && <li className="text-muted">{q.data.meta?.message ?? "No overlapping publishers collected yet."}</li>}</ul></Card>;
}

function LaunchPattern({ id }: { id: string }) {
  const q = useQuery({ queryKey: ["pub-launches", id], queryFn: () => api(`/publishers/${id}/launches`) });
  const d = q.data;
  return <Card><CardHeader title="Launch pattern" subtitle="From release dates of collected apps" />
    {d ? <div className="space-y-1 p-4 text-xs"><div>Launches: <b>{d.launches}</b> · last: <b>{d.last_launch ? fmtDate(d.last_launch) : "—"}</b> · median gap: <b>{d.median_days_between_launches ?? "—"} days</b></div>
      <div className="text-muted">Recent months: {d.by_month.slice(-8).map(([m, n]: any) => `${m} (${n})`).join(", ") || "—"}</div></div> : <div className="p-4 text-xs text-muted">Loading…</div>}</Card>;
}

export function PublisherCompare() {
  const [sp] = useSearchParams();
  const ids = sp.getAll("ids");
  const q = useQuery({ queryKey: ["pub-compare", ids], queryFn: () => api("/publishers-compare", { params: { ids } }), enabled: ids.length >= 2 });
  if (ids.length < 2) return <Card><EmptyState title="Select 2–6 publishers in the Publisher Explorer to compare" /></Card>;
  if (q.error) return <ErrorState error={q.error} />;
  const rows: [string, (p: any) => any][] = [["Store", (p) => p.store], ["Apps collected", (p) => p.apps], ["Games", (p) => p.games],
    ["Total ratings", (p) => fmtInt(p.total_ratings)], ["Avg rating", (p) => p.avg_rating ?? "—"], ["Charting apps", (p) => p.charting_apps],
    ["Sum of Play install floors", (p) => p.sum_install_lower_bounds ? `${fmtInt(p.sum_install_lower_bounds)}+` : "n/a"],
    ["Top categories", (p) => p.categories.map((c: any) => `${c[0]} (${c[1]})`).join(", ")],
    ["Launches by year", (p) => p.launches_by_year.slice(-5).map((y: any) => `${y[0]}: ${y[1]}`).join(" · ")],
    ["Latest release", (p) => p.latest_release ? fmtDate(p.latest_release) : "—"]];
  return <div className="space-y-4"><PageHeader title="Publisher Comparison" subtitle="Observed public data for collected apps" />
    <Card className="overflow-x-auto">{!q.data ? <TableSkeleton rows={6} /> : <table className="data-table w-full text-sm">
      <thead><tr><th></th>{q.data.data.map((p: any) => <th key={p.id} className="text-left"><Link className="hover:underline" to={`/publishers/${p.id}`}>{p.name}</Link></th>)}</tr></thead>
      <tbody>{rows.map(([l, f]) => <tr key={l}><td className="text-xs text-muted">{l}</td>{q.data.data.map((p: any) => <td key={p.id} className="whitespace-normal text-xs">{f(p)}</td>)}</tr>)}</tbody></table>}</Card>
    {q.data && <p className="text-xs text-muted">{q.data.meta.note}</p>}</div>;
}
