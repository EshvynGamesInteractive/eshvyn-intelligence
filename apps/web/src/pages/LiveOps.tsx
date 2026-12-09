import { useEffect, useMemo, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, post } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { AppIcon, Badge, Button, Card, Input, Kpi, PageHeader, Select } from '@/components/ui';
import { BarList } from '@/components/AdCreativeCard';

type AppRef = { id: number; name: string; icon_url: string; genre?: string; publisher?: string } | null;
type Ev = { id: number; store: string; kind: string; kind_label: string; title: string; subtitle: string; description: string; start_at: string | null; end_at: string | null;
  days: number | null; status: 'live' | 'upcoming' | 'ended'; url: string; image_url: string; countries: string[]; mechanics: string[]; season: string; first_seen: string; app: AppRef };
type Labels = { kinds: Record<string, string>; mechanics: Record<string, string>; seasons: Record<string, string> };
type Meta = { source: string; history_since: string | null; note: string };
type Group = { key: string; label: string; events: number; games: number; median_days: number | null; examples: Ev[] };

export const liveOpsViews: Record<string, string> = {
  overview: 'Live Ops Overview', calendar: 'Game Event Calendar', events: 'In-Game Events', history: 'Event History', offers: 'Promotional Offers',
  limited: 'Limited-Time Events', seasonal: 'Seasonal Events', 'battle-pass': 'Battle Pass Analysis', rewards: 'Reward System Analysis',
  updates: 'Game Update Monitoring', mechanics: 'Event Mechanics', deconstruction: 'Game Deconstruction', correlation: 'Event and Revenue Correlation',
  benchmark: 'Live Ops Benchmarking',
};
const SECTION_LABELS: Record<string, string> = { summary: 'Summary', core_loop: 'Core loop', progression: 'Progression & economy', monetization: 'Monetization',
  live_ops: 'Live ops cadence', social: 'Social & competition', onboarding: 'Onboarding / FTUE', art_audio: 'Art & audio', takeaways: 'Takeaways for our games' };
const STATUS_TONE: Record<string, string> = { live: 'green', upcoming: 'blue', ended: 'gray' };
const KIND_COLOR: Record<string, string> = { special_event: '#0d9488', live_event: '#14b8a6', major_update: '#6366f1', new_season: '#f59e0b', challenge: '#ec4899',
  competition: '#ef4444', premiere: '#8b5cf6', offer: '#eab308', event: '#0ea5e9', crossover: '#10b981', other: '#64748b', pre_registration: '#94a3b8' };

const fmt = (s: string | null) => s ? new Date(s).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: undefined }) : '—';
const num = (v: any, d = 1) => v == null ? '—' : Number(v).toLocaleString(undefined, { maximumFractionDigits: d });

function useControls() {
  const [params, setParams] = useSearchParams();
  const store = params.get('store') || 'google_play'; const country = params.get('country') || 'pk'; const scope = params.get('scope') || 'charts';
  const set = (k: string, v: string) => { const p = new URLSearchParams(params); p.set(k, v); setParams(p, { replace: true }); };
  return { store, country, scope, set, params };
}

function Controls({ store, country, scope, set, noScope }: { store: string; country: string; scope: string; set: (k: string, v: string) => void; noScope?: boolean }) {
  return <Card className="p-3"><div className="flex flex-wrap items-center gap-2">
    <Select aria-label="Store" value={store} onChange={e => set('store', e.target.value)}><option value="google_play">Google Play</option><option value="ios">App Store</option></Select>
    <Select aria-label="Country" value={country} onChange={e => set('country', e.target.value)}><option value="pk">Pakistan</option><option value="us">United States</option></Select>
    {!noScope && <Select aria-label="Games" value={scope} onChange={e => set('scope', e.target.value)}>
      <option value="charts">Today’s Top Free + Grossing games</option><option value="tracked">Your games + tracked competitors</option><option value="mine">Your games only</option><option value="all">Every game collected</option></Select>}
    <span className="ml-auto"><Badge tone="green">Observed</Badge></span>
  </div></Card>;
}

function GameLink({ app }: { app: AppRef }) {
  if (!app) return <span className="text-muted">—</span>;
  return <Link to={`/apps/${app.id}`} className="flex min-w-0 items-center gap-2 hover:underline"><AppIcon src={app.icon_url} name={app.name} size={22} /><span className="max-w-[200px] truncate">{app.name}</span></Link>;
}

function Tags({ e, labels }: { e: Ev; labels?: Labels }) {
  return <div className="flex flex-wrap gap-1">
    <Badge tone={STATUS_TONE[e.status]}>{e.status}</Badge><Badge>{e.kind_label}</Badge>
    {e.season && <Badge tone="amber">{labels?.seasons[e.season] ?? e.season}</Badge>}
    {e.mechanics.slice(0, 3).map(m => <Badge key={m} tone="violet">{labels?.mechanics[m] ?? m}</Badge>)}
  </div>;
}

