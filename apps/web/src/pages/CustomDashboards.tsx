import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Copy, LayoutDashboard, Pencil, Plus, Save, Settings2, Trash2, X } from "lucide-react";
import { EChart, barOption } from "@eshvyn/charts";
import { api, del, post } from "@/lib/api";
import { useUi } from "@/lib/store";
import { fmtDate, fmtDateTime, fmtInt } from "@/lib/utils";
import { AppCell, ObservedInt, RankDelta, Stars } from "@/components/AppCells";
import { InstallWindows } from "@/components/InstallCells";
import { RevenueCell } from "@/pages/RevenueModel";
import { Badge, Button, Card, Dialog, EmptyState, ErrorState, Field, Input, Notice, PageHeader, Select, Skeleton, SourceTag } from "@/components/ui";

type Widget = { id?: string; type: string; title: string; width: number; config: Record<string, any> };

const TYPES: Record<string, { label: string; desc: string; defaults: Record<string, any>; width: number }> = {
  summary_kpis: { label: "Summary KPIs", desc: "My apps, competitors, charting, unread alerts", defaults: {}, width: 3 },
  tracked_apps: { label: "Tracked apps table", desc: "Installs day/7d/30d, ratings, ranks, revenue estimate", defaults: { kind: "all" }, width: 3 },
  app_installs: { label: "App installs per day", desc: "Google Play public install counter, daily", defaults: {}, width: 1 },
  app_metric: { label: "App metric over time", desc: "Ratings count, install counter or rating", defaults: { metric: "rating_count", days: 90 }, width: 1 },
  compare_installs: { label: "Compare apps (install counter)", desc: "Up to 6 apps on one chart", defaults: {}, width: 2 },
  top_chart: { label: "Top chart", desc: "Top N of a store chart", defaults: { store: "google_play", country: "pk", category_id: "GAME", chart: "free", limit: 10 }, width: 1 },
  genre_share: { label: "Genre share of a chart", desc: "Share of chart positions by genre", defaults: { store: "google_play", country: "pk", chart: "free" }, width: 1 },
  breakouts: { label: "Breakout apps", desc: "New entries / 10+ place climbs (7 days)", defaults: { store: "google_play", country: "pk" }, width: 1 },
  keywords: { label: "Tracked keywords", desc: "My best vs competitor positions", defaults: {}, width: 2 },
  alerts: { label: "Latest alerts", desc: "Recent notifications", defaults: {}, width: 1 },
  revenue: { label: "App revenue", desc: "Appfigures (licensed) or calibrated estimate", defaults: {}, width: 1 },
};
const SPAN: Record<number, string> = { 1: "lg:col-span-1", 2: "lg:col-span-2", 3: "lg:col-span-3" };

// ------------------------------------------------------------------ list
export function DashboardsList() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const { data, isLoading } = useQuery({ queryKey: ["custom-dashboards"], queryFn: () => api<any[]>("/custom-dashboards") });
  const [name, setName] = useState("");
  const create = useMutation({ mutationFn: (body: any) => post("/custom-dashboards", body),
    onSuccess: (d: any) => { qc.invalidateQueries({ queryKey: ["custom-dashboards"] }); nav(`/dashboards/${d.id}?edit=1`); } });
  const starter = () => create.mutate({ name: "Market overview", widgets: [
    { type: "summary_kpis", width: 3, config: {} }, { type: "tracked_apps", width: 3, config: { kind: "all" } },
    { type: "top_chart", width: 1, config: TYPES.top_chart.defaults }, { type: "genre_share", width: 1, config: TYPES.genre_share.defaults },
    { type: "alerts", width: 1, config: {} }] });
  return (
    <div className="space-y-4">
      <PageHeader title="Custom Dashboards" subtitle="Build your own boards from live Eshvyn data. Shared boards are visible to your team." />
      <Card className="flex flex-wrap items-end gap-2 p-3">
        <Field label="New dashboard"><Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Competitors weekly" /></Field>
        <Button variant="primary" disabled={!name.trim() || create.isPending} onClick={() => create.mutate({ name, widgets: [] })}><Plus size={14} />Create empty</Button>
        <Button disabled={create.isPending} onClick={starter}><LayoutDashboard size={14} />Create from starter template</Button>
        {create.error && <ErrorState error={create.error} />}
      </Card>
      {isLoading ? <Skeleton className="h-32" /> : !data?.length ? <Card><EmptyState title="No dashboards yet">Create one above. The starter template gives you KPIs, tracked apps, a top chart, genre share and alerts.</EmptyState></Card> : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{data.map((d) => (
          <Link key={d.id} to={`/dashboards/${d.id}`} className="panel block p-4 hover:border-brand-500">
            <div className="flex items-center justify-between"><b>{d.name}</b>{d.shared ? <Badge tone="teal">Team</Badge> : <Badge>Private</Badge>}</div>
            <div className="mt-1 text-xs text-muted">{d.widget_count} widgets · updated {fmtDateTime(d.updated_at)}</div>
          </Link>))}</div>)}
    </div>
  );
}

