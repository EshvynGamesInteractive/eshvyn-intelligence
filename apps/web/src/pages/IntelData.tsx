import { useMemo, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, del, post } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { Badge, Button, Card, Input, Kpi, PageHeader, Select } from '@/components/ui';
import { BarList } from '@/components/AdCreativeCard';
import { audienceViews, fmtMoney, fmtN, retailViews, webViews } from '@/lib/intel';

export type Dataset = 'web' | 'audience' | 'retail';
export type Summ = Record<string, any>;
export type Summary = { totals: Summ; daily: (Summ & { date: string })[]; groups: (Summ & { name: string })[]; values: Record<string, string[]>; sources: string[]; range: [string, string] | null; all_rows: number; meta: { note: string } };
type Opts = { group?: string; filters?: Record<string, string>; contains?: Record<string, string[]>; nonempty?: string; start?: string; end?: string };

const COLORS = ['#6366f1', '#14b8a6', '#f59e0b', '#ef4444', '#8b5cf6', '#0ea5e9', '#84cc16', '#ec4899'];

export function useSummary(dataset: Dataset, o: Opts, enabled = true) {
  const filters = JSON.stringify(Object.fromEntries(Object.entries(o.filters || {}).filter(([, v]) => v)));
  const contains = JSON.stringify(o.contains || {});
  return useQuery({ queryKey: ['intel', dataset, o.group, filters, contains, o.nonempty, o.start, o.end], enabled,
    queryFn: () => api<Summary>(`/intel/${dataset}/summary`, { params: { group: o.group, filters, contains, nonempty: o.nonempty, start: o.start, end: o.end } }) });
}

/* ------------------------------------------------------------------ import */
const HELP: Record<Dataset, React.ReactNode> = {
  web: <ol className="list-decimal space-y-1 pl-5 text-muted">
    <li><b>Google Analytics 4:</b> Reports → Acquisition → Traffic acquisition (or Explore → Free form) with Date, Session default channel group, Session source, Device category, Country, Landing page; metrics Sessions, Total users, Views, Key events → Share → Download CSV.</li>
    <li><b>Plausible / Matomo / Cloudflare Web Analytics:</b> export the daily table; columns named visits, visitors, source, device, country are recognized.</li>
    <li>Add a <code>site</code> column, or type the site below if the file covers one domain.</li></ol>,
  audience: <ol className="list-decimal space-y-1 pl-5 text-muted">
    <li><b>GA4 / Firebase:</b> User attributes → Demographic details: pick Age, Gender, Interests, Country, City, Platform; Share → Download CSV (one file per breakdown is fine: the column name tells us the dimension).</li>
    <li><b>Attribution tools (AppsFlyer, Adjust):</b> users by media source / campaign → dimension <code>ad_network</code> or <code>campaign</code>.</li>
    <li><b>Ad platform audience reports (Meta, TikTok, Google Ads):</b> reach and impressions by age/gender/country/campaign.</li>
    <li>Other apps your players use (Play Console peer sets, survey or panel data you hold): dimension <code>other_app</code>.</li></ol>,
  retail: <ol className="list-decimal space-y-1 pl-5 text-muted">
    <li><b>Amazon Ads / Walmart Connect / Instacart / Noon / Daraz:</b> download the daily campaign, product, placement or search-term report.</li>
    <li>Add <code>channel_type</code> = onsite (sponsored products, search, on-site display) or offsite (DSP, social, CTV extensions).</li>
    <li>Spend and sales need a <code>currency</code> column; different currencies are never added together.</li></ol>,
};