function EventCards({ events, labels, empty }: { events: Ev[]; labels?: Labels; empty: string }) {
  if (!events.length) return <p className="p-4 text-sm text-muted">{empty}</p>;
  return <div className="grid gap-3 p-4 sm:grid-cols-2 xl:grid-cols-3">{events.map(e => <a key={e.id} href={e.url || undefined} target="_blank" rel="noreferrer" className="overflow-hidden rounded-lg border border-app hover:shadow-sm">
    {e.image_url ? <img src={e.image_url} alt="" loading="lazy" referrerPolicy="no-referrer" className="aspect-video w-full object-cover" /> : <div className="aspect-video w-full" style={{ background: KIND_COLOR[e.kind] ?? '#64748b', opacity: 0.15 }} />}
    <div className="space-y-1.5 p-3">
      <div className="flex items-center gap-2 text-xs text-muted">{e.app && <><AppIcon src={e.app.icon_url} name={e.app.name} size={18} /><span className="truncate">{e.app.name}</span></>}</div>
      <p className="font-medium leading-snug">{e.title}</p>
      {(e.subtitle || e.description) && <p className="line-clamp-2 text-xs text-muted">{e.subtitle || e.description}</p>}
      <p className="text-xs">{fmt(e.start_at)} → {fmt(e.end_at)}{e.days != null ? ` · ${num(e.days)} days` : ''}</p>
      <Tags e={e} labels={labels} />
    </div></a>)}</div>;
}

function EventTable({ events, labels, empty, extra }: { events: Ev[]; labels?: Labels; empty: string; extra?: { head: string; cell: (e: any) => React.ReactNode } }) {
  if (!events.length) return <p className="p-4 text-sm text-muted">{empty}</p>;
  return <div className="overflow-x-auto"><table className="data-table"><thead><tr><th>Game</th><th>Event</th><th>Type & tags</th><th>Start</th><th>End</th><th>Days</th>{extra && <th>{extra.head}</th>}</tr></thead><tbody>
    {events.map(e => <tr key={e.id}><td><GameLink app={e.app} /></td><td className="max-w-xs">{e.url ? <a className="hover:underline" href={e.url} target="_blank" rel="noreferrer">{e.title}</a> : e.title}{e.subtitle && <div className="text-xs text-muted">{e.subtitle}</div>}</td>
      <td><Tags e={e} labels={labels} /></td><td className="text-xs">{fmt(e.start_at)}</td><td className="text-xs">{fmt(e.end_at)}</td><td>{num(e.days)}</td>{extra && <td>{extra.cell(e)}</td>}</tr>)}
  </tbody></table></div>;
}

function MetaNote({ meta, extra }: { meta?: Meta; extra?: string }) {
  if (!meta) return null;
  return <p className="text-xs text-muted">{meta.source}. {meta.note}{meta.history_since ? ` Collected since ${meta.history_since}.` : ''}{extra ? ' ' + extra : ''}</p>;
}

function useEvents(c: ReturnType<typeof useControls>, extra: Record<string, any> = {}, enabled = true) {
  return useQuery({ queryKey: ['liveops', 'events', c.store, c.country, c.scope, extra], enabled,
    queryFn: () => api<{ data: Ev[]; total: number; kinds: { kind: string; label: string; events: number }[]; labels: Labels; meta: Meta }>('/liveops/events', { params: { store: c.store, country: c.country, scope: c.scope, ...extra } }) });
}

function useBreakdown(c: ReturnType<typeof useControls>, by: string) {
  return useQuery({ queryKey: ['liveops', 'breakdown', c.store, c.country, c.scope, by],
    queryFn: () => api<{ events: number; groups: Group[]; labels: Record<string, string>; meta: Meta }>('/liveops/breakdown', { params: { store: c.store, country: c.country, scope: c.scope, by } }) });
}