// ------------------------------------------------------------------ builder / viewer
export function DashboardView() {
  const { id } = useParams();
  const qc = useQueryClient();
  const nav = useNavigate();
  const { data, isLoading, error } = useQuery({ queryKey: ["custom-dashboard", id], queryFn: () => api(`/custom-dashboards/${id}`) });
  const [edit, setEdit] = useState(new URLSearchParams(window.location.search).get("edit") === "1");
  const [draft, setDraft] = useState<{ name: string; shared: boolean; widgets: Widget[] } | null>(null);
  const [adding, setAdding] = useState(false);
  const [configuring, setConfiguring] = useState<number | null>(null);
  useEffect(() => { if (data) setDraft({ name: data.name, shared: data.shared, widgets: data.widgets }); }, [data]);
  const save = useMutation({ mutationFn: () => api(`/custom-dashboards/${id}`, { method: "PUT", body: JSON.stringify(draft) }),
    onSuccess: (d) => { qc.setQueryData(["custom-dashboard", id], d); qc.invalidateQueries({ queryKey: ["custom-dashboards"] }); setEdit(false); } });
  const remove = useMutation({ mutationFn: () => del(`/custom-dashboards/${id}`), onSuccess: () => { qc.invalidateQueries({ queryKey: ["custom-dashboards"] }); nav("/dashboards"); } });
  const dup = useMutation({ mutationFn: () => post(`/custom-dashboards/${id}/duplicate`), onSuccess: (d: any) => { qc.invalidateQueries({ queryKey: ["custom-dashboards"] }); nav(`/dashboards/${d.id}`); } });
  if (error) return <ErrorState error={error} />;
  if (isLoading || !draft) return <Skeleton className="h-64" />;
  const ws = draft.widgets;
  const setWs = (w: Widget[]) => setDraft({ ...draft, widgets: w });
  const move = (i: number, d: number) => { const j = i + d; if (j < 0 || j >= ws.length) return; const n = [...ws]; [n[i], n[j]] = [n[j], n[i]]; setWs(n); };
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {edit ? <div className="flex flex-wrap items-center gap-2">
          <Input className="w-72 text-lg font-semibold" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
          <label className="flex items-center gap-1 text-sm"><input type="checkbox" checked={draft.shared} onChange={(e) => setDraft({ ...draft, shared: e.target.checked })} />Share with team</label>
        </div> : <div><h1 className="text-xl font-semibold">{data.name}</h1><p className="text-sm text-muted">{data.shared ? "Shared with your team" : "Private"} · {ws.length} widgets</p></div>}
        <div className="flex flex-wrap gap-2">
          {edit ? <>
            <Button size="sm" onClick={() => setAdding(true)}><Plus size={14} />Add widget</Button>
            <Button size="sm" variant="primary" disabled={save.isPending || !draft.name.trim()} onClick={() => save.mutate()}><Save size={14} />{save.isPending ? "Saving…" : "Save"}</Button>
            <Button size="sm" variant="ghost" onClick={() => { setDraft({ name: data.name, shared: data.shared, widgets: data.widgets }); setEdit(false); }}>Cancel</Button>
          </> : <>
            {data.can_edit && <Button size="sm" onClick={() => setEdit(true)}><Pencil size={14} />Edit</Button>}
            <Button size="sm" onClick={() => dup.mutate()}><Copy size={14} />Duplicate</Button>
            {data.can_edit && <Button size="sm" variant="ghost" onClick={() => confirm("Delete this dashboard?") && remove.mutate()}><Trash2 size={14} />Delete</Button>}
          </>}
        </div>
      </div>
      {save.error && <ErrorState error={save.error} />}
      {!ws.length ? <Card><EmptyState title="Empty dashboard">{edit ? "Use “Add widget” to start." : "Click Edit to add widgets."}</EmptyState></Card> : (
        <div className="grid gap-4 lg:grid-cols-3">{ws.map((w, i) => (
          <div key={w.id ?? i} className={SPAN[w.width] ?? SPAN[1]}>
            <Card className="h-full">
              <div className="flex items-center justify-between gap-2 border-b border-app px-4 py-2.5">
                <h3 className="truncate text-sm font-semibold">{w.title || TYPES[w.type]?.label}</h3>
                {edit && <div className="flex items-center gap-1">
                  <button className="rounded p-1 hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer" aria-label="Move left" onClick={() => move(i, -1)}><ArrowLeft size={14} /></button>
                  <button className="rounded p-1 hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer" aria-label="Move right" onClick={() => move(i, 1)}><ArrowRight size={14} /></button>
                  <Select className="h-7 text-xs" value={w.width} onChange={(e) => setWs(ws.map((x, k) => k === i ? { ...x, width: Number(e.target.value) } : x))}>
                    <option value={1}>1/3</option><option value={2}>2/3</option><option value={3}>Full</option></Select>
                  <button className="rounded p-1 hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer" aria-label="Configure" onClick={() => setConfiguring(i)}><Settings2 size={14} /></button>
                  <button className="rounded p-1 text-red-600 hover:bg-red-50 dark:hover:bg-red-500/10 cursor-pointer" aria-label="Remove" onClick={() => setWs(ws.filter((_, k) => k !== i))}><X size={14} /></button>
                </div>}
              </div>
              <div className="p-3"><WidgetBody w={w} /></div>
            </Card>
          </div>))}</div>)}
      {adding && <WidgetEditor title="Add widget" onClose={() => setAdding(false)} onSave={(w) => { setWs([...ws, w]); setAdding(false); }} />}
      {configuring !== null && <WidgetEditor title="Configure widget" initial={ws[configuring]} onClose={() => setConfiguring(null)}
        onSave={(w) => { setWs(ws.map((x, k) => k === configuring ? { ...w, id: x.id } : x)); setConfiguring(null); }} />}
      <Notice>Widgets show live Eshvyn data with the same labels as everywhere else: Observed, Estimated, Licensed or First-party. Changes apply after Save.</Notice>
    </div>
  );
}

