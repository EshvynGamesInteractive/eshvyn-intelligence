import { useEffect, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, del, post } from '@/lib/api';
import { Badge, Button, Card, Input, Kpi, PageHeader, Select } from '@/components/ui';
import { BarList } from '@/components/AdCreativeCard';
import { Chart } from './Usage';

export const pcViews: Record<string, string> = {
  playstation: 'PlayStation Intelligence', xbox: 'Xbox Intelligence', 'console-explorer': 'Console Game Explorer',
  sales: 'Game Sales Estimates', revenue: 'Premium Revenue Estimates', wishlists: 'Estimated Wishlists', 'wishlist-growth': 'Wishlist Growth',
  'wishlist-conversion': 'Wishlist Conversion', followers: 'Followers', playtime: 'Average Playtime', developers: 'Developer Rankings',
  publishers: 'Publisher Rankings (PC)', genres: 'Genre Trends', market: 'Market Analytics',
};
const STORE_CHARTS: Record<string, Record<string, string>> = {
  steam: { most_played: 'Most played (daily peak players)', top_sellers: 'Top sellers (weekly, by revenue)' },
  xbox: { most_popular: 'Most popular', most_wishlisted: 'Most wishlisted' },
  playstation: { best_selling: 'Best selling (last 30 days)', most_downloaded: 'Most downloaded (last 30 days)' },
};
const STORE_NAMES: Record<string, string> = { steam: 'Steam', xbox: 'Xbox', playstation: 'PlayStation' };
const PLATFORM: Record<string, string> = { XboxSeriesX: 'Series X|S', XboxOne: 'Xbox One', PC: 'PC', Handheld: 'Handheld', XCloud: 'Cloud' };
const COLORS = ['#0d9488', '#6366f1', '#f59e0b', '#ec4899', '#0ea5e9', '#ef4444', '#8b5cf6', '#10b981'];

const num = (v: any, d = 0) => v == null ? '—' : Number(v).toLocaleString(undefined, { maximumFractionDigits: d });
const compact = (v: any) => v == null ? '—' : Number(v).toLocaleString(undefined, { notation: 'compact', maximumFractionDigits: 1 });
const usd = (v: any, d = 2) => v == null ? '—' : (v === 0 ? 'Free' : `$${Number(v).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d })}`);
const money = (v: any) => v == null ? '—' : `$${compact(v)}`;

function useParam(key: string, dflt: string): [string, (v: string) => void] {
  const [params, setParams] = useSearchParams();
  const v = params.get(key) || dflt;
  return [v, (x: string) => { const p = new URLSearchParams(params); p.set(key, x); setParams(p, { replace: true }); }];
}

function CollectBar() {
  const qc = useQueryClient();
  const st = useQuery({ queryKey: ['pc', 'status'], queryFn: () => api<any>('/pc/status') });
  const run = useMutation({ mutationFn: () => post<any>('/pc/collect'), onSuccess: () => qc.invalidateQueries({ queryKey: ['pc'] }) });
  const charts: any[] = st.data?.charts ?? [];
  const last = charts.map(c => c.last).sort().pop();
  const days = Math.max(0, ...charts.map(c => c.days));
  return <Card className="flex flex-wrap items-center gap-3 p-3 text-sm">
    <Badge tone="green">Observed</Badge>
    <span className="text-muted">{charts.length ? `${charts.length} store charts · last captured ${last} · ${days} day${days === 1 ? '' : 's'} of history · ${num(st.data?.console_products)} console games · ${num(st.data?.steam_games)} Steam games with details`
      : 'No store charts collected yet.'}</span>
    <Button className="ml-auto" variant="secondary" disabled={run.isPending} onClick={() => run.mutate()}>{run.isPending ? 'Collecting (about a minute)…' : 'Collect today’s charts'}</Button>
    {run.data && <span className="w-full text-xs text-muted">Saved {run.data.rows} chart rows, details for {run.data.steam_enriched} Steam games{run.data.errors?.length ? ` · ${run.data.errors.length} failed: ${run.data.errors.join('; ')}` : ''}.</span>}
    {run.isError && <span role="alert" className="w-full text-red-600">{run.error.message}</span>}
  </Card>;
}

function Cover({ src, name }: { src?: string; name: string }) {
  return src ? <img src={src} alt="" loading="lazy" className="h-9 w-9 shrink-0 rounded object-cover" /> : <div className="h-9 w-9 shrink-0 rounded bg-gray-100 dark:bg-white/10" aria-hidden title={name} />;
}

function Change({ v, isNew }: { v: number | null; isNew?: boolean }) {
  if (isNew) return <Badge tone="blue">new</Badge>;
  if (v == null) return <span className="text-muted">—</span>;
  if (v === 0) return <span className="text-muted">=</span>;
  return <span className={v > 0 ? 'text-green-600' : 'text-red-600'}>{v > 0 ? '▲' : '▼'} {Math.abs(v)}</span>;
}