function Overview({ c }: { c: ReturnType<typeof useControls> }) {
  const q = useQuery({ queryKey: ['liveops', 'overview', c.store, c.country, c.scope], queryFn: () => api<any>('/liveops/overview', { params: { store: c.store, country: c.country, scope: c.scope } }) });
  const labels = useEvents(c, { limit: 1 }).data?.labels;
  if (!q.data) return <p>Loading…</p>;
  const k = q.data.kpis;
  return <>
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <Kpi label="Live now" value={String(k.live_now)} hint={`${k.starting_7d} starting in the next 7 days`} provenance="observed" />
      <Kpi label="Games running events" value={String(k.games_with_events)} hint={`${k.games_checked} games checked${k.games_in_scope != null ? ` of ${k.games_in_scope}` : ''}`} />
      <Kpi label="Events started, last 30 days" value={String(k.started_30d)} hint={`${k.events_total} events stored`} />
      <Kpi label="Median event length" value={k.median_days != null ? `${num(k.median_days)} days` : '—'} hint="Start to end, as the store lists it" />
    </div>
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="p-5"><h2 className="mb-3 font-semibold">Event types</h2><BarList rows={q.data.kinds.map((x: any) => ({ name: x.label, value: x.events }))} empty="No events collected yet." /></Card>
      <Card className="p-5"><h2 className="mb-3 font-semibold">Most active games</h2><ul className="space-y-2">{q.data.top_games.map((g: any) => <li key={g.app?.id} className="flex items-center justify-between gap-2 text-sm"><GameLink app={g.app} /><span className="text-muted">{g.events} events{g.live ? ` · ${g.live} live` : ''}</span></li>)}</ul>
        {!q.data.top_games.length && <p className="text-sm text-muted">No events yet.</p>}</Card>
    </div>
    <Card><h2 className="px-4 pt-4 font-semibold">Live now</h2><EventCards events={q.data.live} labels={labels} empty="No live events in these games right now." /></Card>
    <Card><h2 className="px-4 pt-4 font-semibold">Starting in the next 7 days</h2><EventTable events={q.data.upcoming} labels={labels} empty="Nothing announced for the next 7 days." /></Card>
    <MetaNote meta={q.data.meta} />
  </>;
}

function Calendar({ c }: { c: ReturnType<typeof useControls> }) {
  const [win, setWin] = useState({ back: 14, ahead: 30 });
  const range = useMemo(() => { const t = new Date(); const s = new Date(t.getTime() - win.back * 864e5); const e = new Date(t.getTime() + win.ahead * 864e5); return { start: s.toISOString().slice(0, 10), end: e.toISOString().slice(0, 10) }; }, [win]);
  const q = useQuery({ queryKey: ['liveops', 'calendar', c.store, c.country, c.scope, range], queryFn: () => api<any>('/liveops/calendar', { params: { store: c.store, country: c.country, scope: c.scope, ...range } }) });
  if (!q.data) return <p>Loading…</p>;
  const s = new Date(q.data.start + 'T00:00:00Z').getTime(); const e = new Date(q.data.end + 'T23:59:59Z').getTime(); const span = e - s;
  const pos = (iso: string | null, fallback: number) => Math.min(100, Math.max(0, ((iso ? new Date(iso).getTime() : fallback) - s) / span * 100));
  const todayPct = pos(new Date().toISOString(), s);
  const weeks: number[] = []; for (let t = s; t <= e; t += 7 * 864e5) weeks.push(t);
  return <Card className="space-y-3 p-4">
    <div className="flex flex-wrap items-center gap-2 text-sm"><span className="text-muted">Window</span>
      <Select aria-label="Days back" value={win.back} onChange={e2 => setWin({ ...win, back: Number(e2.target.value) })}>{[7, 14, 30, 60].map(d => <option key={d} value={d}>{d} days back</option>)}</Select>
      <Select aria-label="Days ahead" value={win.ahead} onChange={e2 => setWin({ ...win, ahead: Number(e2.target.value) })}>{[14, 30, 45, 60].map(d => <option key={d} value={d}>{d} days ahead</option>)}</Select>
      <span className="ml-auto flex flex-wrap gap-2 text-xs">{Object.entries(KIND_COLOR).slice(0, 8).map(([k, col]) => <span key={k} className="flex items-center gap-1"><span className="inline-block h-2 w-3 rounded" style={{ background: col }} />{k.replace('_', ' ')}</span>)}</span></div>
    {!q.data.games.length ? <p className="p-4 text-sm text-muted">No events in this window yet.</p> : <div className="overflow-x-auto"><div className="min-w-[760px]">
      <div className="relative ml-52 h-5 border-b border-app text-[10px] text-muted">{weeks.map(w => <span key={w} className="absolute" style={{ left: `${(w - s) / span * 100}%` }}>{new Date(w).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}</span>)}</div>
      {q.data.games.map((g: any) => <div key={g.app?.id} className="flex items-stretch border-b border-app/60">
        <div className="w-52 shrink-0 py-1.5 pr-2 text-sm"><GameLink app={g.app} /></div>
        <div className="relative flex-1" style={{ minHeight: 8 + g.events.length * 0 + 26 }}>
          <div className="absolute inset-y-0 w-px bg-red-400" style={{ left: `${todayPct}%` }} title="Today" />
          {g.events.map((ev: Ev, i: number) => { const l = pos(ev.start_at, s); const r = pos(ev.end_at, e); return <a key={ev.id} href={ev.url || undefined} target="_blank" rel="noreferrer"
            title={`${ev.title} · ${fmt(ev.start_at)} → ${fmt(ev.end_at)} · ${ev.kind_label}`} className="absolute h-4 truncate rounded px-1 text-[10px] leading-4 text-white hover:opacity-80"
            style={{ left: `${l}%`, width: `${Math.max(0.8, r - l)}%`, top: 5 + (i % 3) * 6, background: KIND_COLOR[ev.kind] ?? '#64748b', opacity: ev.status === 'ended' ? 0.55 : 1 }}>{ev.title}</a>; })}
        </div></div>)}
    </div></div>}
    <p className="text-xs text-muted">Bars run from each event’s start to end date. Red line = today. Hover a bar for details; click to open it in the store.</p>
    <MetaNote meta={q.data.meta} />
  </Card>;
}

