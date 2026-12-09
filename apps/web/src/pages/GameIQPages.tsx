import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, del, post } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { Badge, Button, Card, Input, Kpi, PageHeader, Select } from '@/components/ui';
import { BarList } from '@/components/AdCreativeCard';

const PUBLIC: Record<string, { title: string; subtitle: string }> = {
  genres: { title: 'Game Genres', subtitle: 'Store genres: how many collected games each has vs how much of the charts it holds' },
  subgenres: { title: 'Game Subgenres', subtitle: 'Game IQ mechanic tags inside one store genre' },
  features: { title: 'Game Features', subtitle: 'Features public listings claim (leaderboards, events, clans…) vs chart presence' },
  trending: { title: 'Trending Mechanics', subtitle: 'Daily chart share of mechanics, themes, features or genres across the stored chart history' },
  emerging: { title: 'Emerging Genres', subtitle: 'Where new games are launching and already charting' },
};
const REVIEW: Record<string, string> = { 'core-loops': 'core_loop', meta: 'meta', camera: 'camera', 'art-styles': 'art_style', progression: 'progression', 'product-models': 'product_model' };

type Ex = { id: number; name: string; icon_url?: string; release_date?: string };
type ShareRow = { name: string; collected_games: number; supply_share: number; chart_positions: number; chart_share: number; demand_supply_ratio: number | null;
  median_install_bracket: number | null; avg_rating: number | null; examples: Ex[]; top_phrases?: string[] };
type Meta = { store: string; country: string; chart_day: string | null; chart_positions: number; collected_games: number; definition: string; charts?: string };

const pct = (v: number | null | undefined, d = 1) => v == null ? '—' : `${(v * 100).toFixed(d)}%`;
const num = (v: number | null | undefined) => v == null ? '—' : v.toLocaleString();

function Examples({ ex }: { ex: Ex[] }) {
  if (!ex.length) return <span className="text-muted">—</span>;
  return <span className="flex flex-wrap gap-2">{ex.map(e => <Link key={e.id} to={`/apps/${e.id}`} className="flex items-center gap-1 underline-offset-2 hover:underline">
    {e.icon_url && <img src={e.icon_url} alt="" className="h-5 w-5 rounded" loading="lazy" referrerPolicy="no-referrer" />}<span className="max-w-40 truncate">{e.name}</span></Link>)}</span>;
}

function Controls({ store, setStore, country, setCountry, children }: { store: string; setStore: (s: string) => void; country: string; setCountry: (c: string) => void; children?: React.ReactNode }) {
  return <Card className="p-3"><div className="flex flex-wrap items-center gap-2">
    <Select aria-label="Store" value={store} onChange={e => setStore(e.target.value)}><option value="google_play">Google Play</option><option value="ios">App Store</option></Select>
    <Select aria-label="Chart country" value={country} onChange={e => setCountry(e.target.value)}><option value="pk">Pakistan charts</option><option value="us">United States charts</option></Select>
    {children}
  </div></Card>;
}

function MetaLine({ m }: { m?: Meta }) {
  if (!m) return null;
  return <Card className="p-4 text-sm text-muted space-y-1"><p>{m.definition}</p>
    <p>{m.collected_games.toLocaleString()} collected games · {m.chart_positions} chart positions on {m.chart_day ?? 'no chart day yet'} ({m.charts ?? 'Top Free + Top Grossing'}) · <Badge tone="green">Observed</Badge></p></Card>;
}