// ---------------------------------------------------------------- store charts (PlayStation, Xbox)
function StoreCharts({ store }: { store: 'playstation' | 'xbox' }) {
  const [chart, setChart] = useParam('chart', Object.keys(STORE_CHARTS[store])[0]);
  const [q, setQ] = useState('');
  const d = useQuery({ queryKey: ['pc', 'charts', store, chart], queryFn: () => api<any>('/pc/charts', { params: { store, chart } }) });
  const rows: any[] = (d.data?.rows ?? []).filter((r: any) => !q || r.name.toLowerCase().includes(q.toLowerCase()));
  const all: any[] = d.data?.rows ?? [];
  const isXbox = store === 'xbox';
  const rated = all.filter(r => r.rating);
  const priced = all.filter(r => r.price != null);
  return <>
    <Card className="flex flex-wrap items-center gap-2 p-3">
      <Select aria-label="Chart" value={chart} onChange={e => setChart(e.target.value)}>{Object.entries(STORE_CHARTS[store]).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>
      <Input aria-label="Filter games" placeholder="Filter by name" value={q} onChange={e => setQ(e.target.value)} className="w-56" />
      {d.data?.day && <span className="ml-auto text-xs text-muted">US store · captured {d.data.day}{d.data.compared_to ? ` · movement vs ${d.data.compared_to}` : ' · movement shows from the second day'}</span>}
    </Card>
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <Kpi label="Games on chart" value={num(all.length)} hint={STORE_CHARTS[store][chart]} provenance="observed" />
      <Kpi label="New since last capture" value={d.data?.compared_to ? num(all.filter(r => r.new).length) : '—'} hint={d.data?.compared_to ? 'Entered the chart' : 'Needs two days of captures'} />
      {isXbox ? <>
        <Kpi label="Average rating" value={rated.length ? (rated.reduce((s, r) => s + r.rating, 0) / rated.length).toFixed(2) : '—'} hint={`${rated.length} rated games · 5-star scale`} />
        <Kpi label="Free to play" value={priced.length ? `${Math.round(100 * priced.filter(r => r.price === 0).length / priced.length)}%` : '—'} hint={`${priced.filter(r => r.discount_pct).length} on sale now`} />
      </> : <>
        <Kpi label="Biggest climber" value={all.filter(r => r.change > 0).sort((a, b) => b.change - a.change)[0]?.name ?? '—'} hint="vs previous capture" />
        <Kpi label="Days collected" value={num(d.data?.days_collected)} hint="Daily snapshots build the trend" />
      </>}
    </div>
    {isXbox && <div className="grid gap-4 lg:grid-cols-2">
      <Card className="p-5"><h2 className="mb-3 font-semibold">Genres on this chart</h2><BarList rows={d.data?.genres ?? []} /></Card>
      <Card className="p-5"><h2 className="mb-3 font-semibold">Publishers on this chart</h2><BarList rows={d.data?.publishers ?? []} /></Card>
    </div>}
    <Card className="overflow-x-auto">
      {d.isLoading ? <p className="p-6 text-sm text-muted">Loading…</p> : !all.length ? <p className="p-6 text-sm text-muted">{d.data?.meta?.note}</p> :
        <table className="data-table"><thead><tr><th>#</th><th>Change</th><th>Game</th>{isXbox && <><th>Publisher</th><th>Genre</th><th>Platforms</th><th>Rating</th><th>Price</th></>}</tr></thead><tbody>
          {rows.map(r => <tr key={r.product_id}>
            <td className="tabular-nums">{r.rank}</td><td><Change v={r.change} isNew={r.new} /></td>
            <td><a href={r.url} target="_blank" rel="noreferrer" className="flex items-center gap-2 hover:underline"><Cover src={r.image_url} name={r.name} /><span className="max-w-[260px] truncate">{r.name}</span></a></td>
            {isXbox && <><td className="max-w-[160px] truncate">{r.publishers?.[0] ?? '—'}</td><td>{r.genres?.[0] ?? '—'}</td>
              <td className="text-xs">{(r.platforms ?? []).map((p: string) => PLATFORM[p] ?? p).join(', ') || '—'}</td>
              <td className="tabular-nums">{r.rating ? `${r.rating.toFixed(1)} (${compact(r.rating_count)})` : '—'}</td>
              <td className="tabular-nums">{usd(r.price)}{r.discount_pct ? <Badge tone="amber" className="ml-1">-{r.discount_pct}%</Badge> : null}</td></>}
          </tr>)}</tbody></table>}
    </Card>
    <p className="text-xs text-muted">{store === 'playstation' ? 'PlayStation’s public store list gives each game’s name, art and rank only; it publishes no sales or download numbers, so only ranks are shown. ' : 'Xbox shows the order, ratings and prices but not player or wishlist counts. '}{d.data?.meta?.note}</p>
  </>;
}

// ---------------------------------------------------------------- console explorer
function ConsoleExplorer() {
  const [store, setStore] = useParam('store', 'all'); const [q, setQ] = useState(''); const [genre, setGenre] = useParam('genre', '');
  const [platform, setPlatform] = useParam('platform', ''); const [price, setPrice] = useParam('price', 'any'); const [sort, setSort] = useParam('sort', 'rating_count');
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [store, q, genre, platform, price, sort]);
  const d = useQuery({ queryKey: ['pc', 'explorer', store, q, genre, platform, price, sort, page], queryFn: () => api<any>('/pc/explorer', { params: { store, q, genre, platform, price, sort, page, page_size: 50 } }) });
  const total = d.data?.total ?? 0;
  return <>
    <Card className="flex flex-wrap items-center gap-2 p-3">
      <Input aria-label="Search games" placeholder="Search name, publisher, developer" value={q} onChange={e => setQ(e.target.value)} className="w-64" />
      <Select aria-label="Store" value={store} onChange={e => setStore(e.target.value)}><option value="all">Xbox + PlayStation</option><option value="xbox">Xbox</option><option value="playstation">PlayStation</option></Select>
      <Select aria-label="Genre" value={genre} onChange={e => setGenre(e.target.value)}><option value="">All genres</option>{(d.data?.facets?.genres ?? []).map((g: string) => <option key={g}>{g}</option>)}</Select>
      <Select aria-label="Platform" value={platform} onChange={e => setPlatform(e.target.value)}><option value="">All platforms</option>{(d.data?.facets?.platforms ?? []).map((p: string) => <option key={p} value={p}>{PLATFORM[p] ?? p}</option>)}</Select>
      <Select aria-label="Price" value={price} onChange={e => setPrice(e.target.value)}><option value="any">Any price</option><option value="free">Free</option><option value="paid">Paid</option><option value="sale">On sale</option></Select>
      <Select aria-label="Sort" value={sort} onChange={e => setSort(e.target.value)}><option value="rating_count">Most ratings</option><option value="rating">Highest rated</option><option value="newest">Newest</option><option value="price">Price: low–high</option><option value="name">Name</option></Select>
      <span className="ml-auto text-xs text-muted">{num(total)} games</span>
    </Card>
    <Card className="overflow-x-auto">
      {!d.data?.rows?.length ? <p className="p-6 text-sm text-muted">{d.isLoading ? 'Loading…' : 'No games match. Collect today’s charts to fill the catalog.'}</p> :
        <table className="data-table"><thead><tr><th>Game</th><th>Store</th><th>Publisher</th><th>Genres</th><th>Platforms</th><th>Released</th><th>Rating</th><th>Price</th><th>Chart ranks today</th></tr></thead><tbody>
          {d.data.rows.map((r: any) => <tr key={r.store + r.product_id}>
            <td><a href={r.url} target="_blank" rel="noreferrer" className="flex items-center gap-2 hover:underline"><Cover src={r.image_url} name={r.name} /><span className="max-w-[240px] truncate">{r.name}</span></a></td>
            <td><Badge tone={r.store === 'xbox' ? 'green' : 'blue'}>{STORE_NAMES[r.store]}</Badge></td>
            <td className="max-w-[150px] truncate">{r.publishers[0] ?? '—'}</td><td className="text-xs">{r.genres.slice(0, 2).join(', ') || '—'}</td>
            <td className="text-xs">{r.platforms.map((p: string) => PLATFORM[p] ?? p).join(', ') || '—'}</td><td className="text-xs">{r.release_date || '—'}</td>
            <td className="tabular-nums">{r.rating ? `${r.rating.toFixed(1)} (${compact(r.rating_count)})` : '—'}</td>
            <td className="tabular-nums">{usd(r.price)}{r.discount_pct ? <Badge tone="amber" className="ml-1">-{r.discount_pct}%</Badge> : null}</td>
            <td className="text-xs">{Object.entries(r.ranks).map(([c, k]) => `${STORE_CHARTS[r.store][c]?.split(' (')[0]} #${k}`).join(' · ') || '—'}</td>
          </tr>)}</tbody></table>}
    </Card>
    {total > 50 && <div className="flex items-center gap-2"><Button variant="ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
      <span className="text-sm text-muted">Page {page} of {Math.ceil(total / 50)}</span><Button variant="ghost" disabled={page * 50 >= total} onClick={() => setPage(page + 1)}>Next</Button></div>}
    <p className="text-xs text-muted">{d.data?.meta?.note}</p>
  </>;
}