function EventList({ c, status, title, extraParams = {}, cards }: { c: ReturnType<typeof useControls>; status: string; title: string; extraParams?: Record<string, any>; cards?: boolean }) {
  const [kind, setKind] = useState(''); const [q, setQ] = useState('');
  const ev = useEvents(c, { status, kind: kind || undefined, q: q || undefined, ...extraParams });
  return <Card>
    <div className="flex flex-wrap items-center gap-2 p-4"><h2 className="font-semibold">{title}</h2><span className="text-sm text-muted">{ev.data?.total ?? 0} events</span>
      <span className="ml-auto flex flex-wrap gap-2">
        <Select aria-label="Event type" value={kind} onChange={e => setKind(e.target.value)}><option value="">All types</option>{(ev.data?.kinds ?? []).map(k => <option key={k.kind} value={k.kind}>{k.label} ({k.events})</option>)}</Select>
        <Input aria-label="Search events" placeholder="Search game or event" value={q} onChange={e => setQ(e.target.value)} /></span></div>
    {!ev.data ? <p className="p-4">Loading…</p> : cards ? <EventCards events={ev.data.data} labels={ev.data.labels} empty="No events match." /> : <EventTable events={ev.data.data} labels={ev.data.labels} empty="No events match." />}
    <div className="px-4 pb-4"><MetaNote meta={ev.data?.meta} /></div>
  </Card>;
}

function BreakdownView({ c, by, title, explain }: { c: ReturnType<typeof useControls>; by: string; title: string; explain: string }) {
  const q = useBreakdown(c, by);
  const labels = useEvents(c, { limit: 1 }).data?.labels;
  const [open, setOpen] = useState<string | null>(null);
  if (!q.data) return <p>Loading…</p>;
  return <>
    <Card className="p-5"><h2 className="mb-1 font-semibold">{title}</h2><p className="mb-3 text-sm text-muted">{explain}</p>
      <BarList rows={q.data.groups.map(g => ({ name: `${g.label} · ${g.games} games${g.median_days != null ? ` · median ${num(g.median_days)} days` : ''}`, value: g.events }))} empty="No events in this group yet." /></Card>
    {q.data.groups.map(g => <Card key={g.key}><button className="flex w-full items-center justify-between p-4 text-left" onClick={() => setOpen(open === g.key ? null : g.key)}>
      <span className="font-medium">{g.label}</span><span className="text-sm text-muted">{g.events} events · {g.games} games {open === g.key ? '▲' : '▼'}</span></button>
      {open === g.key && <EventTable events={g.examples} labels={labels} empty="" />}</Card>)}
    <MetaNote meta={q.data.meta} extra="Each group shows its 6 most recent events." />
  </>;
}