function ShareTable({ rows, label, phrases }: { rows: ShareRow[]; label: string; phrases?: boolean }) {
  const top = rows.filter(r => r.chart_positions > 0).slice(0, 12).map(r => ({ name: r.name, value: r.chart_positions }));
  return <>
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="p-5"><h2 className="mb-3 font-semibold">Chart positions by {label}</h2><BarList rows={top} empty="No chart positions for this view yet" /></Card>
      <Card className="p-5"><h2 className="mb-3 font-semibold">Most over-represented in charts</h2><p className="mb-3 text-xs text-muted">Chart share ÷ supply share, at least 2 chart positions.</p>
        <BarList rows={rows.filter(r => r.chart_positions >= 2 && r.demand_supply_ratio).sort((a, b) => (b.demand_supply_ratio ?? 0) - (a.demand_supply_ratio ?? 0)).slice(0, 10).map(r => ({ name: r.name, value: r.demand_supply_ratio ?? 0 }))} empty="Not enough chart positions yet" /></Card>
    </div>
    <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>{label}</th><th>Collected games</th><th>Supply share</th><th>Chart positions</th><th>Chart share</th><th>Chart ÷ supply</th><th>Median installs (charting)</th><th>Avg rating (charting)</th>{phrases && <th>Phrases matched</th>}<th>Charting examples</th></tr></thead>
      <tbody>{rows.map(r => <tr key={r.name}><td className="font-medium">{r.name}</td><td>{num(r.collected_games)}</td><td>{pct(r.supply_share)}</td><td>{num(r.chart_positions)}</td><td>{pct(r.chart_share)}</td>
        <td className={r.demand_supply_ratio != null && r.demand_supply_ratio > 1 ? 'text-emerald-700 font-medium' : ''}>{r.demand_supply_ratio ?? '—'}</td>
        <td>{r.median_install_bracket != null ? `${r.median_install_bracket.toLocaleString()}+` : '—'}</td><td>{r.avg_rating ?? '—'}</td>
        {phrases && <td className="text-xs text-muted">{r.top_phrases?.join(', ')}</td>}<td><Examples ex={r.examples} /></td></tr>)}</tbody></table>
      {!rows.length && <p className="p-6 text-muted">No games in this view yet.</p>}</Card>
  </>;
}

function Spark({ vals }: { vals: number[] }) {
  const max = Math.max(1, ...vals); const w = 120, h = 28;
  const pts = vals.map((v, i) => `${(i / Math.max(1, vals.length - 1)) * w},${h - (v / max) * h}`).join(' ');
  return <svg width={w} height={h} role="img" aria-label="Daily chart share"><polyline points={pts} fill="none" stroke="#0d9488" strokeWidth={2} /></svg>;
}