// ---------------------------------------------------------------- estimates
function Estimates({ revenue }: { revenue: boolean }) {
  const [scope, setScope] = useParam('scope', 'charts'); const [sort, setSort] = useParam('sort', revenue ? 'revenue' : 'units');
  const d = useQuery({ queryKey: ['pc', 'estimates', scope, sort], queryFn: () => api<any>('/pc/estimates', { params: { scope, sort } }) });
  const s = d.data?.summary; const rows: any[] = d.data?.rows ?? [];
  return <>
    <Card className="flex flex-wrap items-center gap-2 p-3">
      <Select aria-label="Games" value={scope} onChange={e => setScope(e.target.value)}><option value="charts">Games on today’s Steam charts</option><option value="tracked">Your tracked Steam games</option><option value="all">Every Steam game collected</option></Select>
      <Select aria-label="Sort" value={sort} onChange={e => setSort(e.target.value)}><option value="units">Most units</option><option value="revenue">Most revenue</option><option value="reviews">Most reviews</option><option value="price">Highest price</option></Select>
      <span className="ml-auto"><Badge tone="amber">Estimated</Badge></span>
    </Card>
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <Kpi label="Games estimated" value={num(s?.estimated)} hint={`${num(s?.free_to_play)} free-to-play left out · ${num(s?.no_reviews)} without reviews`} provenance="estimated" />
      {revenue ? <Kpi label="Lifetime gross (mid)" value={money(s?.gross_mid)} hint="Sum over these games, before Steam's cut" provenance="estimated" />
        : <Kpi label="Lifetime units (mid)" value={compact(s?.units_mid)} hint="Sum over these games" provenance="estimated" />}
      <Kpi label="Units per review" value={d.data ? `${d.data.method.units_per_review.low}–${d.data.method.units_per_review.high}` : '—'} hint={`Mid ${d.data?.method.units_per_review.mid ?? '—'}`} />
      <Kpi label="Average price used" value="60% of today’s price" hint="Discounts, regional prices, refunds" />
    </div>
    <Card className="overflow-x-auto">
      {!rows.length ? <p className="p-6 text-sm text-muted">{d.isLoading ? 'Loading…' : 'No Steam games in this scope yet. Collect today’s charts, or track games on the Steam Intelligence page.'}</p> :
        <table className="data-table"><thead><tr><th>Game</th><th>Price</th><th>Reviews</th>
          {revenue ? <><th>Gross low</th><th>Gross mid</th><th>Gross high</th><th>Net mid (after 30%)</th></> : <><th>Units low</th><th>Units mid</th><th>Units high</th></>}<th>Your Steamworks actuals</th></tr></thead><tbody>
          {rows.map(r => { const e = r.estimate; return <tr key={r.steam_id}>
            <td><a href={r.url} target="_blank" rel="noreferrer" className="flex items-center gap-2 hover:underline"><img src={r.image_url} alt="" className="h-7 w-14 rounded object-cover" loading="lazy" /><span className="max-w-[220px] truncate">{r.name}</span>{r.tracked_kind === 'own' && <Badge tone="teal">Your game</Badge>}</a></td>
            <td className="tabular-nums">{r.is_free ? 'Free' : usd(r.price)}</td><td className="tabular-nums">{num(r.reviews)}</td>
            {!e ? <td colSpan={revenue ? 4 : 3} className="text-xs text-muted">{r.is_free ? 'Free to play: not estimated' : 'No review count yet'}</td>
              : revenue ? (e.gross_mid == null ? <td colSpan={4} className="text-xs text-muted">No price: units only (see Game Sales Estimates)</td>
                : <><td className="tabular-nums">{money(e.gross_low)}</td><td className="tabular-nums font-medium">{money(e.gross_mid)}</td><td className="tabular-nums">{money(e.gross_high)}</td><td className="tabular-nums">{money(e.net_mid)}</td></>)
              : <><td className="tabular-nums">{compact(e.units_low)}</td><td className="tabular-nums font-medium">{compact(e.units_mid)}</td><td className="tabular-nums">{compact(e.units_high)}</td></>}
            <td className="text-xs">{r.actual ? <Badge tone="teal">{revenue ? `${money(r.actual.gross_usd)} gross · ${money(r.actual.net_usd)} net` : `${num(r.actual.units)} units`}</Badge> : '—'}</td>
          </tr>; })}</tbody></table>}
    </Card>
    {d.data && <Card className="p-4 text-sm"><h2 className="mb-2 font-semibold">How these estimates are made</h2>
      <ul className="list-disc space-y-1 pl-5 text-muted">{d.data.method.explain.map((x: string) => <li key={x}>{x}</li>)}</ul>
      <p className="mt-2 text-xs text-muted">Review counts and prices are observed from the Steam store. The band is wide on purpose; treat it as an order of magnitude, not a sales figure. Console sales are not estimated: PlayStation and Xbox publish no review counts to base them on.</p></Card>}
  </>;
}