function Systems({ c, system }: { c: ReturnType<typeof useControls>; system: 'pass' | 'rewards' | 'offers' }) {
  const q = useQuery({ queryKey: ['liveops', 'systems', c.store, c.country, c.scope, system], queryFn: () => api<any>('/liveops/systems', { params: { store: c.store, country: c.country, scope: c.scope, system } }) });
  const labels = useEvents(c, { limit: 1 }).data?.labels;
  if (!q.data) return <p>Loading…</p>;
  const d = q.data;
  return <>
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      {system !== 'offers' && <Kpi label={`Games with ${d.tag_label.toLowerCase()} in their listing`} value={String(d.games_tagged)} hint={`of ${d.games_in_scope} games in scope`} provenance="observed" />}
      <Kpi label={system === 'offers' ? 'Offer & sale events' : 'Matching events'} value={String(d.events_total)} hint={`${d.games_with_events} games`} />
      {system === 'pass' && <Kpi label="Median season length" value={d.season_days_median != null ? `${num(d.season_days_median)} days` : '—'} hint="From App Store 'New season' events" />}
      <Kpi label={system === 'pass' ? 'Pass items on sale' : system === 'offers' ? 'Packs & bundles on sale' : 'Reward items on sale'} value={c.store === 'ios' ? String(d.iap_items.length) : 'App Store only'} hint="Top in-app purchases on App Store listings" />
    </div>
    <Card><h2 className="px-4 pt-4 font-semibold">{system === 'pass' ? 'Pass and season events' : system === 'rewards' ? 'Login-reward and boost events' : 'Offers and sales'}</h2>
      <EventTable events={d.events} labels={labels} empty="No matching events collected yet." /></Card>
    {c.store === 'ios' ? <Card className="overflow-x-auto"><h2 className="px-4 pt-4 font-semibold">In-app purchase items</h2>
      {d.iap_items.length ? <table className="data-table"><thead><tr><th>Game</th><th>Item</th><th>Price</th><th>Subscription</th></tr></thead><tbody>
        {d.iap_items.map((i: any, n: number) => <tr key={n}><td><GameLink app={i.app} /></td><td>{i.name}</td><td>{i.price}</td><td>{i.subscription ? 'Yes' : ''}</td></tr>)}</tbody></table>
        : <p className="p-4 text-sm text-muted">No matching item names in the App Store top in-app purchases of these games.</p>}</Card>
      : <Card className="p-4 text-sm text-muted">Switch to App Store to see item names and prices: Google Play listings show only a price range per item.</Card>}
    {system !== 'offers' && d.tagged_games.length > 0 && <Card className="p-4"><h2 className="mb-2 font-semibold">Games whose listing mentions {d.tag_label.toLowerCase()}</h2>
      <div className="flex flex-wrap gap-2">{d.tagged_games.map((g: any) => <Link key={g.id} to={`/apps/${g.id}`} className="flex items-center gap-1 rounded border border-app px-2 py-1 text-xs hover:bg-gray-50 dark:hover:bg-white/5"><AppIcon src={g.icon_url} name={g.name} size={16} />{g.name}</Link>)}</div>
      <p className="mt-2 text-xs text-muted">{d.meta.tag_source}.</p></Card>}
    <MetaNote meta={d.meta} />
  </>;
}

function Updates({ c }: { c: ReturnType<typeof useControls> }) {
  const [days, setDays] = useState(30);
  const q = useQuery({ queryKey: ['liveops', 'updates', c.store, c.country, c.scope, days], queryFn: () => api<any>('/liveops/updates', { params: { store: c.store, country: c.country, scope: c.scope, days } }) });
  const labels = useEvents(c, { limit: 1 }).data?.labels;
  if (!q.data) return <p>Loading…</p>;
  return <>
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <Kpi label="Version updates" value={String(q.data.updates.length)} hint={`${q.data.games_updated ?? 0} games, last ${days} days`} provenance="observed" />
      <Kpi label="'Major update' events" value={String(q.data.major_events.length)} hint="Announced on the store listing" />
      <Card className="flex items-center p-4"><Select aria-label="Window" value={days} onChange={e => setDays(Number(e.target.value))}>{[7, 14, 30, 60, 90].map(d => <option key={d} value={d}>Last {d} days</option>)}</Select></Card>
    </div>
    <Card className="overflow-x-auto"><h2 className="px-4 pt-4 font-semibold">Version changes</h2>
      {q.data.updates.length ? <table className="data-table"><thead><tr><th>Game</th><th>Version</th><th>Seen</th><th>What’s new</th><th>Tags</th></tr></thead><tbody>
        {q.data.updates.map((u: any, i: number) => <tr key={i}><td><GameLink app={u.app} /></td><td className="whitespace-nowrap text-xs">{u.from_version} → <b>{u.to_version}</b></td><td className="text-xs">{u.seen_on}</td>
          <td className="max-w-md text-xs"><p className="line-clamp-3 whitespace-pre-line">{u.notes || '—'}</p></td>
          <td><div className="flex flex-wrap gap-1">{u.season && <Badge tone="amber">{labels?.seasons[u.season] ?? u.season}</Badge>}{u.mechanics.slice(0, 3).map((m: string) => <Badge key={m} tone="violet">{labels?.mechanics[m] ?? m}</Badge>)}</div></td></tr>)}
      </tbody></table> : <p className="p-4 text-sm text-muted">No version changes seen yet in this window.</p>}</Card>
    <Card><h2 className="px-4 pt-4 font-semibold">Major update events</h2><EventTable events={q.data.major_events} labels={labels} empty="No 'major update' events in this window." /></Card>
    <p className="text-xs text-muted">{q.data.meta.update_source}. {q.data.meta.note}</p>
  </>;
}