export function ImportBox({ dataset, title }: { dataset: Dataset; title: string }) {
  const { user } = useAuth(); const qc = useQueryClient();
  const tpl = useQuery({ queryKey: ['intel-template', dataset], queryFn: () => api<{ csv: string; audience_dimensions: string[] | null }>(`/intel/${dataset}/template`) });
  const [open, setOpen] = useState(false); const [csv, setCsv] = useState(''); const [source, setSource] = useState(''); const [site, setSite] = useState('');
  const [res, setRes] = useState<any>(null); const [confirm, setConfirm] = useState(false);
  const run = useMutation({ mutationFn: (preview: boolean) => post(`/intel/${dataset}/import`, { csv, source, preview, default_site: site }),
    onSuccess: (r: any) => { setRes(r); if (!r.preview) { qc.invalidateQueries({ queryKey: ['intel'] }); setCsv(''); } } });
  const clear = useMutation({ mutationFn: () => del(`/intel/${dataset}/data`), onSuccess: () => { setConfirm(false); qc.invalidateQueries({ queryKey: ['intel'] }); } });
  if (user?.role === 'viewer') return null;
  return <Card className="space-y-3 p-4">
    <Button variant={open ? 'ghost' : 'secondary'} onClick={() => setOpen(!open)}>{open ? 'Hide import' : `⬆ Import ${title}`}</Button>
    {open && <div className="grid gap-5 lg:grid-cols-2">
      <div className="space-y-2 text-sm"><h3 className="font-semibold">Where to get the CSV</h3>{HELP[dataset]}
        <p className="text-muted">Blank cells stay unknown (never zero). Re-importing the same date and dimensions replaces those rows. Don't mix totals and breakdowns in one file.</p>
        {tpl.data && <><p className="font-medium">Template</p><pre className="overflow-x-auto rounded bg-gray-50 p-2 text-xs dark:bg-white/5">{tpl.data.csv}</pre></>}
        {tpl.data?.audience_dimensions && <p className="text-xs text-muted">Dimensions: {tpl.data.audience_dimensions.join(', ')}</p>}</div>
      <div className="space-y-2">
        <Input aria-label="Data source" placeholder="Source, e.g. GA4 property export" value={source} onChange={e => { setSource(e.target.value); setRes(null); }} />
        {dataset === 'web' && <Input aria-label="Site for files without a site column" placeholder="Site (if the file has no site column), e.g. mygame.com" value={site} onChange={e => { setSite(e.target.value); setRes(null); }} />}
        <input aria-label="Choose CSV" type="file" accept=".csv,text/csv" onChange={async e => { const f = e.target.files?.[0]; if (f) { if (f.size > 5_000_000) { setRes({ error: 'File is larger than 5 MB' }); return; } setCsv(await f.text()); setRes(null); } }} />
        <textarea aria-label="CSV" rows={6} className="w-full rounded border bg-panel p-2 font-mono text-xs" placeholder={tpl.data?.csv} value={csv} onChange={e => { setCsv(e.target.value); setRes(null); }} />
        <div className="flex flex-wrap gap-2">
          <Button disabled={!csv.trim() || !source.trim() || run.isPending} onClick={() => run.mutate(true)}>Preview</Button>
          {res?.preview && <Button disabled={run.isPending} onClick={() => run.mutate(false)}>Import {res.rows} rows</Button>}
          {confirm ? <><Button variant="ghost" disabled={clear.isPending} onClick={() => clear.mutate()}>Confirm: delete all imported {title}</Button><Button variant="ghost" onClick={() => setConfirm(false)}>Cancel</Button></>
            : <Button variant="ghost" onClick={() => setConfirm(true)}>Clear imported data</Button>}
        </div>
        {run.isError && <p role="alert" className="text-sm text-red-600">{run.error.message}</p>}
        {res?.error && <p role="alert" className="text-sm text-red-600">{res.error}</p>}
        {res && !res.error && <div role="status" className="text-sm">{res.preview ? 'Preview' : `Imported (${res.new} new, ${res.replaced} replaced)`}: {res.rows} rows · {res.from} → {res.to}
          <div className="mt-1 flex flex-wrap gap-1">{res.columns.map((c: string) => <Badge key={c}>{c}</Badge>)}</div></div>}
      </div></div>}
  </Card>;
}

/* ------------------------------------------------------------------ display helpers */
const RANGES: Record<string, number | null> = { '30': 30, '90': 90, '365': 365, all: null };
export function useRange(range: string, last?: string | null) {
  return useMemo(() => {
    const days = RANGES[range];
    if (!days || !last) return { start: undefined, end: undefined };
    const e = new Date(last); return { start: new Date(e.getTime() - (days - 1) * 86400000).toISOString().slice(0, 10), end: last };
  }, [range, last]);
}

export function SeriesChart({ data, keys, unit }: { data: Summ[]; keys: { key: string; label: string }[]; unit?: string }) {
  const has = data.some(d => keys.some(k => d[k.key] != null));
  if (!has) return <p className="p-6 text-center text-sm text-muted">No values for this metric in the selected range.</p>;
  return <div className="h-72 w-full"><ResponsiveContainer>
    <LineChart data={data} margin={{ top: 10, right: 16, bottom: 0, left: 0 }}>
      <CartesianGrid strokeDasharray="3 3" stroke="currentColor" strokeOpacity={0.1} />
      <XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={(d: string) => String(d).slice(5)} minTickGap={24} />
      <YAxis tick={{ fontSize: 11 }} width={60} reversed={unit === 'rank'} tickFormatter={(v: number) => unit === '%' ? `${v}%` : Number(v).toLocaleString(undefined, { notation: 'compact' })} />
      <Tooltip formatter={(v: any, name: any) => [fmtN(v, unit === 'rank' ? '' : unit, 2), name]} labelStyle={{ color: '#111' }} />
      {keys.length > 1 && <Legend wrapperStyle={{ fontSize: 12 }} />}
      {keys.map((k, i) => <Line key={k.key} type="monotone" dataKey={(d: Summ) => d[k.key]} name={k.label} stroke={COLORS[i % COLORS.length]} strokeWidth={2} dot={false} connectNulls={unit === 'rank'} />)}
    </LineChart></ResponsiveContainer></div>;
}

type Col = { key: string; label: string; unit?: string; money?: boolean };
const COLS: Record<Dataset, Col[]> = {
  web: [{ key: 'visits', label: 'Visits' }, { key: 'users', label: 'Users' }, { key: 'visits_per_user', label: 'Visits / user' }, { key: 'pageviews', label: 'Page views' },
    { key: 'conversions', label: 'Conversions' }, { key: 'conversion_rate', label: 'Conv. rate', unit: '%' }, { key: 'engagement_rate', label: 'Engagement', unit: '%' }],
  audience: [{ key: 'users', label: 'Users' }, { key: 'new_users', label: 'New users' }, { key: 'sessions', label: 'Sessions' }, { key: 'conversions', label: 'Conversions' },
    { key: 'conversion_rate', label: 'Conv. rate', unit: '%' }, { key: 'reach', label: 'Reach' }, { key: 'impressions', label: 'Impressions' }, { key: 'frequency', label: 'Frequency' }, { key: 'revenue', label: 'Revenue', money: true }],
  retail: [{ key: 'impressions', label: 'Impressions' }, { key: 'clicks', label: 'Clicks' }, { key: 'ctr', label: 'CTR', unit: '%' }, { key: 'spend', label: 'Spend', money: true },
    { key: 'sales', label: 'Sales', money: true }, { key: 'roas', label: 'ROAS', money: true }, { key: 'cpc', label: 'CPC', money: true }, { key: 'units', label: 'Units' }],
};
const has = (rows: Summ[], c: Col) => rows.some(r => c.money ? r[c.key] && Object.values(r[c.key]).some(v => v != null) : r[c.key] != null);