// ------------------------------------------------------------------ widget editor
function AppPicker({ value, onChange, multi = false }: { value: any; onChange: (v: any) => void; multi?: boolean }) {
  const [q, setQ] = useState("");
  const { data } = useQuery({ queryKey: ["app-pick", q], queryFn: () => api("/apps", { params: { q, page_size: 8 } }), enabled: q.length >= 2 });
  const selected: number[] = multi ? (value ?? []) : value ? [value] : [];
  const names = useQueries({ queries: selected.map((id) => ({ queryKey: ["app", String(id)], queryFn: () => api(`/apps/${id}`) })) });
  return <div className="space-y-1">
    <div className="flex flex-wrap gap-1">{selected.map((id, i) => <span key={id} className="inline-flex items-center gap-1 rounded-full border border-app px-2 py-0.5 text-xs">
      {names[i]?.data?.name ?? `#${id}`}<button aria-label="Remove app" className="cursor-pointer" onClick={() => onChange(multi ? selected.filter((x) => x !== id) : null)}><X size={11} /></button></span>)}</div>
    <Input placeholder="Search apps already in Eshvyn (open/search new ones first)" value={q} onChange={(e) => setQ(e.target.value)} />
    {q.length >= 2 && <div className="max-h-48 overflow-y-auto rounded-lg border border-app">{(data?.data ?? []).map((a: any) => (
      <button key={a.id} className="flex w-full items-center gap-2 px-2 py-1.5 text-left text-xs hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer"
        onClick={() => { onChange(multi ? [...new Set([...selected, a.id])].slice(0, 6) : a.id); setQ(""); }}>
        <span className="font-medium">{a.name}</span><span className="text-muted">{a.store === "google_play" ? "Play" : "iOS"} · {a.publisher?.name}</span></button>))}
      {data && !data.data.length && <p className="p-2 text-xs text-muted">No match. Use Live Search to add the app first.</p>}</div>}
  </div>;
}