function PublicPage({ section }: { section: string }) {
  const [store, setStore] = useState('google_play'); const [country, setCountry] = useState('pk');
  const [genre, setGenre] = useState(''); const [scheme, setScheme] = useState(section === 'emerging' ? 'genre' : 'mechanic'); const [days, setDays] = useState('90');
  const params: Record<string, string> = { store, country };
  if (section === 'subgenres' && genre) params.genre = genre;
  if (section === 'trending' || section === 'emerging') params.scheme = scheme;
  if (section === 'emerging') params.days = days;
  const q = useQuery({ queryKey: ['gameiq-page', section, params], queryFn: () => api<any>(`/gameiq/${section}`, { params }) });
  const d = q.data;
  return <div className="space-y-5">
    <PageHeader title={PUBLIC[section].title} subtitle={PUBLIC[section].subtitle} />
    <Controls store={store} setStore={setStore} country={country} setCountry={setCountry}>
      {section === 'subgenres' && d?.genres && <Select aria-label="Store genre" value={d.genre} onChange={e => setGenre(e.target.value)}>{d.genres.map((g: string) => <option key={g}>{g}</option>)}</Select>}
      {section === 'trending' && <Select aria-label="Group by" value={scheme} onChange={e => setScheme(e.target.value)}><option value="mechanic">Mechanics</option><option value="theme">Themes</option><option value="feature">Features</option><option value="genre">Store genres</option></Select>}
      {section === 'emerging' && <><Select aria-label="Group by" value={scheme} onChange={e => setScheme(e.target.value)}><option value="genre">Store genres</option><option value="mechanic">Mechanics</option></Select>
        <Select aria-label="Launch window" value={days} onChange={e => setDays(e.target.value)}><option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="180">Last 180 days</option></Select></>}
    </Controls>
    {q.isLoading && <p>Loading…</p>}{q.isError && <Card className="p-5"><p role="alert">{q.error.message}</p></Card>}
    {d && ['genres', 'subgenres', 'features'].includes(section) && <>
      <MetaLine m={d.meta} />
      {section === 'features' && d.store_facts && <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label="Free games" value={num(d.store_facts.free)} hint="Collected, price 0" /><Kpi label="Paid games" value={num(d.store_facts.paid)} hint="Collected, price > 0" />
        <Kpi label="In-app purchases: yes" value={num(d.store_facts.iap_known_yes)} hint="Where the store reports it" /><Kpi label="In-app purchases: unknown" value={num(d.store_facts.iap_unknown)} hint="Store does not say (App Store public data)" /></div>}
      <ShareTable rows={d.data} label={section === 'genres' ? 'Genre' : section === 'subgenres' ? 'Subgenre (mechanic)' : 'Feature'} phrases={section === 'features'} />
    </>}
    {d && section === 'trending' && <>
      <Card className="p-4 text-sm text-muted">{d.meta.definition} {d.meta.days_of_history} days of stored chart history ({d.days[0]} → {d.days[d.days.length - 1]}). <Badge tone="green">Observed</Badge></Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="p-5"><h2 className="mb-3 font-semibold">Rising</h2><BarList rows={d.data.filter((r: any) => r.change_pts > 0).slice(0, 10).map((r: any) => ({ name: r.name, value: r.change_pts }))} empty="Nothing rising in this window" /></Card>
        <Card className="p-5"><h2 className="mb-3 font-semibold">Falling</h2><BarList rows={d.data.filter((r: any) => r.change_pts < 0).slice(-10).reverse().map((r: any) => ({ name: r.name, value: Math.abs(r.change_pts) }))} empty="Nothing falling in this window" /></Card>
      </div>
      <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Name</th><th>Daily share</th><th>Early share</th><th>Recent share</th><th>Change (pts)</th></tr></thead><tbody>
        {d.data.map((r: any) => <tr key={r.name}><td className="font-medium">{r.name}</td><td><Spark vals={r.series} /></td><td>{r.early_share}%</td><td>{r.recent_share}%</td>
          <td className={r.change_pts > 0 ? 'text-emerald-700' : r.change_pts < 0 ? 'text-red-700' : ''}>{r.change_pts > 0 ? '+' : ''}{r.change_pts}</td></tr>)}</tbody></table></Card>
    </>}
    {d && section === 'emerging' && <>
      <MetaLine m={d.meta} />
      <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>{scheme === 'genre' ? 'Genre' : 'Mechanic'}</th><th>New games in chart</th><th>Launches (last {days}d)</th><th>Launches (prior {days}d)</th><th>Launch growth</th><th>Newly launched games charting</th></tr></thead><tbody>
        {d.data.map((r: any) => <tr key={r.name}><td className="font-medium">{r.name}</td><td>{r.new_games_in_chart}</td><td>{r.launches_recent}</td><td>{r.launches_prior}</td>
          <td>{r.launch_growth_pct == null ? (r.launches_recent ? 'new' : '—') : `${r.launch_growth_pct > 0 ? '+' : ''}${r.launch_growth_pct}%`}</td><td><Examples ex={r.examples} /></td></tr>)}</tbody></table>
        {!d.data.length && <p className="p-6 text-muted">No launches with release dates in this window.</p>}</Card>
    </>}
  </div>;
}

type Dim = { key: string; label: string; multi: boolean; help: string; options: string[]; vision: boolean };
type QGame = { id: number; name: string; icon_url: string; store_url: string; genre: string; screenshots: string[]; description: string; charting: boolean; tags: string[];
  review: { values: string[]; source: string; note: string } | null };