function Correlation({ c }: { c: ReturnType<typeof useControls> }) {
  const [win, setWin] = useState(7);
  const q = useQuery({ queryKey: ['liveops', 'correlation', c.store, c.country, c.scope, win], queryFn: () => api<any>('/liveops/correlation', { params: { store: c.store, country: c.country, scope: c.scope, window: win } }) });
  const labels = useEvents(c, { limit: 1 }).data?.labels;
  if (!q.data) return <p>Loading…</p>;
  const d = q.data;
  return <>
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <Kpi label="Events measured" value={String(d.measured)} hint="With Top Grossing ranks before and during" provenance="observed" />
      <Kpi label="Rank went up" value={String(d.improved)} hint={`${d.worsened} went down`} />
      <Kpi label="Median rank change" value={d.median_change != null ? `${d.median_change > 0 ? '+' : ''}${num(d.median_change)}` : '—'} hint="Positive = moved up the chart" />
      <Card className="flex items-center p-4"><Select aria-label="Days compared" value={win} onChange={e => setWin(Number(e.target.value))}>{[3, 5, 7, 10, 14].map(x => <option key={x} value={x}>{x} days before vs during</option>)}</Select></Card>
    </div>
    {d.by_kind.length > 0 && <Card className="overflow-x-auto"><h2 className="px-4 pt-4 font-semibold">By event type</h2><table className="data-table"><thead><tr><th>Type</th><th>Events</th><th>Median rank change</th><th>Share that moved up</th></tr></thead><tbody>
      {d.by_kind.map((k: any) => <tr key={k.kind}><td>{k.label}</td><td>{k.events}</td><td>{k.median_change > 0 ? '+' : ''}{num(k.median_change)}</td><td>{num(k.improved_pct)}%</td></tr>)}</tbody></table></Card>}
    <Card><h2 className="px-4 pt-4 font-semibold">Events and Top Grossing rank</h2>
      <EventTable events={d.events} labels={labels} empty="Not enough chart history around events yet. This fills in as events and daily ranks accumulate."
        extra={{ head: 'Rank before → during', cell: (e: any) => <span className={e.rank_change > 0 ? 'text-emerald-700 dark:text-emerald-300' : e.rank_change < 0 ? 'text-red-600' : ''}>#{num(e.rank_before)} → #{num(e.rank_during)} ({e.rank_change > 0 ? '+' : ''}{num(e.rank_change)})</span> }} /></Card>
    <p className="text-xs text-muted">{d.meta.rank_source}. {d.meta.note} Days the game was outside the top 100 have no rank and are left out.</p>
  </>;
}

function Benchmark({ c }: { c: ReturnType<typeof useControls> }) {
  const [days, setDays] = useState(90);
  const q = useQuery({ queryKey: ['liveops', 'benchmark', c.store, c.country, days], queryFn: () => api<any>('/liveops/benchmark', { params: { store: c.store, country: c.country, days } }) });
  if (!q.data) return <p>Loading…</p>;
  const g = q.data.groups;
  const box = (label: string, x: any) => <Kpi label={label} value={x.events_median != null ? `${num(x.events_median)} events` : '—'} hint={`${x.games} games · ${num(x.per_month_median)} / month · ${num(x.versions_median, 0)} versions`} />;
  return <>
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">{box('Your games (median)', g.own)}{box('Tracked competitors (median)', g.competitor)}{box('Chart games (median)', g.chart)}
      <Card className="flex items-center p-4"><Select aria-label="Window" value={days} onChange={e => setDays(Number(e.target.value))}>{[30, 90, 180, 365].map(d => <option key={d} value={d}>Last {d} days</option>)}</Select></Card></div>
    <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Game</th><th>Group</th><th>Events</th><th>Per month</th><th>Median length</th><th>Live now</th><th>Types</th><th>Versions</th></tr></thead><tbody>
      {q.data.rows.map((r: any) => <tr key={r.app.id}><td><GameLink app={r.app} /></td><td>{r.group === 'own' ? <Badge tone="teal">Yours</Badge> : r.group === 'competitor' ? <Badge>Competitor</Badge> : <Badge tone="gray">Chart</Badge>}</td>
        <td>{r.checked ? r.events : <span className="text-muted">not checked</span>}</td><td>{r.checked ? num(r.per_month) : '—'}</td><td>{r.median_days != null ? `${num(r.median_days)} d` : '—'}</td><td>{r.live_now || ''}</td>
        <td className="text-xs">{Object.entries(r.kinds).map(([k, v]) => `${k.replace('_', ' ')} ${v}`).join(' · ') || '—'}</td><td>{r.versions || '—'}</td></tr>)}</tbody></table></Card>
    <p className="text-xs text-muted">{q.data.meta.note}</p>
  </>;
}

function Deconstruction() {
  const { user } = useAuth(); const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const appId = Number(params.get('app')) || 0;
  const [q, setQ] = useState('');
  const list = useQuery({ queryKey: ['liveops', 'decons'], queryFn: () => api<any>('/liveops/deconstructions') });
  const tracked = useQuery({ queryKey: ['my-apps', 'competitor'], queryFn: () => api<any>('/my-apps', { params: { kind: 'competitor' } }) });
  const found = useQuery({ queryKey: ['apps-find', q, 12], enabled: q.trim().length >= 2, queryFn: () => api<any>('/apps', { params: { q, page_size: 12, is_game: true } }) });
  const d = useQuery({ queryKey: ['liveops', 'decon', appId], enabled: !!appId, queryFn: () => api<any>(`/liveops/deconstruction/${appId}`) });
  const [draft, setDraft] = useState<Record<string, string>>({});
  useEffect(() => { if (d.data) setDraft(d.data.sections ?? {}); }, [d.data]);
  const save = useMutation({ mutationFn: () => api(`/liveops/deconstruction/${appId}`, { method: 'PUT', body: JSON.stringify({ sections: Object.fromEntries(Object.keys(SECTION_LABELS).map(k => [k, draft[k] ?? ''])) }) }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['liveops', 'decon', appId] }); qc.invalidateQueries({ queryKey: ['liveops', 'decons'] }); } });
  const pick = (id: number) => { const p = new URLSearchParams(params); p.set('app', String(id)); setParams(p, { replace: true }); setQ(''); };
  const Tile = ({ a, hint }: { a: any; hint?: string }) => <button onClick={() => pick(a.id)} className="flex min-w-0 items-center gap-2 rounded-lg border border-app p-2 text-left hover:bg-gray-50 dark:hover:bg-white/5">
    <AppIcon src={a.icon_url} name={a.name} size={28} /><span className="min-w-0"><span className="block truncate text-sm font-medium">{a.name}</span><span className="block truncate text-[11px] text-muted">{hint ?? (a.store === 'google_play' ? 'Google Play' : 'App Store')}</span></span></button>;
  const f = d.data?.facts;
  return <>
    <Card className="space-y-3 p-4">
      <Input placeholder="Search a game to deconstruct" value={q} onChange={e => setQ(e.target.value)} />
      {q.trim().length >= 2 && <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{(found.data?.data ?? []).map((a: any) => <Tile key={a.id} a={a} />)}</div>}
      {(list.data?.data ?? []).length > 0 && <><p className="text-xs font-medium text-muted">Your team’s deconstructions</p><div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{list.data.data.map((x: any) => <Tile key={x.app.id} a={x.app} hint={`${x.filled}/${list.data.sections.length} sections · ${x.updated_at.slice(0, 10)}`} />)}</div></>}
      {(tracked.data?.data ?? []).length > 0 && <><p className="text-xs font-medium text-muted">Tracked competitors</p><div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{tracked.data.data.map((a: any) => <Tile key={a.id} a={a} />)}</div></>}
    </Card>
    {appId > 0 && d.data && <div className="grid gap-4 xl:grid-cols-3">
      <Card className="space-y-3 p-5 xl:col-span-2">
        <div className="flex items-center gap-3"><AppIcon src={d.data.app.icon_url} name={d.data.app.name} size={40} /><div><h2 className="font-semibold">{d.data.app.name}</h2><p className="text-xs text-muted">{d.data.app.genre} · {d.data.app.publisher}{d.data.updated_at ? ` · saved ${d.data.updated_at.slice(0, 10)}` : ''}</p></div><Badge tone="violet" className="ml-auto">Your team’s write-up</Badge></div>
        {Object.entries(SECTION_LABELS).map(([k, label]) => <label key={k} className="block text-sm"><span className="font-medium">{label}</span>
          <textarea rows={k === 'summary' || k === 'takeaways' ? 3 : 4} disabled={user?.role === 'viewer'} className="mt-1 w-full rounded border bg-panel p-2 text-sm" value={draft[k] ?? ''} onChange={e => setDraft({ ...draft, [k]: e.target.value })} /></label>)}
        {user?.role !== 'viewer' && <div className="flex items-center gap-2"><Button disabled={save.isPending} onClick={() => save.mutate()}>Save deconstruction</Button>{save.isSuccess && <span role="status" className="text-sm">Saved.</span>}{save.isError && <span role="alert" className="text-sm text-red-600">{save.error.message}</span>}</div>}
      </Card>
      <div className="space-y-4">
        <Card className="space-y-2 p-4 text-sm"><h3 className="font-semibold">What the data already shows</h3>
          <p><b>Events seen:</b> {f.events_total} {Object.entries(f.event_kinds).map(([k, v]) => `· ${d.data.labels.kinds[k] ?? k} ${v}`).join(' ')}</p>
          {Object.keys(f.mechanics).length > 0 && <p><b>Event mechanics:</b> {Object.entries(f.mechanics).map(([k, v]) => `${d.data.labels.mechanics[k] ?? k} ${v}`).join(' · ')}</p>}
          <p><b>Versions seen:</b> {f.versions_seen}{f.latest_versions.length ? ` (latest ${f.latest_versions.join(', ')})` : ''}</p>
          {f.monetization && <p><b>Monetization:</b> {f.monetization.contains_ads ? 'contains ads · ' : ''}{f.monetization.has_iap ? 'in-app purchases' : 'no IAP'}{f.monetization.iap_range ? ` (${f.monetization.iap_range})` : ''}{f.monetization.top_iaps?.length ? ` · top: ${f.monetization.top_iaps.slice(0, 4).map((i: any) => `${i.name} ${i.price}`).join(', ')}` : ''}</p>}
          {f.estimate?.status === 'estimated' && <p><b>Est. in-app spend (30 d):</b> {f.estimate.revenue_display} · downloads {f.estimate.downloads_display}</p>}
          {Object.entries(f.tags).map(([s, t]: any) => <p key={s}><b>Game IQ {s}:</b> {t.join(', ')}</p>)}
          {Object.entries(f.reviews).map(([s, t]: any) => <p key={s}><b>Reviewed {s.replace('_', ' ')}:</b> {t.join(', ')}</p>)}
        </Card>
        <Card><h3 className="px-4 pt-4 font-semibold">Recent events</h3><EventTable events={f.events.slice(0, 10)} empty="No events collected for this game yet." /></Card>
      </div>
    </div>}
  </>;
}