function WidgetEditor({ title, initial, onClose, onSave }: { title: string; initial?: Widget; onClose: () => void; onSave: (w: Widget) => void }) {
  const [w, setW] = useState<Widget>(initial ?? { type: "summary_kpis", title: "", width: TYPES.summary_kpis.width, config: {} });
  const c = w.config;
  const setC = (k: string, v: any) => setW({ ...w, config: { ...c, [k]: v } });
  const needsApp = ["app_installs", "app_metric", "revenue"].includes(w.type);
  const valid = (!needsApp || c.app_id) && (w.type !== "compare_installs" || (c.app_ids ?? []).length > 0);
  const storeCountry = ["top_chart", "genre_share", "breakouts"].includes(w.type);
  return <Dialog open onOpenChange={(o) => !o && onClose()} title={title} className="w-[min(94vw,620px)]">
    <div className="space-y-3">
      <Field label="Widget type"><Select value={w.type} onChange={(e) => { const t = e.target.value; setW({ type: t, title: w.title, width: TYPES[t].width, config: { ...TYPES[t].defaults } }); }}>
        {Object.entries(TYPES).map(([k, t]) => <option key={k} value={k}>{t.label}</option>)}</Select></Field>
      <p className="text-xs text-muted">{TYPES[w.type].desc}</p>
      <Field label="Title (optional)"><Input value={w.title} onChange={(e) => setW({ ...w, title: e.target.value })} placeholder={TYPES[w.type].label} /></Field>
      {needsApp && <Field label="App"><AppPicker value={c.app_id} onChange={(v) => setC("app_id", v)} /></Field>}
      {w.type === "compare_installs" && <Field label="Apps (1–6, Google Play)"><AppPicker multi value={c.app_ids} onChange={(v) => setC("app_ids", v)} /></Field>}
      {w.type === "app_metric" && <div className="flex gap-2">
        <Field label="Metric"><Select value={c.metric} onChange={(e) => setC("metric", e.target.value)}><option value="rating_count">Ratings count</option><option value="max_installs">Install counter (Play)</option><option value="min_installs">Install bracket (Play)</option><option value="rating">Rating</option></Select></Field>
        <Field label="Days"><Select value={c.days} onChange={(e) => setC("days", Number(e.target.value))}>{[30, 90, 365].map((d) => <option key={d} value={d}>{d}</option>)}</Select></Field></div>}
      {w.type === "tracked_apps" && <Field label="Show"><Select value={c.kind} onChange={(e) => setC("kind", e.target.value)}><option value="all">All tracked</option><option value="own">My apps</option><option value="competitor">Competitors</option></Select></Field>}
      {storeCountry && <div className="flex flex-wrap gap-2">
        <Field label="Store"><Select value={c.store} onChange={(e) => setW({ ...w, config: { ...c, store: e.target.value, category_id: e.target.value === "ios" ? "6014" : "GAME" } })}><option value="google_play">Google Play</option><option value="ios">App Store</option></Select></Field>
        <Field label="Country"><Select value={c.country} onChange={(e) => setC("country", e.target.value)}><option value="pk">Pakistan</option><option value="us">US</option></Select></Field>
        {w.type !== "breakouts" && <Field label="Chart"><Select value={c.chart} onChange={(e) => setC("chart", e.target.value)}><option value="free">Free</option><option value="grossing">Grossing</option><option value="paid">Paid</option></Select></Field>}
        {w.type === "top_chart" && <>
          <Field label="Category"><Select value={c.category_id} onChange={(e) => setC("category_id", e.target.value)}>
            {c.store === "ios" ? <><option value="0">Overall</option><option value="6014">Games</option></> : <><option value="GAME">Games</option><option value="APPLICATION">Apps</option></>}</Select></Field>
          <Field label="Rows"><Select value={c.limit} onChange={(e) => setC("limit", Number(e.target.value))}>{[5, 10, 20, 50].map((n) => <option key={n} value={n}>{n}</option>)}</Select></Field></>}
      </div>}
      <Field label="Width"><Select value={w.width} onChange={(e) => setW({ ...w, width: Number(e.target.value) })}><option value={1}>1/3</option><option value={2}>2/3</option><option value={3}>Full width</option></Select></Field>
      <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={!valid} onClick={() => onSave(w)}>Apply</Button></div>
    </div>
  </Dialog>;
}