function ReviewCard({ g, dim, models, onSaved }: { g: QGame; dim: Dim; models: string[]; onSaved: () => void }) {
  const { user } = useAuth();
  const [vals, setVals] = useState<string[]>(g.review?.values ?? []); const [source, setSource] = useState<'analyst' | 'ai_confirmed'>((g.review?.source as any) ?? 'analyst');
  const [model, setModel] = useState(models[0] ?? '');
  const save = useMutation({ mutationFn: () => api(`/gameiq/review/${g.id}`, { method: 'PUT', body: JSON.stringify({ dimension: dim.key, values: vals, source }) }), onSuccess: onSaved });
  const clear = useMutation({ mutationFn: () => del(`/gameiq/review/${g.id}?dimension=${dim.key}`), onSuccess: onSaved });
  const sug = useMutation({ mutationFn: () => post<any>(`/gameiq/review/${g.id}/suggest`, { dimension: dim.key, model }),
    onSuccess: r => { if (r.suggestion) { setVals([r.suggestion]); setSource('ai_confirmed'); } } });
  const toggle = (o: string) => { setSource('analyst'); setVals(dim.multi ? (vals.includes(o) ? vals.filter(v => v !== o) : [...vals, o]) : [o]); };
  const canEdit = user?.role !== 'viewer';
  return <Card className="space-y-3 p-4">
    <div className="flex items-center gap-3">{g.icon_url && <img src={g.icon_url} alt="" className="h-10 w-10 rounded-lg" referrerPolicy="no-referrer" />}
      <div className="min-w-0"><Link to={`/apps/${g.id}`} className="font-semibold hover:underline">{g.name}</Link><p className="text-xs text-muted">{g.genre}{g.charting && ' · in today\'s chart'}{g.tags.length ? ` · ${g.tags.join(', ')}` : ''}</p></div>
      {g.review && <Badge tone={g.review.source === 'ai_confirmed' ? 'blue' : 'green'} className="ml-auto">{g.review.source === 'ai_confirmed' ? 'AI suggested · confirmed' : 'Reviewed'}</Badge>}</div>
    {g.screenshots.length > 0 ? <div className="flex gap-2 overflow-x-auto pb-1">{[...new Set(g.screenshots)].map(s => <a key={s} href={s} target="_blank" rel="noreferrer"><img src={s} alt={`${g.name} screenshot`} loading="lazy" referrerPolicy="no-referrer" className="h-40 rounded border object-contain" /></a>)}</div>
      : <p className="text-xs text-muted">No screenshots stored. Open the <a className="underline" href={g.store_url} target="_blank" rel="noreferrer">store page</a>.</p>}
    {g.description && <details className="text-sm"><summary className="cursor-pointer text-muted">Store description</summary><p className="mt-1 whitespace-pre-wrap">{g.description}</p></details>}
    <div className="flex flex-wrap gap-2" role="group" aria-label={`${dim.label} options for ${g.name}`}>{dim.options.map(o => <button key={o} type="button" disabled={!canEdit} onClick={() => toggle(o)} aria-pressed={vals.includes(o)}
      className={'rounded-full border px-3 py-1 text-sm ' + (vals.includes(o) ? 'border-brand-600 bg-brand-600 text-white' : 'hover:bg-gray-50 dark:hover:bg-white/5')}>{o}</button>)}</div>
    {canEdit && <div className="flex flex-wrap items-center gap-2">
      <Button disabled={!vals.length || save.isPending} onClick={() => save.mutate()}>{g.review ? 'Update' : 'Save'}{source === 'ai_confirmed' ? ' (confirm AI suggestion)' : ''}</Button>
      {g.review && <Button variant="ghost" disabled={clear.isPending} onClick={() => clear.mutate()}>Remove review</Button>}
      {dim.vision && models.length > 0 && <><Select aria-label="Vision model" value={model} onChange={e => setModel(e.target.value)}>{models.map(m => <option key={m}>{m}</option>)}</Select>
        <Button variant="ghost" disabled={sug.isPending || !g.screenshots.length} onClick={() => sug.mutate()}>{sug.isPending ? 'Looking at screenshots…' : 'Suggest from screenshots'}</Button></>}
    </div>}
    {sug.data && <p role="status" className="text-xs text-muted">{sug.data.suggestion ? `Suggested “${sug.data.suggestion}” by ${sug.data.model} from ${sug.data.screenshots_used} screenshots. ` : ''}{sug.data.note}</p>}
    {[save, clear, sug].map((m, i) => m.isError && <p key={i} role="alert" className="text-sm text-red-700">{m.error.message}</p>)}
  </Card>;
}