export function GroupTable({ dataset, rows, label, extra }: { dataset: Dataset; rows: (Summ & { name: string })[]; label: string; extra?: (r: Summ) => React.ReactNode }) {
  const cols = COLS[dataset].filter(c => has(rows, c));
  if (!rows.length) return <Card className="p-6 text-center text-sm text-muted">No imported rows match this view.</Card>;
  return <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>{label}</th>{cols.map(c => <th key={c.key}>{c.label}</th>)}<th>Share</th><th>Rows</th>{extra && <th />}</tr></thead>
    <tbody>{rows.map(r => <tr key={r.name}><td className="max-w-xs truncate" title={r.name}>{r.name}</td>
      {cols.map(c => <td key={c.key} className="tabular-nums">{c.money ? fmtMoney(r[c.key], c.key === 'roas' ? 2 : 2) : fmtN(r[c.key], c.unit, 2)}</td>)}
      <td className="min-w-28">{r.share_pct != null ? <div><span className="tabular-nums">{fmtN(r.share_pct, '%')}</span><div className="mt-1 h-1.5 rounded bg-gray-100 dark:bg-white/10"><div className="h-1.5 rounded bg-brand-500" style={{ width: `${Math.min(100, r.share_pct)}%` }} /></div></div> : '—'}</td>
      <td className="text-muted">{r.rows}</td>{extra && <td>{extra(r)}</td>}</tr>)}</tbody></table></Card>;
}

function Empty({ dataset, children }: { dataset: Dataset; children?: React.ReactNode }) {
  return <Card className="p-8 text-center"><h2 className="font-semibold">No {dataset === 'web' ? 'web analytics' : dataset === 'audience' ? 'audience data' : 'retail media reports'} imported yet</h2>
    <p className="mt-2 text-sm text-muted">Use the import box above. {children}</p></Card>;
}

function Controls({ s, range, setRange, pick }: { s?: Summary; range: string; setRange: (v: string) => void; pick?: { dim: string; label: string; value: string; set: (v: string) => void } }) {
  return <Card className="flex flex-wrap items-center gap-2 p-3">
    {pick && <Select aria-label={pick.label} value={pick.value} onChange={e => pick.set(e.target.value)}><option value="">All {pick.label.toLowerCase()}</option>{(s?.values[pick.dim] ?? []).map(v => <option key={v} value={v}>{v}</option>)}</Select>}
    <Select aria-label="Date range" value={range} onChange={e => setRange(e.target.value)}><option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="365">Last 365 days</option><option value="all">All data</option></Select>
    <span className="ml-auto flex items-center gap-2 text-xs text-muted"><Badge tone="violet">First-party</Badge>{s?.sources.join(', ') || 'No imports'}{s?.range ? ` · ${s.range[0]} → ${s.range[1]}` : ''}</span>
  </Card>;
}

function useParamState(key: string) {
  const [params, setParams] = useSearchParams();
  return [params.get(key) || '', (v: string) => { const p = new URLSearchParams(params); v ? p.set(key, v) : p.delete(key); setParams(p, { replace: true }); }] as const;
}

/* ------------------------------------------------------------------ WEB */
type Site = { id: number; domain: string; kind: string; rank: number | null; rank_date: string | null; rank_change_28d: number | null; ranks: { date: string; rank: number }[]; rank_error: string; fetched_at: string | null; imported: { rows: number; visits: number | null; users: number | null; from: string; to: string } | null };

function useSites() {
  return useQuery({ queryKey: ['intel', 'websites'], queryFn: () => api<{ data: Site[]; untracked_imported: any[]; meta: { source: string; note: string } }>('/intel/websites') });
}

