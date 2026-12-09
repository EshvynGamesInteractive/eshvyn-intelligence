import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, ListPlus, RefreshCw } from "lucide-react";
import { EChart, barOption, rankOption } from "@eshvyn/charts";
import { api, post } from "@/lib/api";
import { useUi } from "@/lib/store";
import { flag, fmtCompact, fmtDate, fmtDateTime, fmtInt, fmtPrice, storeImage } from "@/lib/utils";
import { AppIcon, Badge, Button, Card, CardHeader, Dialog, EmptyState, ErrorState, InfoTip, Kpi, MetricValue, Notice, ProvenanceBadge, Select, Skeleton, Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui";
import { helpFor } from "@/lib/help";
import { AppCell, DownloadsCell, PlayInstallsCell, Stars } from "@/components/AppCells";
import { TrackButtons } from "@/components/TrackButtons";
import { useAuth } from "@/lib/auth";
import { ActualsTab, HistoryTab, InstallsPanel } from "@/components/HistoryTab";
import { LicensedPanel, useLicensed } from "@/components/LicensedPanel";
import { StoreDetailsPanel } from "@/components/StoreDetailsPanel";

const CHART_LABEL: Record<string, string> = { free: "Top Free", paid: "Top Paid", grossing: "Top Grossing" };

export function AppDetail() {
  const { id } = useParams();
  const [sp, setSp] = useSearchParams();
  const TABS = ["overview", "history", "actuals", "rankings", "reviews", "versions", "estimates", "similar"];
  const tab = TABS.includes(sp.get("tab") ?? "") ? sp.get("tab")! : "overview";
  const qc = useQueryClient();
  const { canWrite } = useAuth();
  const dark = useUi((s) => s.theme === "dark");
  const { data: a, isLoading, error, refetch } = useQuery({ queryKey: ["app", id], queryFn: () => api(`/apps/${id}`) });
  const cats = useQuery({ queryKey: ["categories"], queryFn: () => api<any[]>("/meta/categories"), staleTime: Infinity });
  const catName = (cid: string) => cats.data?.find((c) => c.id === cid)?.name ?? cid;
  const refresh = useMutation({ mutationFn: () => post(`/apps/${id}/refresh`), onSuccess: () => qc.invalidateQueries() });
  const autoRefreshed = useRef<Set<string>>(new Set());
  useEffect(() => {
    if (!id || !a || autoRefreshed.current.has(id) || refresh.isPending) return;
    const ageMs = a.enriched_at ? Date.now() - new Date(a.enriched_at).getTime() : Infinity;
    if (ageMs > 60 * 60 * 1000) {
      autoRefreshed.current.add(id);
      refresh.mutate();
    }
  }, [id, a?.id, a?.enriched_at]);
  const [wlOpen, setWlOpen] = useState(false);
  const wls = useQuery({ queryKey: ["watchlists"], queryFn: () => api<any[]>("/watchlists"), enabled: wlOpen });
  const addWl = useMutation({ mutationFn: (w: number) => post(`/watchlists/${w}/apps/${id}`), onSuccess: () => setWlOpen(false) });

  if (error) return <ErrorState error={error} onRetry={refetch} />;
  if (isLoading || !a) return <div className="space-y-3"><Skeleton className="h-20" /><Skeleton className="h-64" /></div>;
  const m = a.metrics;
  const play = a.store === "google_play";
  return (
    <div className="space-y-4">
      <Card className="flex flex-wrap items-center gap-4 p-4">
        <AppIcon src={a.icon_url} name={a.name} size={72} />
        <div className="min-w-0 flex-1">
          <h1 className="text-xl font-semibold">{a.name}</h1>
          <div className="mt-0.5 flex flex-wrap items-center gap-2 text-sm text-muted">
            {a.publisher && <Link to={`/publishers/${a.publisher.id}`} className="text-brand-700 hover:underline">{a.publisher.name}</Link>}
            <span>·</span><span>{a.primary_genre}</span>{a.is_game && <Badge tone="violet">Game</Badge>}
            <span>·</span><span>{play ? "Package" : "App Store ID"} {a.external_id}</span><span>·</span><span className="truncate">{a.bundle_id}</span>
          </div>
        </div>
        <div className="flex gap-2">
          <TrackButtons appId={a.id} kind={a.tracked_kind} />
          {canWrite && <Button size="sm" onClick={() => setWlOpen(true)}><ListPlus size={14} />Watch</Button>}
          <Button size="sm" onClick={() => refresh.mutate()} disabled={refresh.isPending}><RefreshCw size={14} className={refresh.isPending ? "animate-spin" : ""} />{refresh.isPending ? "Refreshing…" : "Refresh data"}</Button>
          {a.store_url && <Button size="sm" asChild><a href={a.store_url} target="_blank" rel="noreferrer"><ExternalLink size={14} />{play ? "Google Play" : "App Store"}</a></Button>}
        </div>
      </Card>

      {refresh.error && <ErrorState error={refresh.error} />}
      {refresh.data?.jobs?.some((j: any) => j.error) && <Notice>{refresh.data.jobs.map((j: any) => j.error).filter(Boolean).join("; ")}</Notice>}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Kpi label="Rating" value={<Stars v={m.rating.value} />} provenance={m.rating.provenance} hint={`Metadata country: ${a.metadata_country.toUpperCase()}`} />
        <Kpi label="Ratings count" value={fmtInt(m.rating_count.value)} provenance={m.rating_count.provenance} />
        <Kpi label="Price" value={fmtPrice(m.price.value, a.currency)} provenance={m.price.provenance} />
        {play ? <>
          <Kpi label="Installs · worldwide lifetime (≥)" value={<PlayInstallsCell m={a.play_installs} />} provenance={a.play_installs.provenance} hint="Public install bracket, not exact downloads" />
          <PlayInstalls30Kpi appId={a.id} lifetime={a.play_lifetime_average} counter={a.play_install_counter} released={a.release_date} />
          <RevenueKpi r={a.revenue_estimate} ag={a.appgazers_estimate} appId={a.id} />
          <PerDayKpi a={a} m={m} play />
        </> : <>        <Kpi label="Est. downloads · lifetime (US)" value={<DownloadsCell m={m.downloads_lifetime} compact={false} />} provenance={m.downloads_lifetime.provenance}
          hint={m.downloads_lifetime.value ? `Range ${fmtInt(m.downloads_lifetime.lower)} – ${fmtInt(m.downloads_lifetime.upper)}` : undefined} />
        <Kpi label="Est. downloads · lifetime (PK)" value={<DownloadsCell m={a.estimates_by_country?.pk?.downloads_lifetime} compact={false} />}
          provenance={a.estimates_by_country?.pk?.downloads_lifetime?.provenance ?? "unavailable"} />
        <Kpi label={m.downloads_30d.provenance === "estimated" ? "Est. downloads · last 30d (US)" : a.appgazers_estimate?.downloads_display ? `Est. downloads · ${a.appgazers_estimate.period_label || "30d"}` : "Est. downloads · last 30d (US)"}
          value={m.downloads_30d.provenance === "estimated" ? <DownloadsCell m={m.downloads_30d} compact={false} /> : a.appgazers_estimate?.downloads_display ? a.appgazers_estimate.downloads_display : <DownloadsCell m={m.downloads_30d} compact={false} />}
          provenance={m.downloads_30d.provenance === "estimated" || a.appgazers_estimate?.downloads_display ? "estimated" : m.downloads_30d.provenance}
          hint={m.downloads_30d.provenance !== "estimated" && a.appgazers_estimate?.downloads_display ? "AppGazers 80% band (P10–P90) · worldwide (US 30d rating history still collecting)" : undefined} />
        <RevenueKpi r={a.revenue_estimate} ag={a.appgazers_estimate} appId={a.id} />
        <PerDayKpi a={a} m={m} play={false} /></>}
      </div>

      <StoreDetailsPanel app={a} />
      <LicensedPanel appId={a.id} />
      {a.store === "google_play" && <InstallsPanel appId={id!} />}
      <Tabs value={tab} onValueChange={(v) => { const n = new URLSearchParams(sp); v === "overview" ? n.delete("tab") : n.set("tab", v); setSp(n, { replace: true }); }}>
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="history">History</TabsTrigger>
          {a.tracked_kind === "own" && <TabsTrigger value="actuals">Actuals (imported)</TabsTrigger>}
          <TabsTrigger value="rankings">Rankings</TabsTrigger>
          <TabsTrigger value="reviews">Ratings & Reviews</TabsTrigger>
          <TabsTrigger value="versions">Versions</TabsTrigger>
          <TabsTrigger value="estimates">Estimates</TabsTrigger>
          <TabsTrigger value="similar">Similar apps</TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="mt-4 grid gap-4 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader title="Description" subtitle={`Observed from ${play ? "Google Play public listing" : "Apple Lookup API"} · enriched ${fmtDateTime(a.enriched_at)}`} />
            <p className="max-h-80 overflow-y-auto whitespace-pre-line p-4 text-sm leading-relaxed">{a.description || "No description collected yet. Use Refresh data."}</p>
            {a.screenshots?.length > 0 && (
              <div className="flex gap-2 overflow-x-auto border-t border-app p-4">
                {a.screenshots.map((s: string) => <img key={s} src={storeImage(s)} alt="Screenshot" loading="lazy" className="h-64 rounded-lg border border-app" />)}
              </div>
            )}
          </Card>
          <div className="space-y-4">
            <Card>
              <CardHeader title="Release details" />
              <dl className="grid grid-cols-2 gap-x-3 gap-y-2 p-4 text-xs">
                {[["Current version", a.current_version], ["Last updated", fmtDate(a.current_version_date)], ["Released", fmtDate(a.release_date)],
                  ["Content rating", a.content_rating], [play ? "Min Android" : "Min iOS", a.min_os], ["Size", a.file_size_bytes ? `${(a.file_size_bytes / 1e6).toFixed(1)} MB` : play ? "Varies by device" : "—"],
                  ["Languages", (a.languages ?? []).slice(0, 8).join(", ") || (play ? "Not exposed by Play" : "—")], ["Genres", (a.genres ?? []).join(", ") || a.primary_genre],
                  ["Publisher country", a.publisher?.country ? `${flag(a.publisher.country)} ${a.publisher.country}` : "Unknown"], ["In-app purchases", m.has_iap.value === null ? "Unknown" : m.has_iap.value ? "Yes" : "No"]].map(([k, v]) => (
                  <div key={k as string} className="contents"><dt className="text-muted">{k}</dt><dd className="font-medium">{v || "—"}</dd></div>
                ))}
              </dl>
            </Card>
            <LocalizationCard appId={a.id} store={a.store} />
            <Card>
              <CardHeader title="Chart presence" subtitle="Best observed rank per chart" />
              <ul className="max-h-64 space-y-1 overflow-y-auto p-4 text-xs">
                {a.chart_presence.map((c: any) => (
                  <li key={c.country + c.category_id + c.chart} className="flex justify-between gap-2">
                    <span>{flag(c.country)} {CHART_LABEL[c.chart]} · {catName(c.category_id)}</span><b>#{c.best_rank}</b>
                  </li>
                ))}
                {a.chart_presence.length === 0 && <li className="text-muted">Not observed in collected charts.</li>}
              </ul>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="rankings" className="mt-4"><RankTab appId={id!} presence={a.chart_presence} catName={catName} dark={dark} /></TabsContent>
        <TabsContent value="reviews" className="mt-4"><ReviewsTab appId={id!} dark={dark} /></TabsContent>
        <TabsContent value="history" className="mt-4 space-y-4"><HistoryTab appId={id!} /></TabsContent>
        <TabsContent value="actuals" className="mt-4"><ActualsTab appId={id!} /></TabsContent>
        <TabsContent value="versions" className="mt-4"><VersionsTab appId={id!} notes={a.release_notes} version={a.current_version} /></TabsContent>
        <TabsContent value="similar" className="mt-4"><SimilarApps appId={id!} /></TabsContent>
        <TabsContent value="estimates" className="mt-4"><EstimatesTab appId={id!} /></TabsContent>
      </Tabs>

      <Dialog open={wlOpen} onOpenChange={setWlOpen} title="Add to watchlist">
        <div className="space-y-2">
          {(wls.data ?? []).map((w) => <Button key={w.id} className="w-full justify-between" onClick={() => addWl.mutate(w.id)}>{w.name}<span className="text-xs text-muted">{w.count}</span></Button>)}
          {wls.data?.length === 0 && <p className="text-sm text-muted">Create a watchlist first on the Watchlists page.</p>}
        </div>
      </Dialog>
    </div>
  );
}

function RankTab({ appId, presence, catName, dark }: { appId: string; presence: any[]; catName: (c: string) => string; dark: boolean }) {
  const [sel, setSel] = useState(presence[0] ? `${presence[0].country}|${presence[0].category_id}|${presence[0].chart}` : "us|0|free");
  const [days, setDays] = useState(90);
  const [country, category_id, chart] = sel.split("|");
  const { data, isLoading } = useQuery({ queryKey: ["ranks", appId, sel, days], queryFn: () => api(`/apps/${appId}/ranks`, { params: { country, category_id, chart, days } }) });
  const option = useMemo(() => rankOption([{ name: `${country.toUpperCase()} ${CHART_LABEL[chart]} · ${catName(category_id)}`, points: (data?.data ?? []).map((p: any) => [p.t + "Z", p.rank]) }]), [data, sel]);
  return (
    <Card>
      <CardHeader title="Historical rankings" subtitle={<>Observed hourly/daily snapshots <ProvenanceBadge p="observed" /></>} actions={<>
        <Select className="h-8 text-xs" value={sel} onChange={(e) => setSel(e.target.value)}>
          {presence.map((c) => <option key={c.country + c.category_id + c.chart} value={`${c.country}|${c.category_id}|${c.chart}`}>{flag(c.country)} {CHART_LABEL[c.chart]} · {catName(c.category_id)}</option>)}
          {presence.length === 0 && <option value="us|0|free">No chart presence</option>}
        </Select>
        <Select className="h-8 text-xs" value={days} onChange={(e) => setDays(Number(e.target.value))}>{[7, 30, 90, 365].map((d) => <option key={d} value={d}>{d} days</option>)}</Select>
      </>} />
      <div className="p-3">
        {isLoading ? <Skeleton className="h-72" /> : data?.data.length ? <EChart option={option} height={300} dark={dark} /> : <EmptyState title="No rank history in this window" />}
        <Notice>{data?.meta?.note} History accumulates with each scheduled collection. A single point means only one snapshot exists so far.</Notice>
      </div>
    </Card>
  );
}

function ReviewsTab({ appId, dark }: { appId: string; dark: boolean }) {
  const [rating, setRating] = useState<string>("");
  const [page, setPage] = useState(1);
  const { data, isLoading } = useQuery({ queryKey: ["reviews", appId, rating, page], queryFn: () => api(`/apps/${appId}/reviews`, { params: { rating, page } }) });
  const hist = data?.meta.histogram ?? {};
  const store = useQuery({ queryKey: ["store-details-ratings", appId], queryFn: () => api(`/apps/${appId}/store-details`), staleTime: 30 * 60_000, retry: 0 });
  const sr = store.data?.available ? store.data.rating : null;
  const storeHist = sr?.histogram && Object.keys(sr.histogram).length === 5 ? sr.histogram : null;
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <div className="space-y-4">
        <Card>
          <CardHeader title="Rating distribution" subtitle={storeHist ? <>All store ratings, per star {flag(store.data.country)} <ProvenanceBadge p="observed" /></> : "Store per-star counts"} />
          <div className="p-3">{store.isLoading ? <Skeleton className="h-52" /> : storeHist
            ? <EChart option={barOption(["5★", "4★", "3★", "2★", "1★"], [5, 4, 3, 2, 1].map((k) => storeHist[k] ?? 0), true)} height={220} dark={dark} />
            : <EmptyState title="The store didn't return per-star counts" />}</div>
          {sr && <div className="space-y-1 px-4 pb-4 text-xs">
            <div>Average <b>{sr.average?.toFixed(2) ?? "—"}</b> · {fmtInt(sr.ratings_worldwide ?? sr.ratings_in_country)} ratings{sr.ratings_worldwide ? " worldwide" : ` in ${store.data.country.toUpperCase()}`}{sr.reviews_in_country ? ` · ${fmtInt(sr.reviews_in_country)} written reviews in ${store.data.country.toUpperCase()}` : ""}</div>
            {sr.by_device?.length > 0 && <div className="text-muted">{sr.by_device.map((d: any) => `${d.device} ${d.average?.toFixed(2) ?? "—"}`).join(" · ")}</div>}
          </div>}
        </Card>
        {Object.values(hist).some((v: any) => v > 0) && <Card>
          <CardHeader title="Collected reviews by star" subtitle="Recent public review sample below" />
          <div className="p-3"><EChart option={barOption(["5★", "4★", "3★", "2★", "1★"], [5, 4, 3, 2, 1].map((k) => hist[k] ?? 0), true)} height={160} dark={dark} /></div>
        </Card>}
      </div>
      <Card className="lg:col-span-2">
        <CardHeader title={`Reviews (${fmtInt(data?.meta.total)})`} actions={
          <Select className="h-8 text-xs" value={rating} onChange={(e) => { setRating(e.target.value); setPage(1); }}>
            <option value="">All ratings</option>{[5, 4, 3, 2, 1].map((r) => <option key={r} value={r}>{r} stars</option>)}
          </Select>} />
        {isLoading ? <Skeleton className="m-4 h-40" /> : data?.data.length ? (
          <ul className="divide-y divide-[var(--border)]">
            {data.data.map((r: any) => (
              <li key={r.id} className="px-4 py-3 text-sm">
                <div className="flex items-center justify-between gap-2"><b>{r.title}</b><span className="text-accent-500">{"★".repeat(r.rating)}<span className="text-gray-300">{"★".repeat(5 - r.rating)}</span></span></div>
                <p className="mt-1 whitespace-pre-line text-[13px]">{r.body}</p>
                <div className="mt-1 text-xs text-muted">{r.author} · v{r.version} · {flag(r.country)} · {fmtDate(r.posted_at)}</div>
              </li>
            ))}
          </ul>
        ) : <EmptyState title="No reviews collected yet">Use “Refresh data” to pull the latest reviews. Public review feeds may return no entries for some apps or countries.</EmptyState>}
        <div className="flex justify-end gap-2 border-t border-app p-2">
          <Button size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
          <Button size="sm" disabled={!data || page * data.meta.page_size >= data.meta.total} onClick={() => setPage(page + 1)}>Next</Button>
        </div>
      </Card>
    </div>
  );
}