// ---------------------------------------------------------------- Steamworks (first party)
function SteamworksImport({ game, onDone }: { game: any; onDone: () => void }) {
  const qc = useQueryClient();
  const tpl = useQuery({ queryKey: ['pc', 'sw-template'], queryFn: () => api<any>('/pc/steamworks/template') });
  const [open, setOpen] = useState(!game.rows); const [csv, setCsv] = useState(''); const [result, setResult] = useState<any>(null); const [confirm, setConfirm] = useState(false);
  const run = useMutation({ mutationFn: (preview: boolean) => post<any>(`/pc/steamworks/${game.id}/import`, { csv, preview }),
    onSuccess: r => { setResult(r); if (!r.preview) { setCsv(''); qc.invalidateQueries({ queryKey: ['pc'] }); onDone(); } } });
  const clear = useMutation({ mutationFn: () => del(`/pc/steamworks/${game.id}/data`), onSuccess: () => { setConfirm(false); setResult(null); qc.invalidateQueries({ queryKey: ['pc'] }); } });
  return <Card className="space-y-3 p-4">
    <div className="flex flex-wrap items-center gap-2"><Button variant={open ? 'ghost' : 'secondary'} onClick={() => setOpen(!open)}>{open ? 'Hide import' : '⬆ Import Steamworks data'}</Button>
      <span className="text-sm text-muted">{game.rows ? `${game.rows} days imported · ${game.from} → ${game.to}` : 'Nothing imported for this game yet.'}</span></div>
    {open && <div className="grid gap-5 lg:grid-cols-2">
      <div className="space-y-2 text-sm"><h3 className="font-semibold">Where to get the CSV</h3>
        <ul className="list-disc space-y-1 pl-5 text-muted">{(tpl.data?.notes ?? []).map((x: string) => <li key={x}>{x}</li>)}</ul>
        {tpl.data && <pre className="overflow-x-auto rounded bg-gray-50 p-2 text-xs dark:bg-white/5">{tpl.data.csv}</pre>}</div>
      <div className="space-y-2">
        <input aria-label="Choose Steamworks CSV" type="file" accept=".csv,text/csv" onChange={async e => { const f = e.target.files?.[0]; if (f) { if (f.size > 5_000_000) { setResult({ error: 'File is larger than 5 MB' }); return; } setCsv(await f.text()); setResult(null); } }} />
        <textarea aria-label="Steamworks CSV" rows={6} className="w-full rounded border bg-panel p-2 font-mono text-xs" placeholder={tpl.data?.csv} value={csv} onChange={e => { setCsv(e.target.value); setResult(null); }} />
        <div className="flex flex-wrap gap-2">
          <Button disabled={!csv.trim() || run.isPending} onClick={() => run.mutate(true)}>Preview</Button>
          {result?.preview && <Button disabled={run.isPending} onClick={() => run.mutate(false)}>Import {result.rows} days</Button>}
          {game.rows > 0 && (confirm ? <><Button variant="ghost" disabled={clear.isPending} onClick={() => clear.mutate()}>Confirm: delete all imported Steamworks data for {game.name}</Button><Button variant="ghost" onClick={() => setConfirm(false)}>Cancel</Button></>
            : <Button variant="ghost" onClick={() => setConfirm(true)}>Clear imported data</Button>)}
        </div>
        {run.isError && <p role="alert" className="text-sm text-red-600">{run.error.message}</p>}
        {result?.error && <p role="alert" className="text-sm text-red-600">{result.error}</p>}
        {result?.preview && <p className="text-sm">{result.rows} days, {result.from} → {result.to}. Columns found: {result.columns.join(', ')}.</p>}
        {result && !result.preview && !result.error && <p className="text-sm text-green-700">Imported: {result.new} new days, {result.updated} updated.</p>}
      </div></div>}
  </Card>;
}