export function LiveOps() {
  const { section = 'overview' } = useParams();
  const c = useControls();
  const { user } = useAuth(); const qc = useQueryClient();
  const scan = useMutation({ mutationFn: () => post('/liveops/scan?limit=40', {}), onSuccess: () => qc.invalidateQueries({ queryKey: ['liveops'] }) });
  const status = useQuery({ queryKey: ['liveops', 'status'], queryFn: () => api<any>('/liveops/status') });
  const noControls = section === 'deconstruction';
  return <div className="space-y-5">
    <PageHeader title={liveOpsViews[section] || 'Live Ops Intelligence'} subtitle="Events, offers, seasons and updates games run, as the App Store and Google Play publish them" />
    {!noControls && <Controls {...c} noScope={section === 'benchmark'} />}
    {section === 'overview' && <Overview c={c} />}
    {section === 'calendar' && <Calendar c={c} />}
    {section === 'events' && <EventList c={c} status="live" title="Live right now" cards />}
    {section === 'events' && <EventList c={c} status="upcoming" title="Announced, not started" />}
    {section === 'history' && <EventList c={c} status="all" title="Every event collected" />}
    {section === 'offers' && <Systems c={c} system="offers" />}
    {section === 'limited' && <><BreakdownView c={c} by="duration" title="How long events run" explain="Event length from the store’s start and end dates. Limited-time events here are those of 14 days or less." />
      <EventList c={c} status="current" title="Limited-time events live or upcoming (≤ 14 days)" extraParams={{ max_days: 14 }} /></>}
    {section === 'seasonal' && <><BreakdownView c={c} by="season" title="Events by season or holiday" explain="Events whose title or text names a season or holiday (Halloween, winter holidays, Ramadan & Eid, New Year…)." />
      <BreakdownView c={c} by="month" title="Events by start month" explain="When events started, across every game in scope." /></>}
    {section === 'battle-pass' && <Systems c={c} system="pass" />}
    {section === 'rewards' && <Systems c={c} system="rewards" />}
    {section === 'updates' && <Updates c={c} />}
    {section === 'mechanics' && <><BreakdownView c={c} by="mechanic" title="Event mechanics" explain="Rule tags from each event’s title and text: tournaments, raids and bosses, collections, login rewards, passes, collaborations, boosts, new content, PvP, co-op, sales, story. An event can have several." />
      <BreakdownView c={c} by="kind" title="Event types (as the store labels them)" explain="App Store: special event, major update, challenge, competition, live event, new season, premiere. Google Play: event, offer, major update, crossover." /></>}
    {section === 'deconstruction' && <Deconstruction />}
    {section === 'correlation' && <Correlation c={c} />}
    {section === 'benchmark' && <Benchmark c={c} />}
    {user?.role !== 'viewer' && section !== 'deconstruction' && <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
      <Button variant="ghost" disabled={scan.isPending} onClick={() => scan.mutate()}>{scan.isPending ? 'Checking store listings…' : 'Check 40 more games for events now'}</Button>
      {scan.data && <span role="status">Checked {(scan.data as any).scanned} listings, {(scan.data as any).new} new events.</span>}
      {scan.isError && <span role="alert" className="text-red-600">{scan.error.message}</span>}
      <span>{status.data ? `${status.data.events} events stored. ` : ''}The daily collection checks tracked games and today’s top charts.</span></div>}
  </div>;
}