function VersionsTab({ appId, notes, version }: { appId: string; notes: string; version: string }) {
  const { data } = useQuery({ queryKey: ["snapshots", appId], queryFn: () => api(`/apps/${appId}/snapshots`) });
  return (
    <Card>
      <CardHeader title="Update timeline" subtitle="Daily metadata snapshots (version, rating, price). Builds up over time." />
      <div className="p-4">
        <div className="mb-4 rounded-lg border border-app p-3 text-sm"><b>Current version {version}</b><p className="mt-1 whitespace-pre-line text-[13px] text-muted">{notes || "No release notes."}</p></div>
        <table className="data-table w-full text-xs">
          <thead><tr className="text-left text-muted"><th>Snapshot</th><th>Country</th><th>Version</th><th>Version date</th><th>Rating</th><th>Ratings</th><th>Price</th></tr></thead>
          <tbody>{(data?.data ?? []).slice().reverse().map((s: any) => (
            <tr key={s.date + s.country}><td>{s.date}</td><td>{flag(s.country)}</td><td>{s.version}</td><td>{s.version_date ?? "—"}</td><td>{s.rating?.toFixed(2) ?? "—"}</td><td>{fmtInt(s.rating_count)}</td><td>{s.price ?? "—"}</td></tr>
          ))}</tbody>
        </table>
      </div>
    </Card>
  );
}