const SW_VIEWS: Record<string, { label: string; keys: { key: string; label: string; color: string }[]; unit?: string; explain: string }> = {
  wishlists: { label: 'Wishlists', keys: [{ key: 'wishlist_running', label: 'Net wishlists since first imported day', color: '#0d9488' }, { key: 'wishlist_balance', label: 'Outstanding wishlists (reported)', color: '#6366f1' }],
    explain: 'Outstanding wishlists = adds − deletes − purchases − gifts, added up from the first day you imported. Import from the day wishlists opened to match Steamworks’ own balance, or include a Balance column.' },
  'wishlist-growth': { label: 'Wishlist growth', keys: [{ key: 'wishlist_adds', label: 'Adds', color: '#0d9488' }, { key: 'wishlist_deletes', label: 'Deletes', color: '#ef4444' }, { key: 'wishlist_net', label: 'Net change', color: '#6366f1' }],
    explain: 'Daily wishlist adds and deletes from your Steamworks wishlist report, and the net change after purchases and gifts.' },
  'wishlist-conversion': { label: 'Wishlist conversion', unit: '%', keys: [{ key: 'conversion_pct', label: 'Purchases ÷ adds', color: '#f59e0b' }],
    explain: 'Purchases and activations from wishlists divided by wishlist adds on the same day. Steamworks counts a wishlisted game bought as a purchase, whenever it was wishlisted, so daily values can exceed 100% during sales.' },
  followers: { label: 'Followers', keys: [{ key: 'followers', label: 'Followers', color: '#0d9488' }],
    explain: 'Community followers as you recorded them from Steamworks. Steam does not publish follower counts through an official public API, so competitors’ followers are not shown.' },
  playtime: { label: 'Playtime', unit: 'min', keys: [{ key: 'median_playtime_min', label: 'Median minutes played', color: '#0d9488' }, { key: 'avg_playtime_min', label: 'Average minutes played', color: '#6366f1' }],
    explain: 'Lifetime median and average playtime from your Steamworks reports. Steam publishes no playtime for other developers’ games through official endpoints.' },
};

