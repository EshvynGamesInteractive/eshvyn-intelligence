import { useEffect, useMemo, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, del, post } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { AppIcon, Badge, Button, Card, Input, Kpi, PageHeader, Select } from '@/components/ui';
import { BarList } from '@/components/AdCreativeCard';
import { Chart } from './Usage';

type MApp = { id: number; name: string; store: string; icon_url: string; rows: number; from: string | null; to: string | null; has_usage: boolean };
type Row = Record<string, any> & { date: string };
type Part = { key: string; revenue: number; proceeds: number | null; impressions: number | null; ecpm: number | null; share_pct: number | null; days: number };
type Metrics = { app: { name: string; store: string }; currency: string; other_currencies: string[]; series: Row[]; summary: Record<string, any>;
  by_month: Record<string, any>[]; by_network: Part[]; by_format: Part[]; by_country: Part[]; by_country_ads: Part[]; countries: string[]; sources: string[]; meta: { note: string } };
type Est = { status: string; revenue_mid: number | null; revenue_low: number | null; revenue_high: number | null; revenue_display: string; downloads_mid: number | null; downloads_display: string; rpd: number | null; period: string; source_url: string } | null;
type Facts = { contains_ads: boolean | null; has_iap: boolean | null; iap_range: string; top_iaps: { name: string; price: string; subscription?: boolean }[]; has_subscription: boolean | null; price_text: string; status: string } | null;
type Game = { id: number; name: string; icon_url: string; store: string; genre: string; price: number | null; currency: string; publisher: string; rank: number | null; model: string; facts: Facts; estimate: Est; installs: number | null };
type Market = { captured_at: string | null; games: Game[]; mix: { games: number; checked: number; models: { model: string; label: string; games: number; share_pct: number | null }[]; contains_ads_pct: number | null; has_iap_pct: number | null; by_genre: Record<string, any>[] };
  estimates: { games_estimated: number; total_mid: number | null; median_mid: number | null }; meta: { facts_source: string; estimate_source: string; note: string } };
type Comp = Game & { kind: string; ad_networks: string[] | null; actual_30d: { to: string; currency: string; revenue: number; in_app: number; ads: number; days: number } | null };

export const monetizationViews: Record<string, string> = {
  overview: 'Monetization Overview', iap: 'IAP Revenue', paid: 'Paid App Revenue', subscription: 'Subscription Revenue', ads: 'Advertising Revenue',
  web: 'Web Store Revenue', gross: 'Gross Consumer Spending', proceeds: 'Estimated Developer Proceeds', rpd: 'Revenue Per Download', arpu: 'ARPU',
  arpdau: 'ARPDAU', arppu: 'Revenue Per Paying User', 'ad-arpu': 'Ad Revenue Per User', 'ad-session': 'Ad Revenue Per Session',
  'ad-minute': 'Ad Revenue Per Minute', impressions: 'Ad Impression Estimates', networks: 'Ad Network Revenue Distribution', mix: 'Monetization Mix',
  benchmark: 'Monetization Benchmarking', ecpm: 'eCPM Analysis',
};

/** Pages that chart one daily metric of your own games. `needs` = which other import makes it possible. */
const SERIES: Record<string, { key: string; label: string; money?: boolean; unit?: string; sum: string; explain: string; needs?: 'usage' | 'downloads'; extra?: { key: string; label: string; color: string }[] }> = {
  iap: { key: 'iap', label: 'In-app purchase revenue', money: true, sum: 'iap', explain: 'Revenue from one-time in-app purchases (consumables and unlocks), from your Play Console / App Store Connect reports.' },
  paid: { key: 'paid', label: 'Paid download revenue', money: true, sum: 'paid', explain: 'Revenue from players buying the game itself.' },
  subscription: { key: 'subscription', label: 'Subscription revenue', money: true, sum: 'subscription', explain: 'Revenue from auto-renewing subscriptions (VIP, battle pass subscriptions, ad-free plans).' },
  ads: { key: 'ads', label: 'Ad revenue', money: true, sum: 'ads', explain: 'What your ad networks paid you (AdMob “Estimated earnings” and other mediation reports).' },
  web: { key: 'web', label: 'Web store revenue', money: true, sum: 'web', explain: 'Sales through your own web shop (for example Xsolla, Stash or a direct-to-consumer store), outside the app stores.' },
  gross: { key: 'gross', label: 'Gross spending', money: true, sum: 'gross', explain: 'What players paid before store fees and taxes, where your report states gross. Ad networks report only earnings, so ad revenue is not in this number.' },
  proceeds: { key: 'proceeds', label: 'Proceeds', money: true, sum: 'proceeds', explain: 'What reached you after store and network fees, from your reports.', extra: [{ key: 'fees', label: 'Store fees', color: '#ef4444' }] },
  rpd: { key: 'rpd', label: 'Revenue per download', money: true, sum: 'rpd', needs: 'downloads', explain: 'Revenue ÷ downloads on the same days. Downloads come from the CSV you import in My Applications.' },
  arpdau: { key: 'arpdau', label: 'ARPDAU', money: true, sum: 'arpdau', needs: 'usage', explain: 'Average revenue per daily active user: revenue ÷ DAU, over the days that have both.', extra: [{ key: 'ad_arpdau', label: 'Ads', color: '#6366f1' }, { key: 'purchase_arpdau', label: 'Purchases', color: '#f59e0b' }] },
  arppu: { key: 'arppu', label: 'Revenue per paying user', money: true, sum: 'arppu', needs: 'usage', explain: 'Purchase revenue (IAP, subscriptions, web) ÷ paying users that day. Needs a payers column in your revenue import.' },
  'ad-arpu': { key: 'ad_arpdau', label: 'Ad revenue per DAU', money: true, sum: 'ad_arpdau', needs: 'usage', explain: 'Ad revenue ÷ daily active users.' },
  'ad-session': { key: 'ad_per_session', label: 'Ad revenue per session', money: true, sum: 'ad_per_session', needs: 'usage', explain: 'Ad revenue ÷ sessions (sessions from your imported usage).' },
  'ad-minute': { key: 'ad_per_minute', label: 'Ad revenue per minute played', money: true, sum: 'ad_per_minute', needs: 'usage', explain: 'Ad revenue ÷ minutes played (total play time from your imported usage).' },
  impressions: { key: 'impressions', label: 'Ad impressions', sum: 'impressions', explain: 'Impressions reported by your ad networks. The right axis of a page like this in other tools is a model; here it is your report.', extra: [{ key: 'impressions_per_dau', label: 'Per DAU', color: '#6366f1' }] },
  ecpm: { key: 'ecpm', label: 'eCPM', money: true, sum: 'ecpm', explain: 'Ad revenue per 1,000 impressions, over rows that report both.' },
};
const COLORS: Record<string, string> = { iap: '#0d9488', subscription: '#6366f1', paid: '#f59e0b', ads: '#ec4899', web: '#64748b' };
const STREAMS: [string, string][] = [['iap', 'In-app purchases'], ['subscription', 'Subscriptions'], ['paid', 'Paid downloads'], ['ads', 'Advertising'], ['web', 'Web store']];
const MARKET_ONLY = new Set(['benchmark']);