function ReviewPage({ dimKey }: { dimKey: string }) {
  const qc = useQueryClient();
  const [store, setStore] = useState('google_play'); const [country, setCountry] = useState('pk');
  const [show, setShow] = useState('unreviewed'); const [search, setSearch] = useState(''); const [term, setTerm] = useState('');
  const dims = useQuery({ queryKey: ['gameiq-dims'], queryFn: () => api<{ dimensions: Dim[] }>('/gameiq/review/dimensions') });
  const dim = dims.data?.dimensions.find(d => d.key === dimKey);
  const sum = useQuery({ queryKey: ['gameiq-review-summary', dimKey, store, country], queryFn: () => api<any>('/gameiq/review/summary', { params: { dimension: dimKey, store, country } }) });
  const queue = useQuery({ queryKey: ['gameiq-review-queue', dimKey, store, country, show, term], queryFn: () => api<{ data: QGame[]; meta: any }>('/gameiq/review/queue', { params: { dimension: dimKey, store, country, show, q: term, limit: 12 } }) });
  const vm = useQuery({ queryKey: ['gameiq-vision-models'], enabled: !!dim?.vision, queryFn: () => api<{ available: boolean; models: string[]; message: string }>('/gameiq/review/vision-models') });
  const refresh = () => { qc.invalidateQueries({ queryKey: ['gameiq-review-summary'] }); qc.invalidateQueries({ queryKey: ['gameiq-review-queue'] }); };
  if (!dim) return <p>Loading…</p>;
  const s = sum.data; const cov = s?.coverage;
  return <div className="space-y-5">
    <PageHeader title={dim.label} subtitle={`${dim.help} Filled by your team's reviews — listing text cannot reveal this.`} />
    <Controls store={store} setStore={setStore} country={country} setCountry={setCountry} />
    {cov && <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <Kpi label="Games reviewed" value={num(cov.reviewed_games)} hint={`${cov.by_source.ai_confirmed ?? 0} from confirmed AI suggestions`} />
      <Kpi label="Charting games reviewed" value={`${cov.charting_reviewed} / ${cov.charting_games}`} hint="In today's Top Free + Top Grossing" />
      <Kpi label="Chart positions covered" value={cov.chart_positions ? pct(cov.chart_positions_reviewed / cov.chart_positions, 0) : '—'} hint={`${cov.chart_positions_reviewed} of ${cov.chart_positions}`} />
      <Kpi label="Chart day" value={s.meta.chart_day ?? '—'} hint={store === 'ios' ? 'App Store' : 'Google Play'} />
    </div>}
    {s && <Card className="space-y-3 p-5"><h2 className="font-semibold">Distribution</h2><p className="text-sm text-muted">{s.meta.definition}</p>
      {cov.reviewed_games === 0 ? <p className="text-muted">No games reviewed yet. Start with the queue below — charting games come first.</p> :
        <table className="data-table"><thead><tr><th>{dim.label}</th><th>Reviewed games</th><th>Share of reviewed</th><th>Charting games</th><th>Share of reviewed chart positions</th><th>Examples</th></tr></thead>
          <tbody>{s.data.map((r: any) => <tr key={r.value}><td className="font-medium">{r.value}</td><td>{r.reviewed_games}</td><td>{pct(r.share_of_reviewed)}</td><td>{r.charting_games}</td><td>{pct(r.share_of_reviewed_chart_positions)}</td><td><Examples ex={r.examples} /></td></tr>)}</tbody></table>}
    </Card>}
    <Card className="p-3"><div className="flex flex-wrap items-center gap-2">
      <h2 className="mr-2 font-semibold">Review queue</h2>
      <Select aria-label="Show" value={show} onChange={e => setShow(e.target.value)}><option value="unreviewed">Not reviewed yet</option><option value="reviewed">Reviewed</option><option value="all">All games</option></Select>
      <form className="flex gap-2" onSubmit={e => { e.preventDefault(); setTerm(search.trim()); }}><Input aria-label="Find a game" placeholder="Find a game" value={search} onChange={e => setSearch(e.target.value)} /><Button type="submit" variant="ghost">Search</Button></form>
      {queue.data && <span className="ml-auto text-sm text-muted">{queue.data.meta.remaining.toLocaleString()} games in this list</span>}
    </div>
      {dim.vision && vm.data && <p className="mt-2 text-xs text-muted">{vm.data.models.length ? `Optional: a local vision model (${vm.data.models.join(', ')}) can suggest a value from screenshots; you confirm before it is saved.` : vm.data.message}</p>}
    </Card>
    {queue.isLoading && <p>Loading games…</p>}{queue.isError && <p role="alert">{queue.error.message}</p>}
    <div className="grid gap-4 xl:grid-cols-2">{queue.data?.data.map(g => <ReviewCard key={`${g.id}-${dim.key}-${g.review?.values.join('|') ?? ''}`} g={g} dim={dim} models={vm.data?.models ?? []} onSaved={refresh} />)}</div>
    {queue.data && !queue.data.data.length && <Card className="p-6 text-center text-muted">Nothing left in this list.</Card>}
  </div>;
}

export function GameIQPages() {
  const { section = '' } = useParams();
  if (REVIEW[section]) return <ReviewPage key={section} dimKey={REVIEW[section]} />;
  if (PUBLIC[section]) return <PublicPage key={section} section={section} />;
  return <Card className="p-6">Unknown Game IQ page. <Link className="underline" to="/game-iq">Open Game IQ</Link></Card>;
}