function Steamworks({ view }: { view: string }) {
  const games = useQuery({ queryKey: ['pc', 'sw-games'], queryFn: () => api<{ data: any[] }>('/pc/steamworks/games') });
  const [gid, setGid] = useParam('game', '');
  const list = games.data?.data ?? [];
  const game = list.find(g => String(g.id) === gid) ?? list[0];
  const m = useQuery({ queryKey: ['pc', 'sw-metrics', game?.id], enabled: !!game, queryFn: () => api<any>(`/pc/steamworks/${game.id}/metrics`) });
  const s = m.data?.summary; const v = SW_VIEWS[view];
  if (games.isLoading) return <Card className="p-6 text-sm text-muted">Loading…</Card>;
  if (!list.length) return <><Card className="space-y-2 p-6 text-sm"><p className="font-medium">No Steam games of yours yet.</p>
    <p className="text-muted">Find your game on <a className="underline" href="/steam">Steam Intelligence</a> and track it as “Your game”, then come back to import your Steamworks wishlist, sales, follower and playtime reports. These numbers are private to each developer, so Eshvyn shows them for your own games only.</p></Card>
    {view.startsWith('wishlist') && <WishlistRanks />}</>;
  return <>
    <Card className="flex flex-wrap items-center gap-2 p-3">
      <Select aria-label="Steam game" value={String(game.id)} onChange={e => setGid(e.target.value)}>{list.map(g => <option key={g.id} value={g.id}>{g.name}{g.kind === 'own' ? ' (your game)' : g.kind ? ' (competitor)' : ''}</option>)}</Select>
      <span className="ml-auto"><Badge tone="teal">Your data</Badge></span>
    </Card>
    <SteamworksImport key={game.id} game={game} onDone={() => games.refetch()} />
    {s && s.days > 0 && <>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {view === 'wishlists' && <><Kpi label="Outstanding wishlists" value={num(s.wishlist_balance ?? s.wishlist_net)} hint={s.wishlist_balance != null ? 'As reported' : `Net since ${s.from}`} provenance="first_party" />
          <Kpi label="Wishlist adds" value={num(s.wishlist_adds)} hint={`${s.from} → ${s.to}`} /><Kpi label="Deletes" value={num(s.wishlist_deletes)} /><Kpi label="Purchased from wishlist" value={num(s.wishlist_purchases)} hint={`${num(s.wishlist_gifts)} gifted`} /></>}
        {view === 'wishlist-growth' && <><Kpi label="Net wishlist change" value={num(s.wishlist_net)} hint={`${s.days} days`} provenance="first_party" />
          <Kpi label="Adds per day" value={s.wishlist_adds != null ? num(s.wishlist_adds / s.days, 1) : '—'} /><Kpi label="Deletes per day" value={s.wishlist_deletes != null ? num(s.wishlist_deletes / s.days, 1) : '—'} />
          <Kpi label="Delete rate" value={s.wishlist_adds ? `${num(100 * (s.wishlist_deletes ?? 0) / s.wishlist_adds, 1)}%` : '—'} hint="Deletes ÷ adds" /></>}
        {view === 'wishlist-conversion' && <><Kpi label="Conversion" value={s.conversion_pct != null ? `${s.conversion_pct}%` : '—'} hint="Purchases ÷ adds over the range" provenance="first_party" />
          <Kpi label="Purchases from wishlist" value={num(s.wishlist_purchases)} /><Kpi label="Units sold (all)" value={num(s.units_sold)} hint="From the sales report, if imported" />
          <Kpi label="Wishlist share of units" value={s.units_sold && s.wishlist_purchases != null ? `${num(100 * s.wishlist_purchases / s.units_sold, 1)}%` : '—'} /></>}
        {view === 'followers' && <><Kpi label="Followers" value={num(s.followers)} hint={`Latest value, ${s.to}`} provenance="first_party" />
          <Kpi label="Change" value={s.followers_change != null ? (s.followers_change >= 0 ? '+' : '') + num(s.followers_change) : '—'} hint={`Since ${s.from}`} />
          <Kpi label="Wishlists per follower" value={s.followers && (s.wishlist_balance ?? s.wishlist_net) ? num((s.wishlist_balance ?? s.wishlist_net) / s.followers, 1) : '—'} hint="Often cited around 7–15" /><Kpi label="Days" value={num(s.days)} /></>}
        {view === 'playtime' && <><Kpi label="Median playtime" value={s.median_playtime_min != null ? `${num(s.median_playtime_min, 0)} min` : '—'} hint="Median of the imported days" provenance="first_party" />
          <Kpi label="Average playtime" value={s.avg_playtime_min != null ? `${num(s.avg_playtime_min, 0)} min` : '—'} hint="Latest value" />
          <Kpi label="Over 2 hours?" value={s.median_playtime_min != null ? (s.median_playtime_min > 120 ? 'Yes' : 'No') : '—'} hint="Steam's refund window is 2 hours played" /><Kpi label="Days" value={num(s.days)} /></>}
      </div>
      <Card className="p-5"><p className="mb-3 text-sm text-muted">{v.explain}</p><Chart data={m.data.series} unit={v.unit} keys={v.keys} /></Card>
    </>}
    {view.startsWith('wishlist') && <WishlistRanks />}
  </>;
}