function EstimatesTab({ appId }: { appId: string }) {
  const { data } = useQuery({ queryKey: ["estimates", appId], queryFn: () => api(`/apps/${appId}/estimates`) });
  if (!data) return <Skeleton className="h-40" />;
  if (data.store === "google_play") return <Card className="p-4 space-y-3">
    <h2 className="flex items-center gap-1.5 font-semibold">Google Play public installs<InfoTip text={helpFor("Google Play public installs")} /></h2><PlayInstallsCell m={data.installs} />
    <Notice>{data.meta.status}</Notice>
  </Card>;
  const rows: [string, string, any][] = [];
  for (const cc of ["us", "pk"]) for (const metric of ["downloads_lifetime", "downloads_30d"]) rows.push([cc, metric, data.downloads[cc][metric]]);
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card className="lg:col-span-2 overflow-hidden">
        <CardHeader title="Download estimates" subtitle={<>Model {data.meta.model} <ProvenanceBadge p="estimated" /></>} />
        <table className="data-table w-full text-sm">
          <thead><tr className="text-left text-xs text-muted"><th>Store</th><th>Metric</th><th className="text-right">Estimate</th><th className="text-right">Low</th><th className="text-right">High</th><th>Confidence</th><th>Status</th></tr></thead>
          <tbody>{rows.map(([cc, metric, e]) => (
            <tr key={cc + metric}>
              <td>{flag(cc)} {cc.toUpperCase()}</td><td className="text-xs">{metric === "downloads_lifetime" ? "Lifetime downloads" : "Last 30 days"}</td>
              {e.value === null ? <td colSpan={5} className="text-xs italic text-muted">{e.reason}</td> : <>
                <td className="text-right font-medium tabular-nums">{fmtInt(e.value)}</td><td className="text-right text-xs tabular-nums">{fmtInt(e.lower)}</td>
                <td className="text-right text-xs tabular-nums">{fmtInt(e.upper)}</td><td className="text-xs">{Math.round(e.confidence * 100)}%</td>
                <td><Badge tone="amber">{e.validation_status}</Badge></td></>}
            </tr>))}</tbody>
        </table>
      </Card>
      <Card className="p-4 text-xs leading-relaxed">
        <b className="text-sm">How this is calculated</b>
        <p className="mt-2">Apple publishes each app's <b>rating count per country store</b> (real data, collected daily). Only a small share of people who download an app rate it; industry analyses put it around <b>1–5%</b>.</p>
        <p className="mt-2">Estimate = rating count ÷ 2%. The low and high bounds use 5% and 1%. The 30-day estimate uses rating growth over at least 7 days.</p>
        <p className="mt-2 text-muted">{data.meta.status}. Revenue, ad revenue and DAU remain unavailable until those models have real calibration data.</p>
      </Card>
    </div>
  );
}