// ------------------------------------------------------------------ widget renderers (live data)
function Loading() { return <Skeleton className="h-28" />; }
function Err({ e }: { e: unknown }) { return <p className="text-xs text-red-600">{(e as any)?.message ?? "Failed to load"}</p>; }

function WidgetBody({ w }: { w: Widget }) {
  switch (w.type) {
    case "summary_kpis": return <SummaryWidget />;
    case "tracked_apps": return <TrackedWidget kind={w.config.kind ?? "all"} />;
    case "app_installs": return <InstallsWidget appId={w.config.app_id} />;
    case "app_metric": return <MetricWidget appId={w.config.app_id} metric={w.config.metric ?? "rating_count"} days={w.config.days ?? 90} />;
    case "compare_installs": return <CompareWidget ids={w.config.app_ids ?? []} />;
    case "top_chart": return <TopChartWidget c={w.config} />;
    case "genre_share": return <GenreWidget c={w.config} />;
    case "breakouts": return <BreakoutsWidget c={w.config} />;
    case "keywords": return <KeywordsWidget />;
    case "alerts": return <AlertsWidget />;
    case "revenue": return <RevenueWidget appId={w.config.app_id} />;
    default: return <p className="text-xs text-muted">Unknown widget</p>;
  }
}

function useDash() { return useQuery({ queryKey: ["dashboard"], queryFn: () => api("/dashboard") }); }

function SummaryWidget() {
  const { data, error } = useDash();
  if (error) return <Err e={error} />;
  if (!data) return <Loading />;
  const s = data.summary;
  return <div className="grid grid-cols-2 gap-3 md:grid-cols-4">{[["My apps", s.own], ["Competitors", s.competitors], ["In charts now", s.charting], ["Unread alerts", s.unread_alerts]].map(([l, v]) =>
    <div key={l as string} className="rounded-lg border border-app p-3"><div className="text-xs text-muted">{l}</div><div className="text-2xl font-semibold">{v}{l === "In charts now" && <SourceTag p="observed" />}</div></div>)}</div>;
}