function WishlistRanks() {
  const d = useQuery({ queryKey: ['pc', 'wishlist-ranks'], queryFn: () => api<any>('/pc/wishlist-ranks', { params: { top: 25 } }) });
  const rows: any[] = d.data?.rows ?? [];
  return <Card className="overflow-x-auto">
    <div className="flex items-center gap-2 p-4 pb-2"><h2 className="font-semibold">Most wishlisted on Xbox (market signal)</h2><Badge tone="green">Observed</Badge></div>
    <p className="px-4 pb-2 text-xs text-muted">{d.data?.meta?.note}</p>
    {!rows.length ? <p className="p-4 text-sm text-muted">Not collected yet.</p> :
      <table className="data-table"><thead><tr><th>#</th><th>Game</th><th>Publisher</th><th>Released</th><th>Since {d.data.days[0]}</th><th>Days on chart</th></tr></thead><tbody>
        {rows.map(r => <tr key={r.product_id}><td className="tabular-nums">{r.rank}</td>
          <td><a href={r.url} target="_blank" rel="noreferrer" className="flex items-center gap-2 hover:underline"><Cover src={r.image_url} name={r.name} /><span className="max-w-[240px] truncate">{r.name}</span></a></td>
          <td className="max-w-[160px] truncate">{r.publishers?.[0] ?? '—'}</td><td className="text-xs">{r.release_date || '—'}</td>
          <td>{d.data.days.length > 1 ? <Change v={r.change} isNew={r.first_rank == null} /> : <span className="text-muted">needs 2 days</span>}</td><td className="tabular-nums">{r.days_on_chart}</td></tr>)}
      </tbody></table>}
  </Card>;
}

// ---------------------------------------------------------------- rankings, genres, market
function Rankings({ by }: { by: 'developer' | 'publisher' }) {
  const [store, setStore] = useParam('store', 'steam');
  const d = useQuery({ queryKey: ['pc', 'rankings', by, store], queryFn: () => api<any>('/pc/rankings', { params: { by, store } }) });
  const rows: any[] = d.data?.rows ?? [];
  return <>
    <Card className="flex flex-wrap items-center gap-2 p-3">
      <Select aria-label="Store" value={store} onChange={e => setStore(e.target.value)}><option value="steam">Steam (PC)</option><option value="xbox">Xbox</option></Select>
      <span className="text-xs text-muted">{d.data?.method}</span><span className="ml-auto"><Badge tone="green">Observed</Badge></span>
    </Card>
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <Kpi label={by === 'developer' ? 'Developers on charts' : 'Publishers on charts'} value={num(rows.length)} provenance="observed" />
      <Kpi label="Leader" value={rows[0]?.name ?? '—'} hint={rows[0] ? `${rows[0].chart_games} chart games · ${rows[0].score} points` : ''} />
      <Kpi label="Games with 2+ by one company" value={num(rows.filter(r => r.chart_games > 1).length)} hint="Companies with several charting games" />
      <Kpi label="Games without company info" value={num(d.data?.games_without_info)} hint={store === 'steam' ? 'Details still being collected' : ''} />
    </div>
    <Card className="overflow-x-auto">
      {!rows.length ? <p className="p-6 text-sm text-muted">{d.isLoading ? 'Loading…' : 'Nothing yet. Collect today’s charts.'}</p> :
        <table className="data-table"><thead><tr><th>#</th><th>{by === 'developer' ? 'Developer' : 'Publisher'}</th><th>Points</th><th>Chart games</th><th>Best rank</th>{store === 'steam' && <th>Peak players (sum)</th>}<th>Games</th></tr></thead><tbody>
          {rows.slice(0, 100).map(r => <tr key={r.name}><td className="tabular-nums">{r.position}</td><td className="font-medium">{r.name}</td><td className="tabular-nums">{r.score}</td>
            <td className="tabular-nums">{r.chart_games}</td><td className="tabular-nums">#{r.best_rank}</td>{store === 'steam' && <td className="tabular-nums">{compact(r.peak_players)}</td>}
            <td className="max-w-[380px] truncate text-xs">{r.games.map((g: any) => g.name).join(', ')}</td></tr>)}</tbody></table>}
    </Card>
    <p className="text-xs text-muted">{d.data?.meta?.note} Steam charts: most played (daily peak players) and weekly top sellers (by revenue). Xbox: most popular and most wishlisted.</p>
  </>;
}

function Genres() {
  const [store, setStore] = useParam('store', 'steam');
  const d = useQuery({ queryKey: ['pc', 'genres', store], queryFn: () => api<any>('/pc/genres', { params: { store } }) });
  const rows: any[] = d.data?.rows ?? [];
  return <>
    <Card className="flex flex-wrap items-center gap-2 p-3">
      <Select aria-label="Store" value={store} onChange={e => setStore(e.target.value)}><option value="steam">Steam (PC)</option><option value="xbox">Xbox</option></Select>
      <span className="text-xs text-muted">{d.data?.days?.length ?? 0} day(s) of chart captures</span><span className="ml-auto"><Badge tone="green">Observed</Badge></span>
    </Card>
    {(d.data?.series?.length ?? 0) > 1 && <Card className="p-5"><h2 className="mb-2 font-semibold">Chart games per genre, by day</h2>
      <Chart data={d.data.series} keys={d.data.top.map((g: string, i: number) => ({ key: g, label: g, color: COLORS[i % COLORS.length] }))} /></Card>}
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="p-5"><h2 className="mb-3 font-semibold">Genres on today’s charts</h2><BarList rows={rows.slice(0, 15).map(r => ({ name: `${r.genre} · ${r.share_pct}%`, value: r.games }))} /></Card>
      <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Genre</th><th>Games</th><th>Change</th><th>Examples</th></tr></thead><tbody>
        {rows.map(r => <tr key={r.genre}><td className="font-medium">{r.genre}</td><td className="tabular-nums">{r.games}</td><td><Change v={r.change} /></td><td className="max-w-[260px] truncate text-xs">{r.examples.join(', ')}</td></tr>)}
      </tbody></table></Card>
    </div>
    <p className="text-xs text-muted">{d.data?.meta?.note} Change compares today with the first captured day.</p>
  </>;
}