function SiteManager() {
  const { user } = useAuth(); const qc = useQueryClient(); const sites = useSites();
  const [domain, setDomain] = useState(''); const [kind, setKind] = useState('competitor');
  const inv = () => qc.invalidateQueries({ queryKey: ['intel', 'websites'] });
  const add = useMutation({ mutationFn: () => post('/intel/websites', { domain, kind }), onSuccess: () => { setDomain(''); inv(); } });
  const refresh = useMutation({ mutationFn: (id: number) => post(`/intel/websites/${id}/refresh`), onSuccess: inv });
  const remove = useMutation({ mutationFn: (id: number) => del(`/intel/websites/${id}`), onSuccess: inv });
  const rows = sites.data?.data ?? [];
  return <div className="space-y-4">
    {user?.role !== 'viewer' && <Card className="p-4"><form className="flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); add.mutate(); }}>
      <Input aria-label="Website domain" className="max-w-xs" placeholder="Domain, e.g. rivalgames.com" value={domain} onChange={e => setDomain(e.target.value)} required />
      <Select aria-label="Website kind" value={kind} onChange={e => setKind(e.target.value)}><option value="competitor">Competitor</option><option value="own">My website</option></Select>
      <Button disabled={add.isPending}>{add.isPending ? 'Adding…' : 'Track website'}</Button></form>
      {add.isError && <p role="alert" className="mt-2 text-sm text-red-600">{add.error.message}</p>}</Card>}
    <Card className="p-4 text-sm text-muted">{sites.data?.meta.source}. {sites.data?.meta.note}</Card>
    <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Website</th><th>Yours?</th><th>Tranco rank</th><th>Change, 28 days</th><th>Imported visits</th><th>Imported users</th><th>Data</th><th /></tr></thead><tbody>
      {rows.map(s => <tr key={s.id}><td><Link className="underline" to={`/web/overview?site=${s.domain}`}>{s.domain}</Link></td>
        <td>{s.kind === 'own' ? <Badge tone="teal">Yours</Badge> : <Badge>Competitor</Badge>}</td>
        <td>{s.rank ? <span title={s.rank_date || ''}>#{s.rank.toLocaleString()}</span> : <span className="text-muted">{s.rank_error || 'Not ranked'}</span>}</td>
        <td className={s.rank_change_28d == null ? '' : s.rank_change_28d > 0 ? 'text-emerald-600' : s.rank_change_28d < 0 ? 'text-red-600' : ''}>{s.rank_change_28d == null ? '—' : `${s.rank_change_28d > 0 ? '▲' : s.rank_change_28d < 0 ? '▼' : ''} ${Math.abs(s.rank_change_28d).toLocaleString()}`}</td>
        <td>{s.imported ? fmtN(s.imported.visits, '', 0) : s.kind === 'own' ? <span className="text-muted">Import analytics</span> : <span className="text-muted" title="Visits of sites you don't own are not estimated">Not available</span>}</td>
        <td>{fmtN(s.imported?.users, '', 0)}</td><td className="text-xs text-muted">{s.imported ? `${s.imported.from} → ${s.imported.to}` : '—'}</td>
        <td className="whitespace-nowrap">{user?.role !== 'viewer' && <><Button variant="ghost" disabled={refresh.isPending} onClick={() => refresh.mutate(s.id)}>Refresh</Button><Button variant="ghost" onClick={() => remove.mutate(s.id)}>Remove</Button></>}</td></tr>)}
      {(sites.data?.untracked_imported ?? []).map((u: any) => <tr key={u.domain}><td><Link className="underline" to={`/web/overview?site=${u.domain}`}>{u.domain}</Link></td><td><Badge tone="teal">Imported</Badge></td><td className="text-muted">Track it for a rank</td><td>—</td><td>{fmtN(u.visits, '', 0)}</td><td>{fmtN(u.users, '', 0)}</td><td className="text-xs text-muted">{u.from} → {u.to}</td><td /></tr>)}
    </tbody></table>{!rows.length && !sites.data?.untracked_imported.length && <p className="p-5 text-sm text-muted">Track your website and competitors' websites above, or import your analytics.</p>}</Card>
  </div>;
}

function RankCompare() {
  const sites = useSites(); const rows = sites.data?.data ?? [];
  const data = useMemo(() => {
    const m: Record<string, Summ> = {};
    rows.forEach(s => s.ranks.forEach(r => { (m[r.date] ||= { date: r.date })[s.domain] = r.rank; }));
    return Object.values(m).sort((a, b) => a.date.localeCompare(b.date));
  }, [rows]);
  if (!rows.length) return <SiteManager />;
  return <div className="space-y-4">
    <Card className="p-5"><h2 className="mb-1 font-semibold">Tranco rank over time</h2><p className="mb-3 text-sm text-muted">Lower is more popular. Ranks are the public research list, refreshed when you press Refresh; history grows with each refresh.</p>
      <SeriesChart data={data} keys={rows.filter(s => s.ranks.length).map(s => ({ key: s.domain, label: s.domain }))} unit="rank" /></Card>
    <SiteManager />
  </div>;
}

function WebVsApp({ site }: { site: string }) {
  const ctx = useQuery({ queryKey: ['intel', 'audience-ctx'], queryFn: () => api<{ own_apps: { id: number; name: string }[] }>('/intel/audience/context') });
  const [app, setApp] = useState('');
  const appId = app || String(ctx.data?.own_apps[0]?.id ?? '');
  const q = useQuery({ queryKey: ['intel', 'web-vs-app', site, appId], enabled: !!site && !!appId, queryFn: () => api<any>('/intel/web/compare-app', { params: { site, app_id: appId } }) });
  if (!site) return <Card className="p-6 text-sm text-muted">Pick one of your imported sites above.</Card>;
  if (!ctx.data?.own_apps.length) return <Card className="p-6 text-sm">Add your game in <Link className="underline" to="/my-apps">My Applications</Link> and import its usage in <Link className="underline" to="/usage/overview">Usage Intelligence</Link> to compare.</Card>;
  return <div className="space-y-4">
    <Card className="flex flex-wrap items-center gap-2 p-3"><span className="text-sm">Compare {site} with</span><Select aria-label="Your app" value={appId} onChange={e => setApp(e.target.value)}>{ctx.data.own_apps.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}</Select></Card>
    {q.data && <><div className="grid grid-cols-2 gap-4 lg:grid-cols-3"><Kpi label="Days with both" value={q.data.overlap_days} /><Kpi label="Web share of daily reach" value={fmtN(q.data.web_share_pct, '%')} hint="Web users ÷ (web users + app DAU)" provenance="first_party" /></div>
      <Card className="p-5"><SeriesChart data={q.data.series} keys={[{ key: 'web_users', label: 'Web users' }, { key: 'web_visits', label: 'Web visits' }, { key: 'app_dau', label: 'App DAU' }, { key: 'app_new_users', label: 'App new users' }]} /></Card>
      <p className="text-xs text-muted">{q.data.meta.note}</p></>}
  </div>;
}

function Growth({ s }: { s: Summary }) {
  const by = (len: number) => {
    const m: Record<string, number> = {};
    s.daily.forEach(d => { if (d.visits != null) { const k = d.date.slice(0, len); m[k] = (m[k] || 0) + d.visits; } });
    const rows = Object.entries(m).sort();
    return rows.map(([k, v], i) => ({ period: k, visits: v, change: i ? (v - rows[i - 1][1]) / (rows[i - 1][1] || NaN) * 100 : null }));
  };
  const months = by(7);
  return <div className="space-y-4">
    <Card className="p-5"><h2 className="mb-3 font-semibold">Daily visits</h2><SeriesChart data={s.daily} keys={[{ key: 'visits', label: 'Visits' }, { key: 'users', label: 'Users' }]} /></Card>
    <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Month</th><th>Visits</th><th>Change vs previous month</th></tr></thead><tbody>
      {months.map(m => <tr key={m.period}><td>{m.period}</td><td>{fmtN(m.visits, '', 0)}</td><td className={m.change == null ? '' : m.change >= 0 ? 'text-emerald-600' : 'text-red-600'}>{m.change == null || !isFinite(m.change) ? '—' : `${m.change >= 0 ? '+' : ''}${fmtN(m.change, '%')}`}</td></tr>)}
    </tbody></table><p className="p-3 text-xs text-muted">Partial months (first and last) compare fewer days; check the date range above.</p></Card>
    <RankCompare />
  </div>;
}

const WEB_SLICES: Record<string, { group: string; contains?: Record<string, string[]>; nonempty?: string; label: string; explain: string; chart?: { key: string; label: string; unit?: string }[] }> = {
  visits: { group: 'channel', label: 'Channel', explain: 'Sessions on your site per day, from your analytics. Competitor visits are not estimated; use the Tranco rank for them.', chart: [{ key: 'visits', label: 'Visits' }] },
  visitors: { group: 'country', label: 'Country', explain: 'Users per day as reported by your analytics. Daily users can’t be added into a monthly unique count; totals here are sums of daily users.', chart: [{ key: 'users', label: 'Users' }, { key: 'new_users', label: 'New users' }] },
  'visits-per-user': { group: 'channel', label: 'Channel', explain: 'Visits ÷ users on rows that report both.', chart: [{ key: 'visits_per_user', label: 'Visits per user' }] },
  mobile: { group: 'channel', label: 'Channel', contains: { device: ['mobile'] }, explain: 'Rows whose device category is mobile.', chart: [{ key: 'visits', label: 'Mobile visits' }] },
  desktop: { group: 'channel', label: 'Channel', contains: { device: ['desktop'] }, explain: 'Rows whose device category is desktop.', chart: [{ key: 'visits', label: 'Desktop visits' }] },
  referrals: { group: 'source', label: 'Referring source', contains: { channel: ['referral'] }, explain: 'Sessions your analytics put in the Referral channel, by referring source.', chart: [{ key: 'visits', label: 'Referral visits' }] },
  organic: { group: 'source', label: 'Search engine', contains: { channel: ['organic'] }, explain: 'Organic Search channel by source (google, bing...). Keyword-level data lives in Search Console.', chart: [{ key: 'visits', label: 'Organic visits' }] },
  paid: { group: 'source', label: 'Source', contains: { channel: ['paid', 'cpc', 'ppc'] }, explain: 'Paid Search / CPC channels by source.', chart: [{ key: 'visits', label: 'Paid search visits' }] },
  geography: { group: 'country', label: 'Country', explain: 'Visits by country.', chart: [{ key: 'visits', label: 'Visits' }] },
  conversions: { group: 'landing_page', label: 'Landing page', explain: 'Conversions (key events) by the page a visit started on, and by channel below. Full multi-step paths need a path exploration export; this is first-touch page and last-click channel.', chart: [{ key: 'conversions', label: 'Conversions' }, { key: 'conversion_rate', label: 'Conversion rate', unit: '%' }] },
  'ai-referrals': { group: 'ai_platform', label: 'AI assistant', nonempty: 'ai_platform', explain: 'Visits whose referrer is an AI assistant (chatgpt.com, perplexity.ai, gemini.google.com, copilot.microsoft.com, claude.ai, deepseek.com...).', chart: [{ key: 'visits', label: 'AI referral visits' }] },
};

export function Web() {
  const { section = 'explorer' } = useParams();
  const [site, setSite] = useParamState('site'); const [range, setRange] = useState('90');
  const base = useSummary('web', { group: 'site' });
  const { start, end } = useRange(range, base.data?.range?.[1]);
  const slice = WEB_SLICES[section];
  const filters = { site };
  const s = useSummary('web', { group: slice?.group ?? (section === 'overview' ? 'channel' : 'site'), filters, contains: slice?.contains, nonempty: slice?.nonempty, start, end });
  const devices = useSummary('web', { group: 'device', filters, start, end }, section === 'overview');
  const channels = useSummary('web', { group: 'channel', filters, contains: slice?.contains, start, end }, section === 'conversions');
  const t = s.data?.totals ?? {};
  const noData = base.data && base.data.all_rows === 0;
  return <div className="space-y-5">
    <PageHeader title={webViews[section] || 'Web Intelligence'} subtitle="Your own websites' analytics, plus the public Tranco popularity rank for any site you follow" />
    {!['explorer', 'compare'].includes(section) && <ImportBox dataset="web" title="web analytics" />}
    {section === 'explorer' && <><ImportBox dataset="web" title="web analytics" /><SiteManager /></>}
    {section === 'compare' && <RankCompare />}
    {!['explorer', 'compare'].includes(section) && <>
      <Controls s={base.data} range={range} setRange={setRange} pick={{ dim: 'site', label: 'Sites', value: site, set: setSite }} />
      {noData && <Empty dataset="web">Competitor sites: track them in <Link className="underline" to="/web/explorer">Website Explorer</Link> for their public rank.</Empty>}
      {s.isError && <Card className="p-5"><p role="alert">{s.error.message}</p></Card>}
      {section === 'web-vs-app' && <WebVsApp site={site || base.data?.values.site[0] || ''} />}
      {s.data && !noData && section !== 'web-vs-app' && <>
        {slice && <Card className="p-4 text-sm text-muted">{slice.explain}</Card>}
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
          <Kpi label="Visits" value={fmtN(t.visits, '', 0)} hint={`${t.visits_rows ?? 0} rows`} provenance="first_party" />
          <Kpi label="Users (sum of daily)" value={fmtN(t.users, '', 0)} provenance="first_party" />
          <Kpi label="Visits per user" value={fmtN(t.visits_per_user, '', 2)} hint={`${t.visits_per_user_rows ?? 0} paired rows`} />
          <Kpi label="Conversions" value={fmtN(t.conversions, '', 0)} />
          <Kpi label="Conversion rate" value={fmtN(t.conversion_rate, '%', 2)} />
        </div>
        {section === 'growth' ? <Growth s={s.data} /> : <>
          <Card className="p-5"><SeriesChart data={s.data.daily} keys={slice?.chart ?? [{ key: 'visits', label: 'Visits' }, { key: 'users', label: 'Users' }]} unit={slice?.chart?.[0]?.unit} /></Card>
          {section === 'overview' && <div className="grid gap-4 lg:grid-cols-2">
            <Card className="p-5"><h2 className="mb-3 font-semibold">Channel mix</h2><BarList rows={s.data.groups.filter(g => g.visits).map(g => ({ name: `${g.name} · ${fmtN(g.share_pct, '%')}`, value: Math.round(g.visits) }))} /></Card>
            <Card className="p-5"><h2 className="mb-3 font-semibold">Devices</h2><BarList rows={(devices.data?.groups ?? []).filter(g => g.visits).map(g => ({ name: `${g.name} · ${fmtN(g.share_pct, '%')}`, value: Math.round(g.visits) }))} /></Card></div>}
          <GroupTable dataset="web" rows={s.data.groups} label={slice?.label ?? (section === 'overview' ? 'Channel' : 'Site')} />
          {section === 'conversions' && channels.data && <><h2 className="font-semibold">By channel (last click)</h2><GroupTable dataset="web" rows={channels.data.groups} label="Channel" /></>}
        </>}
        <p className="text-xs text-muted">{s.data.meta.note}</p>
      </>}
    </>}
  </div>;
}

/* ------------------------------------------------------------------ AUDIENCE */
const AUD: Record<string, { dims: string[]; label: string; explain: string }> = {
  demographics: { dims: ['age', 'gender'], label: 'Segment', explain: 'Age and gender of your users, as reported by GA4/Firebase (Google signals) or ad platforms. Only consented, thresholded users are counted.' },
  interests: { dims: ['interest'], label: 'Interest', explain: 'Affinity / in-market categories from your analytics.' },
  segments: { dims: ['segment'], label: 'Audience', explain: 'Audiences you defined in your analytics (e.g. purchasers, whales, lapsed players).' },
  'cross-app': { dims: ['other_app'], label: 'Other app', explain: 'Other apps your players also use, from data you hold (peer-set reports, surveys, a consented panel).' },
  'cross-platform': { dims: ['platform', 'device'], label: 'Platform', explain: 'Your users split by platform (Android, iOS, web) and device.' },
  'ad-exposure': { dims: ['ad_network', 'campaign'], label: 'Network / campaign', explain: 'Users acquired through each ad network or campaign, from your attribution tool.' },
  geography: { dims: ['country', 'region', 'city'], label: 'Place', explain: 'Your users by country, region and city.' },
  campaigns: { dims: ['campaign'], label: 'Campaign', explain: 'Users, conversions and revenue per campaign audience.' },
};

function AudienceDim({ dim, property, start, end, label, extra }: { dim: string; property: string; start?: string; end?: string; label: string; extra?: (r: Summ) => React.ReactNode }) {
  const s = useSummary('audience', { group: 'segment', filters: { dimension: dim, property }, start, end });
  if (!s.data || !s.data.groups.length) return null;
  return <div className="space-y-3"><h2 className="font-semibold capitalize">{dim.replace('_', ' ')}</h2>
    <div className="grid gap-4 lg:grid-cols-2"><Card className="p-5"><BarList rows={s.data.groups.filter(g => g.users).slice(0, 15).map(g => ({ name: `${g.name} · ${fmtN(g.share_pct, '%')}`, value: Math.round(g.users) }))} empty="No user counts in this breakdown" /></Card>
      <GroupTable dataset="audience" rows={s.data.groups} label={label} extra={extra} /></div></div>;
}

export function Audience() {
  const { section = 'overview' } = useParams();
  const [property, setProperty] = useParamState('property'); const [range, setRange] = useState('all');
  const base = useSummary('audience', { group: 'dimension' });
  const { start, end } = useRange(range, base.data?.range?.[1]);
  const byDim = useSummary('audience', { group: 'dimension', filters: { property }, start, end });
  const ctx = useQuery({ queryKey: ['intel', 'audience-ctx'], queryFn: () => api<{ own: string[]; competitors: string[] }>('/intel/audience/context') });
  const other = useSummary('audience', { group: 'segment', filters: { dimension: 'other_app', property }, start, end }, ['overlap', 'competitors'].includes(section));
  const reach = useSummary('audience', { group: 'property', start, end }, section === 'reach');
  const reachCamp = useSummary('audience', { group: 'segment', filters: { dimension: 'campaign', property }, start, end }, section === 'reach');
  const cfg = AUD[section];
  const noData = base.data && base.data.all_rows === 0;
  const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, '');
  const comp = new Set((ctx.data?.competitors ?? []).map(norm)); const own = new Set((ctx.data?.own ?? []).map(norm));
  const overlapRows = (other.data?.groups ?? []).filter(g => section === 'overlap' ? own.has(norm(g.name)) || (base.data?.values.property ?? []).some(p => norm(p) === norm(g.name)) : comp.has(norm(g.name)));
  return <div className="space-y-5">
    <PageHeader title={audienceViews[section] || 'Audience Intelligence'} subtitle="Who your players are, from your own analytics, attribution and ad platform exports" />
    <ImportBox dataset="audience" title="audience breakdowns" />
    <Controls s={base.data} range={range} setRange={setRange} pick={{ dim: 'property', label: 'Apps / sites', value: property, set: setProperty }} />
    {noData && <Empty dataset="audience">Competitors' audiences are not estimated: they need a consented panel or licensed data.</Empty>}
    {!noData && cfg && <><Card className="p-4 text-sm text-muted">{cfg.explain}</Card>{cfg.dims.map(d => <AudienceDim key={d} dim={d} property={property} start={start} end={end} label={cfg.label} />)}
      {byDim.data && !byDim.data.groups.some(g => cfg.dims.includes(g.name)) && <Card className="p-6 text-sm text-muted">No rows with dimension {cfg.dims.join(' / ')} yet. Import a breakdown export that includes it.</Card>}</>}
    {!noData && section === 'overview' && byDim.data && <>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4"><Kpi label="Breakdowns imported" value={byDim.data.groups.length} /><Kpi label="Apps / sites" value={base.data?.values.property.length ?? 0} /><Kpi label="Rows" value={fmtN(byDim.data.totals.rows, '', 0)} provenance="first_party" /><Kpi label="Data range" value={byDim.data.range ? `${byDim.data.range[0]} → ${byDim.data.range[1]}` : '—'} /></div>
      <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Breakdown</th><th>Rows</th><th>Users counted</th><th>Dates</th><th /></tr></thead><tbody>
        {byDim.data.groups.map(g => <tr key={g.name}><td className="capitalize">{g.name.replace('_', ' ')}</td><td>{g.rows}</td><td>{fmtN(g.users, '', 0)}</td><td className="text-xs text-muted">{g.first} → {g.last}</td>
          <td><Link className="underline" to={`/audience/${({ age: 'demographics', gender: 'demographics', interest: 'interests', segment: 'segments', other_app: 'cross-app', platform: 'cross-platform', device: 'cross-platform', ad_network: 'ad-exposure', campaign: 'campaigns', country: 'geography', region: 'geography', city: 'geography' } as Record<string, string>)[g.name] || 'overview'}`}>Open</Link></td></tr>)}
      </tbody></table></Card>
      <p className="text-xs text-muted">Each breakdown counts the same users again (age rows and gender rows describe one population), so breakdowns are never added together.</p></>}
    {!noData && (section === 'overlap' || section === 'competitors') && <>
      <Card className="p-4 text-sm text-muted">{section === 'overlap' ? 'Share of your users who also use your other apps (rows with dimension other_app whose segment is one of your apps). Exact overlap between apps needs a shared user ID; this uses the counts you imported.' : 'Rows with dimension other_app whose segment matches a tracked competitor: how many of your users also play that competitor. The competitor’s own audience is not estimated.'}</Card>
      <GroupTable dataset="audience" rows={overlapRows} label={section === 'overlap' ? 'Your other app' : 'Competitor'} />
      {!overlapRows.length && <p className="text-sm text-muted">{section === 'competitors' ? <>Track competitors in <Link className="underline" to="/competitors">Tracked Competitors</Link> and import other_app rows naming them.</> : 'Import other_app rows naming your other apps.'}</p>}</>}
    {!noData && section === 'reach' && reach.data && <>
      <Card className="p-4 text-sm text-muted">Reach = unique people who saw your ads, impressions = times shown, frequency = impressions ÷ reach (rows with both). Reach from different days or campaigns overlaps, so sums are an upper bound.</Card>
      <GroupTable dataset="audience" rows={reach.data.groups} label="App / site" />
      {reachCamp.data && reachCamp.data.groups.length > 0 && <><h2 className="font-semibold">By campaign</h2><GroupTable dataset="audience" rows={reachCamp.data.groups} label="Campaign" /></>}</>}
  </div>;
}

/* ------------------------------------------------------------------ RETAIL */
const RET: Record<string, { group: string; filters?: Record<string, string>; nonempty?: string; label: string; explain: string }> = {
  overview: { group: 'retailer', label: 'Retailer', explain: 'Your retail media results across retailers.' },
  retailers: { group: 'retailer', label: 'Retailer', explain: 'Each retailer media network you ran on.' },
  brands: { group: 'brand', label: 'Brand', explain: 'Brands in your reports (yours, and any competitor brands a retailer shares in share-of-voice or category reports).' },
  products: { group: 'product', label: 'Product', explain: 'Sponsored product (SKU/ASIN) performance.' },
  creatives: { group: 'creative', label: 'Creative', explain: 'Performance per creative or ad name.' },
  onsite: { group: 'placement', label: 'Placement', filters: { channel_type: 'onsite' }, explain: 'On the retailer’s own site/app: sponsored products, sponsored brands, search and on-site display.' },
  offsite: { group: 'placement', label: 'Placement', filters: { channel_type: 'offsite' }, explain: 'Retailer data used off the retailer’s site: DSP, social, CTV and partner sites.' },
  'co-branded': { group: 'co_brand', label: 'Partner brand', nonempty: 'co_brand', explain: 'Rows with a co_brand: joint campaigns with a partner brand.' },
  search: { group: 'search_term', label: 'Search term', explain: 'Shopper search terms that triggered your ads, with CTR and ROAS.' },
};

export function Retail() {
  const { section = 'overview' } = useParams();
  const [retailer, setRetailer] = useParamState('retailer'); const [range, setRange] = useState('90');
  const base = useSummary('retail', { group: 'retailer' });
  const { start, end } = useRange(range, base.data?.range?.[1]);
  const cfg = RET[section];
  const s = useSummary('retail', { group: cfg?.group ?? 'brand', filters: { ...(cfg?.filters || {}), retailer }, nonempty: cfg?.nonempty, start, end });
  const [brands, setBrands] = useState<string[]>([]);
  const t = s.data?.totals ?? {};
  const noData = base.data && base.data.all_rows === 0;
  return <div className="space-y-5">
    <PageHeader title={retailViews[section] || 'Retail Media'} subtitle="Retail media network reports you receive (Amazon Ads, Walmart Connect, Instacart, Noon, Daraz...)" />
    <ImportBox dataset="retail" title="retail media reports" />
    <Controls s={base.data} range={range} setRange={setRange} pick={{ dim: 'retailer', label: 'Retailers', value: retailer, set: setRetailer }} />
    {noData && <Empty dataset="retail">Retailers share competitor data only through their own share-of-voice reports; nothing is estimated here.</Empty>}
    {s.data && !noData && <>
      {cfg && <Card className="p-4 text-sm text-muted">{cfg.explain}</Card>}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <Kpi label="Impressions" value={fmtN(t.impressions, '', 0)} provenance="first_party" /><Kpi label="Clicks" value={fmtN(t.clicks, '', 0)} />
        <Kpi label="CTR" value={fmtN(t.ctr, '%', 2)} hint={`${t.ctr_rows ?? 0} paired rows`} /><Kpi label="Spend" value={fmtMoney(t.spend)} /><Kpi label="ROAS" value={fmtMoney(t.roas)} hint="Sales ÷ spend, same currency, rows with both" />
      </div>
      {section === 'sov' ? <SovRetail retailer={retailer} start={start} end={end} />
        : section === 'compare' ? <BrandCompare all={base.data?.values.brand ?? []} picked={brands} setPicked={setBrands} retailer={retailer} start={start} end={end} />
        : <><Card className="p-5"><SeriesChart data={s.data.daily} keys={[{ key: 'impressions', label: 'Impressions' }, { key: 'clicks', label: 'Clicks' }]} /></Card>
          <GroupTable dataset="retail" rows={s.data.groups} label={cfg?.label ?? 'Brand'} /></>}
      <p className="text-xs text-muted">{s.data.meta.note}</p></>}
  </div>;
}

function SovRetail({ retailer, start, end }: { retailer: string; start?: string; end?: string }) {
  const s = useSummary('retail', { group: 'brand', filters: { retailer }, start, end });
  const terms = useSummary('retail', { group: 'search_term', filters: { retailer }, start, end });
  return <div className="space-y-4">
    <Card className="p-4 text-sm text-muted">Share of voice = each brand’s share of impressions in your imported reports{retailer ? ` on ${retailer}` : ''}. It includes competitor brands only when the retailer’s report lists them.</Card>
    <Card className="p-5"><BarList rows={(s.data?.groups ?? []).filter(g => g.impressions).map(g => ({ name: `${g.name} · ${fmtN(g.share_pct, '%')}`, value: Math.round(g.impressions) }))} empty="No impressions imported" /></Card>
    {terms.data && terms.data.groups.length > 0 && <><h2 className="font-semibold">Search terms by impressions</h2><GroupTable dataset="retail" rows={terms.data.groups.slice(0, 50)} label="Search term" /></>}
  </div>;
}

function BrandCompare({ all, picked, setPicked, retailer, start, end }: { all: string[]; picked: string[]; setPicked: (v: string[]) => void; retailer: string; start?: string; end?: string }) {
  const s = useSummary('retail', { group: 'brand', filters: { retailer }, start, end });
  const rows = (s.data?.groups ?? []).filter(g => !picked.length || picked.includes(g.name));
  return <div className="space-y-4">
    <Card className="flex flex-wrap gap-2 p-3">{all.map(b => <label key={b} className="flex items-center gap-1 text-sm"><input type="checkbox" checked={picked.includes(b)} onChange={e => setPicked(e.target.checked ? [...picked, b].slice(0, 6) : picked.filter(x => x !== b))} />{b}</label>)}{!all.length && <span className="text-sm text-muted">No brands imported.</span>}</Card>
    <GroupTable dataset="retail" rows={rows} label="Brand" />
  </div>;
}