function TrackedWidget({ kind }: { kind: string }) {
  const { data, error } = useDash();
  if (error) return <Err e={error} />;
  if (!data) return <Loading />;
  const apps = data.apps.filter((a: any) => kind === "all" || a.tracked_kind === kind);
  if (!apps.length) return <EmptyState title="No tracked apps" />;
  return <div className="overflow-x-auto"><table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>App</th><th>Rating</th><th className="text-right">Ratings</th><th>Installs day / 7d / 30d</th><th>Best rank</th><th>Est. revenue (period shown)</th></tr></thead>
    <tbody>{apps.map((a: any) => <tr key={a.id}><td><AppCell a={a} size={26} /></td><td className="text-xs"><Stars v={a.rating} tag /></td><td className="text-right text-xs"><ObservedInt v={a.rating_count} /></td><td><InstallWindows m={a.play_install_counter} store={a.store} /></td>
      <td className="text-xs">{a.observed.best_rank ? <>#{a.observed.best_rank.rank} {a.observed.best_rank.country.toUpperCase()} <RankDelta change={a.observed.best_rank.change} /><SourceTag p="observed" /></> : <span className="text-muted">not charting</span>}</td>
      <td>{a.tracked_kind === "competitor" ? <RevenueCell r={a.revenue_estimate} ag={a.appgazers_estimate} /> : <span className="text-xs text-muted">Actuals tab</span>}</td></tr>)}</tbody></table></div>;
}

function useHistory(appId: number, days = 365) { return useQuery({ queryKey: ["history", String(appId), days], queryFn: () => api(`/apps/${appId}/history`, { params: { days } }), enabled: !!appId }); }

function InstallsWidget({ appId }: { appId: number }) {
  const dark = useUi((s) => s.theme === "dark");
  const { data, error } = useHistory(appId);
  const m = data?.installs;
  const option = useMemo(() => ({ tooltip: { trigger: "axis" }, grid: { left: 50, right: 10, top: 10, bottom: 24 }, xAxis: { type: "time" },
    yAxis: { type: "value", axisLabel: { formatter: (v: number) => Intl.NumberFormat("en", { notation: "compact" }).format(v) } },
    series: [{ type: "bar", data: (m?.daily ?? []).filter((d: any) => d.installs !== null).map((d: any) => [d.date, d.installs]) }] }), [m]);
  if (error) return <Err e={error} />;
  if (!data) return <Loading />;
  if (!m) return <p className="text-xs text-muted">No install counter yet (Google Play apps only). Open the app page once to start tracking.</p>;
  const v = (x: any) => x?.value !== null && x?.value !== undefined
    ? <>{fmtInt(x.value)}<SourceTag p="observed" />{x.complete === false && <span className="block text-[10px] font-normal text-muted">{x.days_covered}d so far</span>}</>
    : <span className="text-[11px] font-normal italic text-muted" title={x?.reason}>{x?.reason?.startsWith("Counter not updated") ? "not updated" : "—"}<SourceTag p="unavailable" /></span>;
  return <div><div className="mb-2 grid grid-cols-3 gap-2 text-xs">{[["Day", m.last_day], ["7 days", m.last_7d], ["30 days", m.last_30d]].map(([l, x]: any) =>
    <div key={l} className="min-w-0">{l}<b className="block truncate text-sm">{v(x)}</b></div>)}</div>
    {m.daily.length ? <><EChart option={option} height={160} dark={dark} /><p className="text-[10px] text-muted">Daily installs from the public Google Play counter<SourceTag p="observed" /></p></> : <p className="text-xs text-muted">Daily bars appear after the second daily snapshot.</p>}</div>;
}

function MetricWidget({ appId, metric, days }: { appId: number; metric: string; days: number }) {
  const dark = useUi((s) => s.theme === "dark");
  const { data, error } = useHistory(appId, days);
  const option = useMemo(() => ({ tooltip: { trigger: "axis" }, legend: { bottom: 0 }, grid: { left: 60, right: 10, top: 10, bottom: 36 }, xAxis: { type: "time" },
    yAxis: { type: "value", scale: true, axisLabel: { formatter: (v: number) => Intl.NumberFormat("en", { notation: "compact" }).format(v) } },
    series: Object.entries<any[]>(data?.series ?? {}).map(([cc, pts]) => ({ name: cc.toUpperCase(), type: "line", showSymbol: pts.length < 30,
      data: pts.filter((p) => p[metric] !== null && p[metric] !== undefined).map((p) => [p.date, p[metric]]) })) }), [data, metric]);
  if (error) return <Err e={error} />;
  if (!data) return <Loading />;
  return <><EChart option={option} height={200} dark={dark} /><p className="text-[10px] text-muted">Daily store snapshots<SourceTag p="observed" /></p></>;
}

function CompareWidget({ ids }: { ids: number[] }) {
  const dark = useUi((s) => s.theme === "dark");
  const hs = useQueries({ queries: ids.map((id) => ({ queryKey: ["history", String(id), 365], queryFn: () => api(`/apps/${id}/history`, { params: { days: 365 } }) })) });
  const ap = useQueries({ queries: ids.map((id) => ({ queryKey: ["app", String(id)], queryFn: () => api(`/apps/${id}`) })) });
  const option = useMemo(() => ({ tooltip: { trigger: "axis" }, legend: { bottom: 0, type: "scroll" }, grid: { left: 60, right: 10, top: 10, bottom: 40 }, xAxis: { type: "time" },
    yAxis: { type: "value", scale: true, axisLabel: { formatter: (v: number) => Intl.NumberFormat("en", { notation: "compact" }).format(v) } },
    series: ids.map((id, i) => ({ name: ap[i]?.data?.name ?? `#${id}`, type: "line",
      data: Object.values<any[]>(hs[i]?.data?.series ?? {}).flat().filter((p) => p.max_installs).map((p) => [p.date, p.max_installs]).sort() })) }), [hs.map((h) => h.dataUpdatedAt).join(), ap.map((a) => a.dataUpdatedAt).join()]);
  if (hs.some((h) => h.isLoading)) return <Loading />;
  return <><EChart option={option} height={240} dark={dark} /><p className="text-[10px] text-muted">Google Play lifetime install counter (worldwide)<SourceTag p="observed" /></p></>;
}

function TopChartWidget({ c }: { c: any }) {
  const { data, error } = useQuery({ queryKey: ["charts", c], queryFn: () => api("/charts", { params: { store: c.store, country: c.country, category_id: c.category_id, chart: c.chart } }) });
  if (error) return <Err e={error} />;
  if (!data) return <Loading />;
  if (!data.data.length) return <p className="text-xs text-muted">{data.meta?.message ?? "No snapshot yet."}</p>;
  return <div><p className="mb-1 text-[11px] text-muted">{c.store === "google_play" ? "Google Play" : "App Store"} · {c.country.toUpperCase()} · {c.chart} · {fmtDateTime(data.meta.captured_at)}<SourceTag p="observed" /></p>
    <ol className="space-y-1">{data.data.slice(0, c.limit ?? 10).map((a: any) => <li key={a.id} className="flex items-center gap-2"><span className="w-6 text-xs font-semibold text-muted">{a.rank}</span><AppCell a={a} size={24} /><span className="ml-auto"><RankDelta change={a.rank_change} isNew={a.is_new} /></span></li>)}</ol></div>;
}

function GenreWidget({ c }: { c: any }) {
  const dark = useUi((s) => s.theme === "dark");
  const { data, error } = useQuery({ queryKey: ["market", c.store, c.country, c.chart], queryFn: () => api("/market/overview", { params: c }) });
  if (error) return <Err e={error} />;
  if (!data) return <Loading />;
  const m = data.data;
  if (!m) return <p className="text-xs text-muted">{data.meta?.message}</p>;
  return <><EChart option={barOption(m.genre_share.slice(0, 8).map((g: any) => g.name), m.genre_share.slice(0, 8).map((g: any) => g.apps), true)} height={220} dark={dark} /><p className="text-[10px] text-muted">Apps per genre in the latest collected chart (not downloads)<SourceTag p="observed" /></p></>;
}

function BreakoutsWidget({ c }: { c: any }) {
  const { data, error } = useQuery({ queryKey: ["breakouts", c.store, c.country], queryFn: () => api("/market/breakouts", { params: { ...c, days: 7 } }) });
  if (error) return <Err e={error} />;
  if (!data) return <Loading />;
  if (!data.data.length) return <p className="text-xs text-muted">{data.meta?.message ?? "No breakouts in this window."}</p>;
  return <ul className="space-y-1">{data.data.slice(0, 10).map((a: any) => <li key={a.id} className="flex items-center gap-2"><AppCell a={a} size={24} /><span className="ml-auto text-xs">#{a.rank} {a.entered ? <Badge tone="violet">new</Badge> : `from #${a.previous_rank}`}<SourceTag p="observed" /></span></li>)}</ul>;
}

function KeywordsWidget() {
  const { data, error } = useQuery({ queryKey: ["tracked-keywords"], queryFn: () => api("/aso/keywords") });
  if (error) return <Err e={error} />;
  if (!data) return <Loading />;
  if (!data.data.length) return <p className="text-xs text-muted">No tracked keywords. Add some in ASO → Keyword Tracking.</p>;
  return <table className="data-table w-full text-xs"><thead><tr className="text-left text-muted"><th>Keyword</th><th>Mine</th><th>Δ</th><th>Best competitor</th></tr></thead>
    <tbody>{data.data.map((k: any) => <tr key={k.id}><td>{k.term} <span className="text-muted">{k.country.toUpperCase()}</span></td><td>{k.my_best_position ? <>#{k.my_best_position}<SourceTag p="observed" /></> : <span className="text-muted" title="Not in the observed results">—</span>}</td><td><RankDelta change={k.my_change} /></td><td>{k.competitor_best_position ? <>#{k.competitor_best_position}<SourceTag p="observed" /></> : <span className="text-muted" title="Not in the observed results">—</span>}</td></tr>)}</tbody></table>;
}

function AlertsWidget() {
  const { data, error } = useQuery({ queryKey: ["notifications"], queryFn: () => api("/alerts/notifications") });
  if (error) return <Err e={error} />;
  if (!data) return <Loading />;
  if (!data.data.length) return <p className="text-xs text-muted">No alerts yet.</p>;
  return <ul className="space-y-1.5 text-xs">{data.data.slice(0, 8).map((n: any) => <li key={n.id}>{!n.read && <span className="mr-1 inline-block h-1.5 w-1.5 rounded-full bg-brand-600" />}{n.title} <span className="text-muted">· {fmtDate(n.created_at)}</span></li>)}</ul>;
}

function RevenueWidget({ appId }: { appId: number }) {
  const lic = useQuery({ queryKey: ["licensed", String(appId)], queryFn: () => api(`/apps/${appId}/licensed-estimates`) });
  const cal = useQuery({ queryKey: ["rev-est", String(appId)], queryFn: () => api(`/apps/${appId}/revenue-estimate`), enabled: lic.isFetched && !lic.data?.available });
  if (lic.isLoading) return <Loading />;
  const has = (v: any) => v !== null && v !== undefined;
  if (lic.data?.available) {
    const L = lic.data;
    return <div className="grid grid-cols-3 gap-2 text-xs">{[["Day", L.last_day], ["7 days", L.last_7d], ["30 days", L.last_30d]].map(([l, w]: any) =>
      <div key={l}>{l}{has(w?.revenue)
        ? <b className="block text-base">{Math.round(w.revenue).toLocaleString()} {L.currency}<SourceTag p="licensed" /></b>
        : <span className="block text-base italic text-muted" title={w?.reason ?? "Not reported by Appfigures for this window"}>—<SourceTag p="unavailable" /></span>}
        <span className="text-muted">{has(w?.downloads) ? `${fmtInt(w.downloads)} dl` : "downloads n/a"}</span></div>)}
      <p className="col-span-3 text-[11px] text-muted">Licensed estimate (Appfigures)</p></div>;
  }
  const r = cal.data;
  if (!r) return <Loading />;
  if (!r.available) return <p className="text-xs text-muted">{r.reason}<SourceTag p="unavailable" /></p>;
  return <div className="grid grid-cols-3 gap-2 text-xs">{[["Day", r.last_day], ["7 days", r.last_7d], ["30 days", r.last_30d]].map(([l, w]: any) =>
    <div key={l}>{l}{has(w?.value)
      ? <b className="block text-base">~{Math.round(w.value).toLocaleString()} {r.currency}{w.complete === false ? "…" : ""}<SourceTag p="estimated" /></b>
      : <span className="block text-base italic text-muted" title={w?.reason ?? "Insufficient data"}>—<SourceTag p="unavailable" /></span>}
      {w?.complete === false && <span className="text-muted">{w.days_covered}d so far</span>}</div>)}
    <p className="col-span-3 text-[11px] text-muted">Estimated from your own revenue per install (Eshvyn model)</p></div>;
}