function Market() {
  const [store, setStore] = useParam('store', 'steam');
  const d = useQuery({ queryKey: ['pc', 'market', store], queryFn: () => api<any>('/pc/market', { params: { store } }) });
  const k = d.data?.kpis ?? {};
  return <>
    <Card className="flex flex-wrap items-center gap-2 p-3">
      <Select aria-label="Store" value={store} onChange={e => setStore(e.target.value)}><option value="steam">Steam (PC)</option><option value="xbox">Xbox</option><option value="playstation">PlayStation</option></Select>
      <span className="text-xs text-muted">{num(d.data?.games)} games on the latest charts</span><span className="ml-auto"><Badge tone="green">Observed</Badge></span>
    </Card>
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <Kpi label="Free to play" value={k.free_share_pct != null ? `${k.free_share_pct}%` : '—'} hint={`of ${num(k.priced_games)} games with a price`} provenance="observed" />
      <Kpi label="Median price (paid)" value={usd(k.median_price)} hint="US store" />
      <Kpi label="On sale now" value={k.on_sale_pct != null ? `${k.on_sale_pct}%` : '—'} hint={k.median_discount ? `Median discount ${k.median_discount}%` : 'of paid games'} />
      {store === 'xbox' ? <Kpi label="Average rating" value={k.avg_rating ?? '—'} hint="5-star scale" /> : <Kpi label="Top 10 peak players" value={compact(d.data?.player_trend?.at(-1)?.top10_peak_players)} hint="Steam most played, daily peak" />}
    </div>
    {store === 'steam' && (d.data?.player_trend?.length ?? 0) > 1 && <Card className="p-5"><h2 className="mb-2 font-semibold">Peak players on Steam’s most-played chart</h2>
      <Chart data={d.data.player_trend} keys={[{ key: 'top100_peak_players', label: 'Top 100 games', color: '#0d9488' }, { key: 'top10_peak_players', label: 'Top 10 games', color: '#6366f1' }]} /></Card>}
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="p-5"><h2 className="mb-3 font-semibold">Price bands</h2><BarList rows={d.data?.price_bands ?? []} empty="No prices in this store's list" /></Card>
      {store === 'steam' ? <Card className="p-5"><h2 className="mb-3 font-semibold">Most players right now (daily peak)</h2><BarList rows={d.data?.top_players ?? []} /></Card>
        : <Card className="p-5"><h2 className="mb-3 font-semibold">Platforms</h2><BarList rows={(d.data?.platforms ?? []).map((p: any) => ({ ...p, name: PLATFORM[p.name] ?? p.name }))} empty="No platform data in this store's list" /></Card>}
      <Card className="p-5"><h2 className="mb-3 font-semibold">Release year of charting games</h2><BarList rows={d.data?.release_years ?? []} empty="No release dates in this store's list" /></Card>
    </div>
    <p className="text-xs text-muted">{d.data?.meta?.note}</p>
  </>;
}

export function PcConsole() {
  const { section = 'playstation' } = useParams();
  const title = pcViews[section] ?? 'PC & Console';
  const sub: Record<string, string> = {
    playstation: 'PlayStation Store best-selling and most-downloaded games, captured daily', xbox: 'Xbox Store most popular and most wishlisted games with ratings and prices',
    'console-explorer': 'Every Xbox and PlayStation game Eshvyn has seen in the stores’ lists', sales: 'Lifetime unit bands for Steam games from their public review counts',
    revenue: 'Lifetime gross and net revenue bands for premium Steam games', developers: 'Developers ranked by their games’ places on today’s charts',
    publishers: 'Publishers ranked by their games’ places on today’s charts', genres: 'Which genres fill the PC and Xbox charts, and how that shifts', market: 'Prices, free-to-play share, discounts and players across the charts',
  };
  return <div className="space-y-4">
    <PageHeader title={title} subtitle={sub[section] ?? 'Your Steamworks numbers, with public market signals where they exist'} />
    {!SW_VIEWS[section] && <CollectBar />}
    {section === 'playstation' && <StoreCharts store="playstation" />}
    {section === 'xbox' && <StoreCharts store="xbox" />}
    {section === 'console-explorer' && <ConsoleExplorer />}
    {section === 'sales' && <Estimates revenue={false} />}
    {section === 'revenue' && <Estimates revenue />}
    {SW_VIEWS[section] && <Steamworks view={section} />}
    {section === 'developers' && <Rankings by="developer" />}
    {section === 'publishers' && <Rankings by="publisher" />}
    {section === 'genres' && <Genres />}
    {section === 'market' && <Market />}
    {!pcViews[section] && <Card className="p-6 text-sm text-muted">Unknown page.</Card>}
  </div>;
}