function SimilarApps({ appId }: { appId: string }) {
  const load = useMutation({ mutationFn: () => post(`/aso/similar/${appId}`) });
  const rows: any[] = load.data?.data ?? [];
  return <Card className="space-y-3 p-4">
    <div className="flex flex-wrap items-center gap-3">
      <Button disabled={load.isPending} onClick={() => load.mutate()}><RefreshCw size={14} className={load.isPending ? "animate-spin" : ""} />{load.isPending ? "Loading similar apps…" : load.data ? "Reload" : "Find similar apps"}</Button>
      {load.data && <span className="text-xs text-muted">{load.data.meta.basis} · {rows.length} apps · {flag(load.data.meta.country)} {load.data.meta.country.toUpperCase()} <ProvenanceBadge p="observed" /></span>}
    </div>
    {load.error && <ErrorState error={load.error} />}
    {load.data && (rows.length ? <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{rows.map((r) => <SimilarCard key={r.id} r={r} />)}</div>
      : <EmptyState title="No recommendations returned" />)}
  </Card>;
}

function SimilarCard({ r }: { r: any }) {
  const installs = r.installs_exact ?? r.play_installs?.value;
  const stats: [string, React.ReactNode][] = [];
  if (r.rating) stats.push(["Rating", <><span className="text-accent-500">★</span> {r.rating.toFixed(2)}{r.rating_count ? <span className="text-muted"> ({fmtCompact(r.rating_count)})</span> : null}</>]);
  if (installs) stats.push(["Installs", <>{fmtCompact(installs)}{r.play_installs?.display ? <span className="text-muted"> · {r.play_installs.display}</span> : null}</>]);
  else if (r.downloads_lifetime?.value) stats.push(["Est. downloads", fmtCompact(r.downloads_lifetime.value)]);
  if (r.per_day_est != null) stats.push(["P.day Est", <span title="2.5 × lifetime installs ÷ days since release (rough heuristic)">{r.per_day_text}/day</span>]);
  if (r.release_date) stats.push(["Released", fmtDate(r.release_date)]);
  if (r.current_version_date) stats.push(["Updated", fmtDate(r.current_version_date)]);
  return <Link to={`/apps/${r.id}`} className="flex gap-3 rounded-lg border border-app p-3 hover:bg-gray-50 dark:hover:bg-white/5">
    <AppIcon src={r.icon_url} name={r.name} size={48} />
    <div className="min-w-0 flex-1 space-y-1">
      <div className="truncate font-medium">{r.name}</div>
      <div className="truncate text-xs text-muted">{[r.publisher?.name, r.primary_genre].filter(Boolean).join(" · ")}</div>
      {stats.length > 0 && <dl className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-[11px]">{stats.map(([k, v]) => <div key={k} className="min-w-0 truncate"><span className="text-muted">{k}: </span><b className="font-medium">{v}</b></div>)}</dl>}
      <div className="flex flex-wrap gap-1">
        {r.price === 0 || r.price === null ? <Badge>Free</Badge> : <Badge tone="blue">{fmtPrice(r.price, r.currency)}</Badge>}
        {r.contains_ads && <Badge tone="amber">Ads</Badge>}
        {r.has_iap && <Badge tone="violet">In-app purchases</Badge>}
        {r.is_game && <Badge tone="teal">Game</Badge>}
        {r.age_tag && <Badge tone={r.age_tag === "NEW" ? "green" : r.age_tag === "MID" ? "amber" : "red"}>{r.age_tag}</Badge>}
        {r.account_type && r.account_type !== "N/A" && <Badge>{r.account_type}</Badge>}
      </div>
    </div>
  </Link>;
}


function LocalizationCard({ appId, store }: { appId: number; store: string }) {
  const q = useQuery({ queryKey: ["l10n", appId], queryFn: () => api(`/localization/${appId}`), enabled: store === "ios" });
  if (store !== "ios") return null;
  const d = q.data?.data;
  return <Card><CardHeader title="Localization gaps" subtitle={q.data ? `vs ${d?.compared_apps ?? 0} ${q.data.meta.basis}` : "Languages competitors support"} />
    <div className="p-4 text-xs">{!d ? <span className="text-muted">Loading…</span> : <>
      <div className="mb-1">This app: {d.app_languages.join(", ") || "—"}</div>
      {d.missing_languages.length ? <ul className="space-y-0.5">{d.missing_languages.slice(0, 8).map((m: any) => <li key={m.language}><b>{m.language}</b> <span className="text-muted">supported by {m.competitors_supporting} ({Math.round(m.share * 100)}%)</span></li>)}</ul>
        : <span className="text-muted">No gaps against the compared apps.</span>}</>}</div></Card>;
}


function PlayInstalls30Kpi({ appId, lifetime, counter, released }: { appId: number; lifetime: any; counter?: number | null; released?: string | null }) {
  const { data } = useQuery({ queryKey: ["history", String(appId), 365], queryFn: () => api(`/apps/${appId}/history`, { params: { days: 365 } }) });
  const w = data?.installs?.last_30d;
  if (w && w.value !== null && w.value !== undefined) return <Kpi label="Installs · last 30 days" provenance="observed"
    value={<>{fmtInt(w.value)}{!w.complete && <span className="ml-1 text-xs font-normal text-muted">({w.days_covered}d)</span>}</>}
    hint="From Google Play's public install counter (worldwide)" />;
  if (lifetime) return <Kpi label="Avg installs / 30 days (since launch)" provenance="observed" value={fmtInt(lifetime.value)}
    hint={`Lifetime ${fmtInt(lifetime.counter)} ÷ ${fmtInt(lifetime.age_days)} days × 30. The last-30-day figure builds up daily.`} />;
  if (counter) return <Kpi label="Installs · lifetime (exact counter)" provenance="observed" value={fmtInt(counter)}
    hint={released ? "Released less than 30 days ago, so no 30-day average yet. Daily installs build up from today."
      : "Google Play doesn't publish this app's release date, so a 30-day average can't be computed. Daily installs build up from today."} />;
  return <Kpi label="Installs · last 30 days" provenance="unavailable" value={<span className="text-sm italic text-muted">Collecting from today</span>}
    hint="Daily install tracking started when you opened this app" />;
}

/** "P.day Est" as in the Play Store ASO Tweak extension: 2.5 × lifetime installs ÷ days since release.
 *  iOS has no public install counter, so there the primary figure is AppGazers' 30-day downloads ÷ 30. */
const PER_DAY_K = 2.5;
const fmtPerDay = (v: number) => (v >= 1000 ? fmtCompact(v) : String(Math.round(v)));
function PerDayKpi({ a, m, play }: { a: any; m: any; play: boolean }) {
  const ageDays = a.release_date ? Math.floor((Date.now() - new Date(a.release_date + "T00:00:00Z").getTime()) / 86400000) : null;
  const lifetime: number | null = play ? (a.play_install_counter ?? a.play_lifetime_average?.counter ?? null) : (m.downloads_lifetime?.value ?? null);
  const formula = lifetime != null && ageDays != null && ageDays >= 1 ? (PER_DAY_K * lifetime) / ageDays : null;
  const formulaHint = formula != null ? `${PER_DAY_K} × ${fmtInt(lifetime)} ${play ? "installs" : "est. US lifetime downloads"} ÷ ${fmtInt(ageDays)} days live = ${fmtInt(Math.round(formula))}/day` : "";
  if (play) {
    if (formula == null) return <Kpi label="P.day Est" provenance="unavailable" value={<span className="text-sm italic text-muted">N/A</span>}
      hint={ageDays == null ? "Release date is not available" : ageDays < 1 ? "Released less than a day ago" : "Exact install counter not collected yet"} />;
    return <Kpi label="P.day Est · installs per day" provenance="estimated" value={`~${fmtPerDay(formula)}/day`} hint={`${formulaHint} (rough heuristic)`} />;
  }
  const ag = a.appgazers_estimate;
  if (ag?.available && (ag.downloads_mid || ag.downloads_low)) {
    const lo = (ag.downloads_low ?? ag.downloads_mid) / 30, hi = (ag.downloads_high ?? ag.downloads_mid) / 30;
    return <Kpi label="P.day Est · downloads per day" provenance="estimated"
      value={lo === hi ? `~${fmtPerDay(lo)}/day` : `${fmtPerDay(lo)} – ${fmtPerDay(hi)}/day`}
      hint={`Worldwide · AppGazers ${ag.period_label || "30d"} downloads ÷ 30${formula != null ? ` · Extension formula on US lifetime: ~${fmtPerDay(formula)}/day` : ""}`} />;
  }
  if (formula != null) return <Kpi label="P.day Est · downloads per day" provenance="estimated" value={`~${fmtPerDay(formula)}/day`} hint={`${formulaHint} (rough heuristic)`} />;
  return <Kpi label="P.day Est" provenance="unavailable" value={<span className="text-sm italic text-muted">N/A</span>}
    hint={ageDays == null ? "Release date is not available" : "No download estimate yet"} />;
}

function RevenueKpi({ r, ag, appId }: { r: any; ag?: any; appId: number }) {
  const lic = useLicensed(appId).data;
  if (lic?.available) return <Kpi label="Revenue · last 30 days" provenance="licensed" value={`~${Math.round(lic.last_30d.revenue).toLocaleString()} ${lic.currency}`}
    hint={`Appfigures estimate · ${lic.last_30d.downloads.toLocaleString()} downloads in 30 days`} />;
  const w = r?.available ? (r.last_30d?.value !== null && r.last_30d?.value !== undefined ? { ...r.last_30d, label: "30 days" }
    : r.last_7d?.value !== null && r.last_7d?.value !== undefined ? { ...r.last_7d, label: "7 days" }
    : r.last_day?.value !== null && r.last_day?.value !== undefined ? { ...r.last_day, label: "last day" } : null) : null;
  if (w) return <Kpi label={`Revenue · ${w.label} (estimated)`} provenance="estimated"
    value={`~${Math.round(w.value).toLocaleString()} ${r.currency}`}
    hint={`Range ${Math.round(w.low).toLocaleString()}–${Math.round(w.high).toLocaleString()} · installs × your revenue/install`} />;
  if (ag?.available) return <Kpi label={ag.period_label ? `Revenue · ${ag.period_label}` : "Revenue · 30d (estimated)"} provenance="estimated"
    value={ag.revenue_display}
    hint={`AppGazers 80% band (P10–P90) · worldwide gross in-app spend${ag.downloads_display ? ` · ${ag.downloads_display} downloads` : ""}`} />;
  if (ag?.status === "not_estimated") return <Kpi label="Revenue (estimated)" provenance="unavailable"
    value={<span className="text-sm font-normal text-muted">Not estimated</span>}
    hint="AppGazers has insufficient public signals for this app" />;
  return <Kpi label="Revenue (estimated)" provenance="unavailable"
    value={<Link to="/revenue" className="text-sm font-normal text-brand-700 hover:underline">{!r?.available && r?.reason?.startsWith("Import") ? "Import your revenue to enable" : (r?.available ? "Needs install history" : r?.reason ?? "Unavailable")}</Link>}
    hint="Calibrated on your own games' imported revenue" />;
}