const num = (v: any, digits = 2) => v == null || v === '' ? '—' : Number(v).toLocaleString(undefined, { maximumFractionDigits: digits });
const money = (v: any, cur = 'USD') => v == null ? '—' : `${cur} ${Number(v).toLocaleString(undefined, { maximumFractionDigits: Math.abs(Number(v)) < 1 ? 4 : 2 })}`;
const usd = (v: number | null | undefined) => v == null ? '—' : `$${Number(v).toLocaleString(undefined, { notation: Math.abs(v) >= 10000 ? 'compact' : 'standard', maximumFractionDigits: Math.abs(v) < 10 ? 2 : 1 })}`;
const pct = (v: any) => v == null ? '—' : `${num(v, 1)}%`;

function ImportPanel({ app, open, setOpen }: { app: MApp; open: boolean; setOpen: (v: boolean) => void }) {
  const qc = useQueryClient();
  const tpl = useQuery({ queryKey: ['monetization-template'], queryFn: () => api<{ csv: string; notes: string[] }>('/monetization/template') });
  const [csv, setCsv] = useState(''); const [source, setSource] = useState('AdMob report'); const [stream, setStream] = useState('ads'); const [currency, setCurrency] = useState('USD');
  const [result, setResult] = useState<any>(null); const [confirmClear, setConfirmClear] = useState(false);
  const run = useMutation({ mutationFn: (preview: boolean) => post(`/monetization/${app.id}/import`, { csv, source, stream, currency, preview }),
    onSuccess: (r: any) => { setResult(r); if (!r.preview) { qc.invalidateQueries({ queryKey: ['monetization'] }); setCsv(''); } } });
  const clear = useMutation({ mutationFn: () => del(`/monetization/${app.id}/data`), onSuccess: () => { setConfirmClear(false); setResult(null); qc.invalidateQueries({ queryKey: ['monetization'] }); } });
  const reset = () => setResult(null);
  return <Card className="space-y-3 p-4">
    <div className="flex flex-wrap items-center gap-2"><Button variant={open ? 'ghost' : 'secondary'} onClick={() => setOpen(!open)}>{open ? 'Hide import' : '⬆ Import revenue data'}</Button>
      <span className="text-sm text-muted">{app.rows ? `${app.rows.toLocaleString()} rows imported · ${app.from} → ${app.to}` : 'No revenue imported yet for this game.'}</span></div>
    {open && <div className="grid gap-5 lg:grid-cols-2">
      <div className="space-y-2 text-sm">
        <h3 className="font-semibold">How to get the CSV</h3>
        <ol className="list-decimal space-y-1 pl-5 text-muted">
          <li><b>AdMob:</b> Reports → New report → dimensions Date (+ Country, Ad source, Ad format), metrics Estimated earnings, Impressions → Export CSV. Choose stream “Advertising”.</li>
          <li><b>Play Console:</b> Download reports → Financial → Estimated sales or Earnings. Use the merchant-currency amount; product type becomes the stream.</li>
          <li><b>App Store Connect:</b> Sales and Trends → Sales report (or Payments and Financial Reports for proceeds).</li>
          <li><b>Web shop / other ad networks:</b> any daily CSV with a date and an amount.</li>
        </ol>
        <p className="text-muted">Column names from these tools are recognized. Rows for the same day, country, stream, network and format are added together. Blank cells stay unknown.</p>
        {tpl.data && <><p className="font-medium">Template</p><pre className="overflow-x-auto rounded bg-gray-50 p-2 text-xs dark:bg-white/5">{tpl.data.csv}</pre>
          <ul className="list-disc space-y-0.5 pl-5 text-xs text-muted">{tpl.data.notes.map(x => <li key={x}>{x}</li>)}</ul></>}
      </div>
      <div className="space-y-2">
        <div className="grid gap-2 sm:grid-cols-3">
          <Input aria-label="Data source" value={source} onChange={e => { setSource(e.target.value); reset(); }} placeholder="Source" />
          <Select aria-label="Stream when the CSV has none" value={stream} onChange={e => { setStream(e.target.value); reset(); }}>{STREAMS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>
          <Input aria-label="Currency when the CSV has none" value={currency} maxLength={3} onChange={e => { setCurrency(e.target.value.toUpperCase()); reset(); }} placeholder="USD" />
        </div>
        <input aria-label="Choose revenue CSV" type="file" accept=".csv,text/csv" onChange={async e => { const f = e.target.files?.[0]; if (f) { if (f.size > 5_000_000) { setResult({ error: 'File is larger than 5 MB' }); return; } setCsv(await f.text()); reset(); } }} />
        <textarea aria-label="Revenue CSV" rows={6} className="w-full rounded border bg-panel p-2 font-mono text-xs" placeholder={tpl.data?.csv} value={csv} onChange={e => { setCsv(e.target.value); reset(); }} />
        <div className="flex flex-wrap gap-2">
          <Button disabled={!csv.trim() || run.isPending} onClick={() => run.mutate(true)}>Preview</Button>
          {result?.preview && <Button disabled={run.isPending} onClick={() => run.mutate(false)}>Import {result.rows} rows</Button>}
          {app.rows > 0 && (confirmClear ? <><Button variant="ghost" disabled={clear.isPending} onClick={() => clear.mutate()}>Confirm: delete all imported revenue for {app.name}</Button><Button variant="ghost" onClick={() => setConfirmClear(false)}>Cancel</Button></>
            : <Button variant="ghost" onClick={() => setConfirmClear(true)}>Clear imported data</Button>)}
        </div>
        {run.isError && <p role="alert" className="text-sm text-red-600">{run.error.message}</p>}
        {result?.error && <p role="alert" className="text-sm text-red-600">{result.error}</p>}
        {result && !result.error && <div role="status" className="space-y-1 text-sm">
          <p>{result.preview ? 'Preview' : `Imported (${result.new} new, ${result.updated} updated)`}: {result.rows} rows · {result.from} → {result.to} · {result.currency} · streams {result.streams.join(', ')}</p>
          {Object.keys(result.totals ?? {}).length > 0 && <p className="text-muted">Totals: {Object.entries(result.totals).map(([k, v]: any) => `${k} ${money(v, result.currency)}`).join(' · ')}</p>}
          <div className="flex flex-wrap gap-1">{Object.entries(result.columns).map(([k, v]: any) => <Badge key={k}>{k} · {v}</Badge>)}{result.networks.slice(0, 6).map((x: string) => <Badge key={x} tone="violet">{x}</Badge>)}</div></div>}
      </div>
    </div>}
  </Card>;
}

function Parts({ title, rows, cur, kind = 'revenue' }: { title: string; rows: Part[]; cur: string; kind?: 'revenue' | 'ecpm' }) {
  if (!rows.length) return null;
  return <Card className="overflow-x-auto"><h2 className="px-4 pt-4 font-semibold">{title}</h2><table className="data-table"><thead><tr><th>Name</th><th>Revenue</th><th>Share</th><th>Impressions</th><th>eCPM</th><th>Days</th></tr></thead><tbody>
    {[...rows].sort((a, b) => kind === 'ecpm' ? (b.ecpm ?? -1) - (a.ecpm ?? -1) : b.revenue - a.revenue).map(r => <tr key={r.key}><td>{r.key}</td><td>{money(r.revenue, cur)}</td><td>{pct(r.share_pct)}</td><td>{num(r.impressions, 0)}</td><td>{money(r.ecpm, cur)}</td><td>{r.days}</td></tr>)}
  </tbody></table></Card>;
}

function MarketControls({ store, country, set, chart }: { store: string; country: string; set: (k: string, v: string) => void; chart?: string }) {
  return <div className="flex flex-wrap items-center gap-2">
    <Select aria-label="Store" value={store} onChange={e => set('store', e.target.value)}><option value="google_play">Google Play</option><option value="ios">App Store</option></Select>
    <Select aria-label="Country" value={country} onChange={e => set('country', e.target.value)}><option value="pk">Pakistan charts</option><option value="us">United States charts</option></Select>
    {chart && <Select aria-label="Chart" value={chart} onChange={e => set('chart', e.target.value)}><option value="grossing">Top Grossing</option><option value="free">Top Free</option><option value="paid">Top Paid</option></Select>}
  </div>;
}

function useMarket(store: string, country: string, chart: string, enabled = true) {
  return useQuery({ queryKey: ['monetization', 'market', store, country, chart], enabled, queryFn: () => api<Market>('/monetization/market', { params: { store, country, chart } }) });
}

function GameCell({ g }: { g: Game }) {
  return <Link to={`/apps/${g.id}`} className="flex min-w-0 items-center gap-2 hover:underline"><AppIcon src={g.icon_url} name={g.name} size={24} /><span className="max-w-[220px] truncate">{g.name}</span></Link>;
}

function EstCell({ e }: { e: Est }) {
  if (!e) return <span className="text-xs text-muted">Not fetched</span>;
  if (e.status !== 'estimated') return <span className="text-xs text-muted">{e.status === 'below_floor' ? 'Below the published floor' : 'No estimate'}</span>;
  return <span title={`${e.period} · P10–P90`}>{usd(e.revenue_low)} – {usd(e.revenue_high)}</span>;
}

const MODEL_TONE: Record<string, string> = { hybrid: 'violet', iap_only: 'teal', ads_only: 'amber', paid: 'blue', iap: 'teal', no_iap: 'gray', neither: 'gray', unknown: 'gray' };

function TopChart({ chart: initial, filter, columns, title }: { chart: string; filter?: (g: Game) => boolean; columns: ('model' | 'iap' | 'est' | 'price' | 'subs' | 'rpd')[]; title: string }) {
  const [p, setP] = useState({ store: 'google_play', country: 'pk', chart: initial });
  useEffect(() => setP(x => ({ ...x, chart: initial })), [initial]);
  const q = useMarket(p.store, p.country, p.chart);
  const games = (q.data?.games ?? []).filter(filter ?? (() => true));
  return <Card className="overflow-x-auto">
    <div className="flex flex-wrap items-center gap-2 p-4"><h2 className="font-semibold">{title}</h2><Badge tone="green">Observed</Badge>{columns.includes('est') && <Badge tone="blue">Estimated</Badge>}
      <span className="ml-auto"><MarketControls store={p.store} country={p.country} chart={p.chart} set={(k, v) => setP({ ...p, [k]: v })} /></span></div>
    {q.isLoading ? <p className="p-4">Loading chart…</p> : !games.length ? <p className="p-4 text-sm text-muted">{q.data?.games.length ? 'No game in this chart matches.' : 'No chart collected for this store and country yet.'}</p> :
      <table className="data-table"><thead><tr><th>#</th><th>Game</th><th>Genre</th>{columns.includes('model') && <th>Model</th>}{columns.includes('price') && <th>Price</th>}
        {columns.includes('iap') && <th>In-app purchases</th>}{columns.includes('subs') && <th>Subscriptions (App Store top IAPs)</th>}{columns.includes('est') && <th>In-app spend, 30 days</th>}{columns.includes('rpd') && <th>Spend per download</th>}</tr></thead><tbody>
        {games.map(g => <tr key={g.id}><td>{g.rank}</td><td><GameCell g={g} /></td><td className="text-xs">{g.genre}</td>
          {columns.includes('model') && <td><Badge tone={MODEL_TONE[g.model]}>{g.model.replace('_', ' ')}</Badge></td>}
          {columns.includes('price') && <td>{g.price ? `${g.currency} ${g.price}` : g.facts?.price_text || 'Free'}</td>}
          {columns.includes('iap') && <td className="text-xs">{g.facts?.status !== 'ok' ? <span className="text-muted">Not checked yet</span> : g.facts.iap_range || (g.facts.top_iaps.length ? g.facts.top_iaps.slice(0, 3).map(i => `${i.name} ${i.price}`).join(' · ') : g.facts.has_iap ? 'Yes' : 'None')}</td>}
          {columns.includes('subs') && <td className="text-xs">{(g.facts?.top_iaps ?? []).filter(i => i.subscription).map(i => `${i.name} ${i.price}`).join(' · ') || '—'}</td>}
          {columns.includes('est') && <td className="text-xs"><EstCell e={g.estimate} /></td>}
          {columns.includes('rpd') && <td>{g.estimate?.rpd != null ? usd(g.estimate.rpd) : '—'}</td>}</tr>)}
      </tbody></table>}
    {q.data && <p className="px-4 pb-4 text-xs text-muted">{q.data.meta.facts_source}. {columns.includes('est') || columns.includes('rpd') ? q.data.meta.estimate_source + '. ' : ''}{q.data.meta.note} Chart captured {q.data.captured_at?.slice(0, 16).replace('T', ' ')} UTC.</p>}
  </Card>;
}

function MarketMix({ focus }: { focus?: 'ads' }) {
  const [p, setP] = useState({ store: 'google_play', country: 'pk' });
  const q = useMarket(p.store, p.country, 'grossing');
  const mix = q.data?.mix;
  return <Card className="space-y-4 p-5">
    <div className="flex flex-wrap items-center gap-2"><h2 className="font-semibold">How charting games make money</h2><Badge tone="green">Observed</Badge>
      <span className="ml-auto"><MarketControls store={p.store} country={p.country} set={(k, v) => setP({ ...p, [k]: v })} /></span></div>
    {!mix ? <p>Loading…</p> : !mix.games ? <p className="text-sm text-muted">No chart collected for this store and country yet.</p> : <>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label="Games in Top Free + Grossing" value={String(mix.games)} hint={`${mix.checked} with listing facts`} />
        <Kpi label="Contain ads" value={p.store === 'ios' ? 'Not published' : pct(mix.contains_ads_pct)} hint={p.store === 'ios' ? 'Apple does not show it' : 'Store listing says “Contains ads”'} />
        <Kpi label="Offer in-app purchases" value={pct(mix.has_iap_pct)} hint="Store listing" />
        <Kpi label="Worldwide in-app spend of these games" value={usd(q.data?.estimates.total_mid)} hint={`Sum of AppGazers 30-day mid estimates for ${q.data?.estimates.games_estimated ?? 0} Top Grossing games. Worldwide, not spend inside this country.`} provenance="estimated" />
      </div>
      <BarList rows={mix.models.filter(m => m.model !== 'unknown').map(m => ({ name: `${m.label} (${pct(m.share_pct)})`, value: m.games }))} empty="Listing facts are still being collected." />
      {focus !== 'ads' && <div className="overflow-x-auto"><table className="data-table"><thead><tr><th>Genre</th><th>Games</th>{p.store === 'ios' ? <><th>With IAP</th><th>Without IAP</th></> : <><th>Ads + IAP</th><th>IAP only</th><th>Ads only</th><th>Neither</th></>}<th>Paid</th><th>Not checked</th></tr></thead><tbody>
        {mix.by_genre.map(g => <tr key={g.genre}><td>{g.genre}</td><td>{g.games}</td>{p.store === 'ios' ? <><td>{g.iap}</td><td>{g.no_iap}</td></> : <><td>{g.hybrid}</td><td>{g.iap_only}</td><td>{g.ads_only}</td><td>{g.neither}</td></>}<td>{g.paid}</td><td className="text-muted">{g.unknown}</td></tr>)}
      </tbody></table></div>}
      {focus === 'ads' && p.store !== 'ios' && <div className="overflow-x-auto"><table className="data-table"><thead><tr><th>Genre</th><th>Games</th><th>Contain ads</th><th>Share</th></tr></thead><tbody>
        {mix.by_genre.map(g => { const ads = g.hybrid + g.ads_only; const known = g.games - g.unknown - g.paid; return <tr key={g.genre}><td>{g.genre}</td><td>{g.games}</td><td>{ads}</td><td>{known ? pct(ads / known * 100) : '—'}</td></tr>; })}
      </tbody></table></div>}
      <p className="text-xs text-muted">{q.data?.meta.facts_source}. {q.data?.meta.note} Facts are refreshed by the daily collection; games without facts yet show as “Not checked”.</p>
    </>}
  </Card>;
}

function MarketNetworks() {
  const [p, setP] = useState({ store: 'google_play', country: 'pk' });
  const q = useQuery({ queryKey: ['monetization', 'networks', p.store, p.country], queryFn: () => api<any>('/monetization/ad-networks', { params: p }) });
  return <Card className="space-y-3 p-5">
    <div className="flex flex-wrap items-center gap-2"><h2 className="font-semibold">Ad networks used by charting studios</h2><Badge tone="green">Observed</Badge>
      <span className="ml-auto"><MarketControls store={p.store} country={p.country} set={(k, v) => setP({ ...p, [k]: v })} /></span></div>
    {!q.data ? <p>Loading…</p> : <>
      <p className="text-sm text-muted">{q.data.with_file} of {q.data.studios} studios behind today’s Top Free + Grossing games publish an app-ads.txt file ({q.data.scanned} checked).</p>
      <BarList rows={q.data.networks.slice(0, 15).map((x: any) => ({ name: `${x.network} · ${pct(x.share_pct)} of studios`, value: x.studios }))} empty="No app-ads.txt files scanned for these studios yet." />
      <p className="text-xs text-muted">{q.data.meta.source}. {q.data.meta.note}</p></>}
  </Card>;
}

function Competitors({ mode }: { mode: 'gross' | 'proceeds' | 'rpd' | 'benchmark' }) {
  const q = useQuery({ queryKey: ['monetization', 'competitors'], queryFn: () => api<{ data: Comp[]; meta: { estimate_source: string; note: string } }>('/monetization/competitors') });
  const [fee, setFee] = useState(30);
  const rows = q.data?.data ?? [];
  if (q.isLoading) return <p>Loading…</p>;
  if (!rows.length) return <Card className="p-6 text-center">Add your games and competitors in <Link className="underline" to="/my-apps">My Applications</Link> to compare them.</Card>;
  return <Card className="overflow-x-auto">
    <div className="flex flex-wrap items-center gap-2 p-4"><h2 className="font-semibold">{mode === 'benchmark' ? 'Your games vs tracked competitors' : 'Your games and tracked competitors'}</h2><Badge tone="blue">Estimated</Badge>
      {mode === 'proceeds' && <label className="ml-auto flex items-center gap-2 text-sm">Store fee <Select aria-label="Store fee" value={fee} onChange={e => setFee(Number(e.target.value))}><option value={15}>15% (small-business programs, subscriptions after year 1)</option><option value={30}>30% (standard)</option></Select></label>}</div>
    <table className="data-table"><thead><tr><th>Game</th><th>Yours?</th><th>Model</th>
      {mode !== 'rpd' && <th>In-app spend, 30 days (estimate)</th>}
      {mode === 'proceeds' && <th>Proceeds after {fee}% fee</th>}
      {(mode === 'rpd' || mode === 'benchmark') && <><th>Downloads, 30 days (estimate)</th><th>Spend per download</th></>}
      {mode === 'benchmark' && <><th>Your actual, last 30 days</th><th>Ad networks (app-ads.txt)</th></>}</tr></thead><tbody>
      {rows.map(r => { const e = r.estimate; const ok = e?.status === 'estimated'; return <tr key={r.id}><td><GameCell g={r} /></td><td>{r.kind === 'own' ? <Badge tone="teal">Yours</Badge> : <Badge>Competitor</Badge>}</td>
        <td><Badge tone={MODEL_TONE[r.model]}>{r.model.replace('_', ' ')}</Badge></td>
        {mode !== 'rpd' && <td className="text-xs"><EstCell e={e} /></td>}
        {mode === 'proceeds' && <td>{ok && e!.revenue_low != null ? `${usd(e!.revenue_low! * (1 - fee / 100))} – ${usd(e!.revenue_high! * (1 - fee / 100))}` : '—'}</td>}
        {(mode === 'rpd' || mode === 'benchmark') && <><td className="text-xs">{ok ? e!.downloads_display || num(e!.downloads_mid, 0) : '—'}</td><td>{ok ? usd(e!.rpd) : '—'}</td></>}
        {mode === 'benchmark' && <><td className="text-xs">{r.actual_30d ? <>{money(r.actual_30d.revenue, r.actual_30d.currency)}<div className="text-muted">in-app {money(r.actual_30d.in_app, r.actual_30d.currency)} · ads {money(r.actual_30d.ads, r.actual_30d.currency)} · {r.actual_30d.days} days</div></> : r.kind === 'own' ? <span className="text-muted">Import revenue</span> : '—'}</td>
          <td className="text-xs">{r.ad_networks?.length ? r.ad_networks.slice(0, 5).join(', ') : '—'}</td></>}</tr>; })}
    </tbody></table>
    <p className="px-4 pb-4 text-xs text-muted">{q.data?.meta.estimate_source}. {mode === 'proceeds' ? `Proceeds = the estimate × (1 − ${fee}%); taxes are not deducted. ` : ''}{mode === 'benchmark' ? q.data?.meta.note + ' Compare like with like: the estimate is in-app spend only, so compare it with your in-app number.' : ''}</p>
  </Card>;
}

function NeedsNotice({ needs, m }: { needs?: 'usage' | 'downloads'; m?: Metrics }) {
  if (!needs || !m) return null;
  if (needs === 'usage' && !m.summary.days_with_usage) return <Card className="p-4 text-sm">This metric divides revenue by your players. Import DAU, sessions and play time in <Link className="underline" to="/usage/overview">Usage Intelligence</Link> for the same days.</Card>;
  if (needs === 'downloads' && !m.series.some(x => x.downloads != null)) return <Card className="p-4 text-sm">Revenue per download needs your daily downloads. Import them in <Link className="underline" to="/my-apps">My Applications</Link> (Play Console or App Store Connect download CSV).</Card>;
  return null;
}

export function Monetization() {
  const { section = 'overview' } = useParams();
  const [params, setParams] = useSearchParams();
  const { user } = useAuth();
  const qc = useQueryClient();
  const [range, setRange] = useState('90'); const [country, setCountry] = useState(''); const [importOpen, setImportOpen] = useState(false);
  const apps = useQuery({ queryKey: ['monetization', 'apps'], queryFn: () => api<{ data: MApp[] }>('/monetization/apps') });
  const list = apps.data?.data ?? [];
  const appId = Number(params.get('app')) || list.find(a => a.rows)?.id || list[0]?.id;
  const app = list.find(a => a.id === appId);
  const { start, end } = useMemo(() => {
    const days = { '30': 30, '90': 90, '180': 180, '365': 365 }[range];
    if (!days || !app?.to) return { start: undefined, end: undefined };
    const e = new Date(app.to); const s = new Date(e.getTime() - (days - 1) * 86400000);
    return { start: s.toISOString().slice(0, 10), end: app.to };
  }, [range, app?.to]);
  const ownSection = !MARKET_ONLY.has(section);
  const m = useQuery({ queryKey: ['monetization', 'metrics', appId, start, end, country], enabled: !!appId && ownSection && !!app?.rows,
    queryFn: () => api<Metrics>(`/monetization/${appId}/metrics`, { params: { start, end, country } }) });
  const facts = useMutation({ mutationFn: () => post('/monetization/facts/refresh?limit=60', {}), onSuccess: () => qc.invalidateQueries({ queryKey: ['monetization', 'market'] }) });
  useEffect(() => { if (app && app.rows === 0) setImportOpen(true); }, [app?.id, app?.rows]);
  const s = m.data?.summary ?? {}; const series = m.data?.series ?? []; const cur = m.data?.currency ?? 'USD';
  const view = SERIES[section];
  const hasData = !!app?.rows && !!m.data;

  return <div className="space-y-5">
    <PageHeader title={monetizationViews[section] || 'Monetization Intelligence'} subtitle="Your games’ real revenue from your own reports, next to public monetization facts and estimates for the market" />

    {ownSection && <>
      {apps.isLoading && <p>Loading your games…</p>}
      {!apps.isLoading && !list.length && <Card className="p-6 text-center"><h2 className="font-semibold">Add your own games to see your revenue</h2><p className="mt-2 text-muted">Add them in <Link className="underline" to="/my-apps">My Applications</Link>, then import AdMob, Play Console or App Store Connect reports here. Market sections below work without it.</p></Card>}
      {list.length > 0 && <Card className="p-3"><div className="flex flex-wrap items-center gap-2">
        <Select aria-label="Choose game" value={appId ?? ''} onChange={e => { const p = new URLSearchParams(params); p.set('app', e.target.value); setParams(p, { replace: true }); setCountry(''); }}>{list.map(a => <option key={a.id} value={a.id}>{a.name}{a.rows ? '' : ' (no revenue data)'}</option>)}</Select>
        <Select aria-label="Date range" value={range} onChange={e => setRange(e.target.value)}><option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="180">Last 180 days</option><option value="365">Last 365 days</option><option value="all">All data</option></Select>
        {(m.data?.countries.length ?? 0) > 0 && <Select aria-label="Country" value={country} onChange={e => setCountry(e.target.value)}><option value="">All countries</option>{m.data!.countries.map(c => <option key={c} value={c}>{c === 'zz' ? 'Other countries' : c.toUpperCase()}</option>)}</Select>}
        <span className="ml-auto flex items-center gap-2 text-xs text-muted"><Badge tone="violet">First-party</Badge>{m.data?.sources.join(', ')}{m.data?.other_currencies.length ? ` · also has ${m.data.other_currencies.join(', ')} rows (shown separately)` : ''}</span>
      </div></Card>}
      {app && <ImportPanel app={app} open={importOpen} setOpen={setImportOpen} />}
      {m.isError && <Card className="p-5"><p role="alert">{m.error.message}</p></Card>}
    </>}

    {section === 'overview' && hasData && <>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label="Revenue" value={money(s.revenue, cur)} hint={`${s.days_with_revenue} days with revenue`} provenance="first_party" />
        <Kpi label="In-app + subscriptions" value={money((s.iap ?? 0) + (s.subscription ?? 0) || null, cur)} hint={`Web ${money(s.web, cur)} · Paid ${money(s.paid, cur)}`} />
        <Kpi label="Ad revenue" value={money(s.ads, cur)} hint={`eCPM ${money(s.ecpm, cur)}`} />
        <Kpi label="ARPDAU" value={money(s.arpdau, cur)} hint={s.days_with_usage ? `${s.days_with_usage} days with DAU` : 'Import usage to calculate'} />
      </div>
      <Card className="p-5"><h2 className="mb-2 font-semibold">Revenue by stream</h2><Chart data={series} unit={cur} keys={STREAMS.filter(([k]) => s[k]).map(([k, l]) => ({ key: k, label: l, color: COLORS[k] }))} /></Card>
      {s.mix?.length > 0 && <Card className="p-5"><h2 className="mb-3 font-semibold">Your monetization mix</h2><BarList rows={s.mix.map((x: any) => ({ name: `${x.label} · ${pct(x.share_pct)}`, value: Math.round(x.revenue) }))} /></Card>}
    </>}

    {view && hasData && <>
      <NeedsNotice needs={view.needs} m={m.data} />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label={view.label} value={view.money ? money(s[view.sum], cur) : num(s[view.sum], 0)} hint={['ecpm', 'rpd', 'arpdau', 'arppu', 'ad_arpdau', 'ad_per_session', 'ad_per_minute'].includes(view.sum) ? 'Over the selected range' : 'Total in range'} provenance="first_party" />
        <Kpi label="Days with values" value={String(series.filter(d => d[view.key] != null).length)} hint={`of ${series.length} imported days`} />
        {section === 'proceeds' && <Kpi label="Store / network fees" value={money(s.fees, cur)} hint={s.fee_rate_pct != null ? `${pct(s.fee_rate_pct)} of gross, where both were reported` : 'Needs gross and proceeds in the same rows'} />}
        {section === 'arppu' && <Kpi label="Paying users per DAU" value={s.payer_rate != null ? `${num(s.payer_rate, 3)}%` : '—'} hint="Daily payer conversion" />}
        {section === 'impressions' && <Kpi label="Impressions per DAU" value={num(s.impressions_per_dau, 2)} hint="Days with both" />}
        {section === 'arpdau' && <Kpi label="Ads / purchases ARPDAU" value={`${money(s.ad_arpdau, cur)} / ${money(s.purchase_arpdau, cur)}`} hint="Split by stream" />}
      </div>
      <Card className="p-5"><p className="mb-3 text-sm text-muted">{view.explain}</p><Chart data={series} unit={view.money ? cur : undefined} keys={[{ key: view.key, label: view.label, color: '#0d9488' }, ...(view.extra ?? [])]} /></Card>
      <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Date</th><th>{view.label}</th><th>Revenue</th><th>DAU</th><th>Downloads</th></tr></thead><tbody>
        {[...series].reverse().slice(0, 60).map(d => <tr key={d.date}><td>{d.date}</td><td>{view.money ? money(d[view.key], cur) : num(d[view.key], 0)}</td><td>{money(d.revenue, cur)}</td><td>{num(d.dau, 0)}</td><td>{num(d.downloads, 0)}</td></tr>)}
      </tbody></table></Card>
    </>}

    {section === 'arpu' && hasData && <>
      <NeedsNotice needs="usage" m={m.data} />
      <Card className="p-5"><p className="mb-3 text-sm text-muted">ARPU = a month’s revenue ÷ that month’s latest MAU reported by your analytics. Months without MAU stay blank.</p>
        <Chart data={m.data!.by_month.map(x => ({ ...x, date: x.month }))} unit={cur} keys={[{ key: 'arpu', label: 'Monthly ARPU', color: '#0d9488' }]} /></Card>
      <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Month</th><th>Revenue</th><th>Days with revenue</th><th>MAU</th><th>ARPU</th><th>Avg DAU</th></tr></thead><tbody>
        {[...m.data!.by_month].reverse().map(x => <tr key={x.month}><td>{x.month}</td><td>{money(x.revenue, cur)}</td><td>{x.days_with_revenue}</td><td>{num(x.mau, 0)}</td><td>{money(x.arpu, cur)}</td><td>{num(x.avg_dau, 0)}</td></tr>)}
      </tbody></table></Card>
    </>}

    {section === 'impressions' && hasData && <Parts title="Impressions by ad format" rows={m.data!.by_format} cur={cur} />}
    {section === 'networks' && hasData && <>
      <Card className="p-5"><h2 className="mb-3 font-semibold">Your ad revenue by network</h2><BarList rows={m.data!.by_network.map(x => ({ name: `${x.key} · ${pct(x.share_pct)}`, value: Math.round(x.revenue) }))} empty="Your import has no network column (AdMob: add the “Ad source” dimension)." /></Card>
      <Parts title="Networks" rows={m.data!.by_network} cur={cur} /></>}
    {section === 'ecpm' && hasData && <>
      <Parts title="eCPM by network" rows={m.data!.by_network} cur={cur} kind="ecpm" />
      <Parts title="eCPM by ad format" rows={m.data!.by_format} cur={cur} kind="ecpm" />
      <Parts title="eCPM by country" rows={m.data!.by_country_ads} cur={cur} kind="ecpm" /></>}
    {section === 'mix' && hasData && s.mix?.length > 0 && <Card className="p-5"><h2 className="mb-3 font-semibold">Your monetization mix</h2><BarList rows={s.mix.map((x: any) => ({ name: `${x.label} · ${pct(x.share_pct)}`, value: Math.round(x.revenue) }))} /></Card>}
    {['overview', 'iap', 'gross'].includes(section) && hasData && <Parts title="Revenue by country" rows={m.data!.by_country} cur={cur} />}
    {ownSection && app && !app.rows && <Card className="p-5 text-center text-muted">Import a revenue CSV above to see {monetizationViews[section]} for {app.name}. The market view below already works.</Card>}

    {/* market and competitor context */}
    {section === 'overview' && <><MarketMix /><TopChart chart="grossing" title="Top Grossing games: listing facts and estimated in-app spend" columns={['model', 'iap', 'est']} /></>}
    {section === 'iap' && <TopChart chart="grossing" title="Top Grossing games: in-app purchase prices and estimated spend" columns={['model', 'iap', 'est']} />}
    {section === 'paid' && <TopChart chart="paid" title="Top Paid games" columns={['price', 'iap', 'est']} />}
    {section === 'subscription' && <><TopChart chart="grossing" title="Charting games selling subscriptions" filter={g => g.facts?.has_subscription === true} columns={['subs', 'est']} />
      <p className="text-xs text-muted">Subscriptions are visible only on the App Store (its listing shows the top in-app purchases and marks subscriptions). Switch the store to App Store. Google Play listings show a price range, not which items are subscriptions.</p></>}
    {section === 'ads' && <MarketMix focus="ads" />}
    {section === 'web' && <Card className="space-y-2 p-5 text-sm"><h2 className="font-semibold">Competitors’ web-store revenue</h2><p className="text-muted">Sales in a studio’s own web shop happen outside the app stores, so no store page, chart or public report shows them. This page tracks your own web-shop revenue only; nothing is estimated for other games.</p></Card>}
    {section === 'gross' && <><Competitors mode="gross" /><TopChart chart="grossing" title="Top Grossing: estimated gross in-app spend" columns={['est', 'rpd']} /></>}
    {section === 'proceeds' && <Competitors mode="proceeds" />}
    {section === 'rpd' && <><Competitors mode="rpd" /><TopChart chart="grossing" title="Top Grossing: estimated in-app spend per download" columns={['est', 'rpd']} /></>}
    {section === 'networks' && <MarketNetworks />}
    {section === 'mix' && <MarketMix />}
    {section === 'benchmark' && <Competitors mode="benchmark" />}
    {['arpu', 'arpdau', 'arppu', 'ad-arpu', 'ad-session', 'ad-minute', 'impressions', 'ecpm'].includes(section) && <Card className="space-y-2 p-5 text-sm">
      <h2 className="font-semibold">Competitors</h2>
      <p className="text-muted">{monetizationViews[section]} for other games needs their player counts{['ecpm', 'impressions', 'ad-arpu', 'ad-session', 'ad-minute'].includes(section) ? ' and ad-network data' : ''}, which no public source publishes. This page shows your own numbers only. For a market view, see <Link className="underline" to="/monetization/rpd">Revenue Per Download</Link> (estimated in-app spend per download) and <Link className="underline" to="/monetization/networks">Ad Network Revenue Distribution</Link> (which networks studios use).</p>
    </Card>}

    {['overview', 'iap', 'paid', 'subscription', 'ads', 'mix'].includes(section) && user?.role !== 'viewer' && <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
      <Button variant="ghost" disabled={facts.isPending} onClick={() => facts.mutate()}>{facts.isPending ? 'Checking store listings…' : 'Check 60 more store listings now'}</Button>
      {facts.data && <span role="status">Checked {(facts.data as any).play} Google Play and {(facts.data as any).ios} App Store listings.</span>}
      {facts.isError && <span role="alert" className="text-red-600">{facts.error.message}</span>}
      <span>The daily collection also checks up to 200 listings.</span></div>}
    {hasData && <p className="text-xs text-muted">{m.data!.meta.note}</p>}
  </div>;
}
