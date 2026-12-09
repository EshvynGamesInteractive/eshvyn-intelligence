import { useEffect, useMemo, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, del, post } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { usageViews, seriesViews } from '@/lib/usage';
import { Badge, Button, Card, Input, Kpi, PageHeader, Select } from '@/components/ui';
import { BarList } from '@/components/AdCreativeCard';

type UApp = { id: number; name: string; store: string; icon_url: string; rows: number; from: string | null; to: string | null };
type Day = Record<string, any> & { date: string };
type Summary = Record<string, number | string | null>;
type Metrics = { app: { name: string }; series: Day[]; summary: Summary; growth: any; geography: any[]; metros: any[]; countries: string[]; sources: string[]; meta: { note: string } };
type BaseRow = { id: number; name: string; icon_url: string; store: string; kind: string; genre: string; install_counter: number | null; installs_30d: number | null; installs_30d_reason: string | null; by_month: { month: string; installs: number; days_covered: number }[]; as_of: string | null; genre_apps: number; genre_installs: number | null; genre_share_pct: number | null };

const n = (v: any, unit = '', digits = 1) => v == null || v === '' ? '—' : `${Number(v).toLocaleString(undefined, { maximumFractionDigits: digits })}${unit === '%' ? '%' : unit ? ' ' + unit : ''}`;
const RANGES: Record<string, number | null> = { '30': 30, '90': 90, '180': 180, '365': 365, all: null };
const TARGETS: [string, string, string][] = [['dau_mau', 'DAU/MAU', '%'], ['ret_d1', 'D1 retention', '%'], ['ret_d7', 'D7 retention', '%'], ['ret_d14', 'D14 retention', '%'], ['ret_d30', 'D30 retention', '%'], ['session_minutes', 'Session length', 'min'], ['sessions_per_user', 'Sessions / user', ''], ['minutes_per_user', 'Minutes / user', 'min']];

export function Chart({ data, keys, unit, target, bench }: { data: Day[]; keys: { key: string; label: string; color: string }[]; unit?: string; target?: number | null; bench?: { value: number; label: string } | null }) {
  const has = data.some(d => keys.some(k => d[k.key] != null));
  if (!has) return <p className="p-6 text-center text-sm text-muted">No values for this metric in the selected range. Import a CSV that includes it.</p>;
  return <div className="h-72 w-full"><ResponsiveContainer>
    <LineChart data={data} margin={{ top: 10, right: 16, bottom: 0, left: 0 }}>
      <CartesianGrid strokeDasharray="3 3" stroke="currentColor" strokeOpacity={0.1} />
      <XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={(d: string) => d.slice(5)} minTickGap={24} />
      <YAxis tick={{ fontSize: 11 }} width={56} tickFormatter={(v: number) => unit === '%' ? `${v}%` : Number(v).toLocaleString(undefined, { notation: 'compact' })} />
      <Tooltip formatter={(v: any, name: any) => [n(v, unit, 2), name]} labelStyle={{ color: '#111' }} />
      {target != null && <ReferenceLine y={target} stroke="#f59e0b" strokeDasharray="4 4" label={{ value: 'Target', fontSize: 11, fill: '#b45309' }} />}
      {bench && <ReferenceLine y={bench.value} stroke="#64748b" strokeDasharray="6 3" label={{ value: bench.label, fontSize: 11, fill: '#475569', position: 'insideTopRight' }} />}
      {keys.map(k => <Line key={k.key} type="monotone" dataKey={k.key} name={k.label} stroke={k.color} strokeWidth={2} dot={false} connectNulls={false} />)}
    </LineChart>
  </ResponsiveContainer></div>;
}

function ImportPanel({ app, open, setOpen }: { app: UApp; open: boolean; setOpen: (v: boolean) => void }) {
  const qc = useQueryClient();
  const tpl = useQuery({ queryKey: ['usage-template'], queryFn: () => api<{ csv: string; notes: string[] }>('/usage/template') });
  const [csv, setCsv] = useState(''); const [source, setSource] = useState('GameAnalytics export');
  const [result, setResult] = useState<any>(null); const [confirmClear, setConfirmClear] = useState(false);
  const run = useMutation({ mutationFn: (preview: boolean) => post(`/usage/${app.id}/import`, { csv, source, preview }),
    onSuccess: (r: any) => { setResult(r); if (!r.preview) { qc.invalidateQueries({ queryKey: ['usage'] }); setCsv(''); } } });
  const clear = useMutation({ mutationFn: () => del(`/usage/${app.id}/data`), onSuccess: () => { setConfirmClear(false); setResult(null); qc.invalidateQueries({ queryKey: ['usage'] }); } });
  return <Card className="p-4 space-y-3">
    <div className="flex flex-wrap items-center gap-2"><Button variant={open ? 'ghost' : 'secondary'} onClick={() => setOpen(!open)}>{open ? 'Hide import' : '⬆ Import usage data'}</Button>
      <span className="text-sm text-muted">{app.rows ? `${app.rows.toLocaleString()} rows imported · ${app.from} → ${app.to}` : 'No usage data imported yet for this game.'}</span></div>
    {open && <div className="grid gap-5 lg:grid-cols-2">
      <div className="space-y-2 text-sm">
        <h3 className="font-semibold">How to get the CSV</h3>
        <ol className="list-decimal space-y-1 pl-5 text-muted">
          <li><b>GameAnalytics:</b> Dashboard → Explore / Overview, choose metrics (DAU, MAU, New users, Sessions, Avg session length, Retention), set day granularity, Export CSV.</li>
          <li><b>Firebase / GA4:</b> Reports → Engagement or Retention → Share → Download CSV, or a BigQuery export.</li>
          <li><b>Play Console:</b> Statistics → choose Active users / Retained installers → Export CSV.</li>
        </ol>
        <p className="text-muted">Column names from these tools are recognized automatically. Add a <code>country</code> column for Geographic Usage and a <code>city</code> column for Metro Usage. Blank cells stay unknown (never zero).</p>
        {tpl.data && <><p className="font-medium">Template</p><pre className="overflow-x-auto rounded bg-gray-50 p-2 text-xs dark:bg-white/5">{tpl.data.csv}</pre></>}
      </div>
      <div className="space-y-2">
        <Input aria-label="Data source" value={source} onChange={e => { setSource(e.target.value); setResult(null); }} placeholder="Source, e.g. GameAnalytics export" />
        <input aria-label="Choose usage CSV" type="file" accept=".csv,text/csv" onChange={async e => { const f = e.target.files?.[0]; if (f) { if (f.size > 3_000_000) { setResult({ error: 'File is larger than 3 MB' }); return; } setCsv(await f.text()); setResult(null); } }} />
        <textarea aria-label="Usage CSV" rows={6} className="w-full rounded border bg-panel p-2 font-mono text-xs" placeholder={tpl.data?.csv} value={csv} onChange={e => { setCsv(e.target.value); setResult(null); }} />
        <div className="flex flex-wrap gap-2">
          <Button disabled={!csv.trim() || run.isPending} onClick={() => run.mutate(true)}>Preview</Button>
          {result?.preview && <Button disabled={run.isPending} onClick={() => run.mutate(false)}>Import {result.rows} rows</Button>}
          {app.rows > 0 && (confirmClear ? <><Button variant="ghost" disabled={clear.isPending} onClick={() => clear.mutate()}>Confirm: delete all imported usage for {app.name}</Button><Button variant="ghost" onClick={() => setConfirmClear(false)}>Cancel</Button></>
            : <Button variant="ghost" onClick={() => setConfirmClear(true)}>Clear imported data</Button>)}
        </div>
        {run.isError && <p role="alert" className="text-sm text-red-600">{run.error.message}</p>}
        {result?.error && <p role="alert" className="text-sm text-red-600">{result.error}</p>}
        {result && !result.error && <div role="status" className="text-sm">{result.preview ? 'Preview' : `Imported (${result.new} new, ${result.updated} updated)`}: {result.rows} rows · {result.from} → {result.to} · countries {result.countries.join(', ').toUpperCase()}{result.cities ? ` · ${result.cities} cities` : ''}
          <div className="mt-1 flex flex-wrap gap-1">{Object.entries(result.columns).map(([k, v]: any) => <Badge key={k}>{k} · {v}</Badge>)}</div></div>}
      </div>
    </div>}
  </Card>;
}

function InstallBase({ section }: { section: string }) {
  const q = useQuery({ queryKey: ['usage', 'install-base'], queryFn: () => api<{ data: BaseRow[]; meta: { note: string; source: string } }>('/usage/install-base') });
  const rows = q.data?.data ?? [];
  if (q.isLoading) return <p>Loading install counters…</p>;
  if (q.isError) return <Card className="p-5"><p role="alert">{q.error.message}</p></Card>;
  if (!rows.length) return <Card className="p-8 text-center">Add your games and competitors in <Link className="underline" to="/my-apps">My Applications</Link> to compare install bases.</Card>;
  return <div className="space-y-4">
    <Card className="p-4 text-sm text-muted">{q.data?.meta.source}. {q.data?.meta.note}</Card>
    {section === 'install-base' ? <>
      <Card className="p-5"><h2 className="mb-3 font-semibold">Lifetime Play installs</h2><BarList rows={rows.filter(r => r.install_counter).map(r => ({ name: `${r.name}${r.kind === 'own' ? ' (yours)' : ''}`, value: r.install_counter! }))} empty="No Play install counters collected yet" /></Card>
      <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>App</th><th>Yours?</th><th>Install counter</th><th>Installs, last 30 days</th><th>Best month</th><th>As of</th></tr></thead><tbody>
        {rows.map(r => { const best = [...r.by_month].sort((a, b) => b.installs - a.installs)[0]; return <tr key={r.id}><td>{r.name}</td><td>{r.kind === 'own' ? <Badge tone="teal">Yours</Badge> : <Badge>Competitor</Badge>}</td><td>{r.store !== 'google_play' ? 'Apple doesn’t publish installs' : n(r.install_counter, '', 0)}</td><td title={r.installs_30d_reason || ''}>{r.installs_30d != null ? n(r.installs_30d, '', 0) : <span className="text-muted">{r.installs_30d_reason || '—'}</span>}</td><td>{best ? `${best.month}: ${n(best.installs, '', 0)}` : '—'}</td><td>{r.as_of || '—'}</td></tr>; })}
      </tbody></table></Card></> : <>
      <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>App</th><th>Genre</th><th>Lifetime installs</th><th>Genre games in database</th><th>Genre installs (sum)</th><th>Share of genre installs</th></tr></thead><tbody>
        {rows.map(r => <tr key={r.id}><td>{r.name} {r.kind === 'own' && <Badge tone="teal">Yours</Badge>}</td><td>{r.genre || '—'}</td><td>{n(r.install_counter, '', 0)}</td><td>{r.genre_apps || '—'}</td><td>{n(r.genre_installs, '', 0)}</td><td className="min-w-40">{r.genre_share_pct != null ? <div><span className="tabular-nums">{n(r.genre_share_pct, '%', 3)}</span><div className="mt-1 h-2 rounded bg-gray-100 dark:bg-white/10"><div className="h-2 rounded bg-brand-500" style={{ width: `${Math.min(100, Math.max(1, r.genre_share_pct))}%` }} /></div></div> : '—'}</td></tr>)}
      </tbody></table></Card>
      <p className="text-xs text-muted">Market penetration here = your lifetime Play installs ÷ lifetime installs of all same-genre games collected in this database. It is not the share of all phones in a country (that needs a consented panel).</p></>}
  </div>;
}

function Benchmark({ start, end }: { start?: string; end?: string }) {
  const { user } = useAuth(); const qc = useQueryClient();
  const q = useQuery({ queryKey: ['usage', 'benchmark', start, end], queryFn: () => api<{ apps: (UApp & { summary: Summary })[]; targets: Record<string, number> }>('/usage/benchmark', { params: { start, end } }) });
  const [draft, setDraft] = useState<Record<string, string>>({});
  useEffect(() => { if (q.data) setDraft(Object.fromEntries(TARGETS.map(([k]) => [k, q.data!.targets[k] != null ? String(q.data!.targets[k]) : '']))); }, [q.data]);
  const save = useMutation({ mutationFn: () => api('/usage/targets', { method: 'PUT', body: JSON.stringify({ targets: Object.fromEntries(Object.entries(draft).map(([k, v]) => [k, v === '' ? null : Number(v)])) }) }), onSuccess: () => qc.invalidateQueries({ queryKey: ['usage', 'benchmark'] }) });
  if (q.isLoading) return <p>Loading…</p>;
  const apps = q.data?.apps ?? []; const targets = q.data?.targets ?? {};
  const tone = (v: any, t: any) => v == null || t == null ? '' : Number(v) >= Number(t) ? 'text-emerald-700 dark:text-emerald-300 font-medium' : 'text-red-600 font-medium';
  return <div className="space-y-4">
    <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Metric</th><th>Your target</th>{apps.map(a => <th key={a.id}>{a.name}</th>)}</tr></thead><tbody>
      <tr><td>Avg DAU</td><td>—</td>{apps.map(a => <td key={a.id}>{n(a.summary.avg_dau, '', 0)}</td>)}</tr>
      {TARGETS.map(([k, label, unit]) => <tr key={k}><td>{label}</td><td>{n(targets[k], unit, 2)}</td>{apps.map(a => <td key={a.id} className={tone(a.summary[k], targets[k])}>{n(a.summary[k], unit, 2)}</td>)}</tr>)}
      <tr><td>Days of data</td><td>—</td>{apps.map(a => <td key={a.id}>{a.summary.days_with_data ?? 0}</td>)}</tr>
    </tbody></table>{!apps.length && <p className="p-5">Add your games in <Link className="underline" to="/my-apps">My Applications</Link> first.</p>}</Card>
    {user?.role !== 'viewer' && <Card className="space-y-3 p-5"><h2 className="font-semibold">Your targets</h2><p className="text-sm text-muted">Set the goals you benchmark against: green beats the target, red is below it. Leave blank to skip. No industry averages are invented.</p>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{TARGETS.map(([k, label, unit]) => <label key={k} className="text-sm">{label}{unit ? ` (${unit})` : ''}<Input type="number" min="0" step="any" value={draft[k] ?? ''} onChange={e => setDraft({ ...draft, [k]: e.target.value })} /></label>)}</div>
      <Button disabled={save.isPending} onClick={() => save.mutate()}>Save targets</Button>{save.isError && <p role="alert" className="text-sm text-red-600">{save.error.message}</p>}{save.isSuccess && <p role="status" className="text-sm">Saved.</p>}</Card>}
  </div>;
}

type RB = { source: { publisher: string; title: string; url: string; data_period: string; sample: string; statistic: string }; store_genre: string | null; matched: boolean;
  benchmark: { genre: string; d1: number; d7: number; d28: number; monthly: { months: string[]; d1: number[]; d7: number[]; d28: number[] } } | null;
  genres: string[]; global: { d1: { top25: number[]; bottom25: number[]; top25_ios: number[]; top25_android: number[] }; d7: { top25: number[]; median: number[]; bottom25_about: number }; d28: { note: string } } };
// Which published day each of our retention pages is compared with. GameAnalytics publishes D1, D7 and D28 only.
const BENCH_DAY: Record<string, 'd1' | 'd7' | 'd28' | null> = { d1: 'd1', d7: 'd7', d14: null, d30: 'd28' };
const range = (r: number[]) => `${r[0]}–${r[1]}%`;

function useRetentionBench(appId: number | undefined, genre: string, enabled: boolean) {
  return useQuery({ queryKey: ['usage', 'retention-bench', appId, genre], enabled: enabled && !!appId,
    queryFn: () => api<RB>('/usage/retention-benchmarks', { params: { app_id: appId, genre: genre || undefined } }) });
}

function benchLine(rb: RB | undefined, day: 'd1' | 'd7' | 'd28' | null) {
  if (!rb?.benchmark || !day) return null;
  return { value: rb.benchmark[day], label: `${rb.benchmark.genre} median ${day.toUpperCase()} ${rb.benchmark[day]}%` };
}

function RetentionBenchCard({ rb, day, yours, genre, setGenre }: { rb?: RB; day: 'd1' | 'd7' | 'd28' | null; yours: number | null | undefined; genre: string; setGenre: (g: string) => void }) {
  if (!rb) return null;
  const b = rb.benchmark; const v = b && day ? b[day] : null;
  const diff = v != null && yours != null ? Math.round((yours - v) * 100) / 100 : null;
  return <Card className="space-y-3 p-5">
    <div className="flex flex-wrap items-center gap-2">
      <h2 className="font-semibold">Genre benchmark</h2><Badge tone="gray">Published report</Badge>
      <Select aria-label="Benchmark genre" className="ml-auto" value={genre || b?.genre || ''} onChange={e => setGenre(e.target.value)}>
        {!b && <option value="">Choose a genre</option>}
        {rb.genres.map(g => <option key={g} value={g}>{g}{g === b?.genre && !genre && rb.store_genre ? ' (your genre)' : ''}</option>)}
      </Select>
    </div>
    {!b && <p className="text-sm text-muted">The report has no benchmark for your store genre “{rb.store_genre ?? 'unknown'}”. Pick the closest genre to compare.</p>}
    {b && !day && <p className="text-sm text-muted">The report publishes D1, D7 and D28 only, so there is no D14 benchmark. {b.genre} medians: D1 {b.d1}%, D7 {b.d7}%, D28 {b.d28}%.</p>}
    {b && day && <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <Kpi label={`${b.genre} median ${day.toUpperCase()}`} value={`${v}%`} hint="2024 average of monthly medians" />
      <Kpi label={day === 'd28' ? 'Your D30' : `Your ${day.toUpperCase()}`} value={n(yours, '%', 2)} hint={yours == null ? 'Import retention to compare' : 'Average in range'} />
      {diff != null && <Kpi label="Difference" value={`${diff > 0 ? '+' : ''}${diff} pts`} hint={diff >= 0 ? 'Above the genre median' : 'Below the genre median'} />}
      {day === 'd1' && <Kpi label="Top 25% of all games" value={range(rb.global.d1.top25)} hint={`iOS ${range(rb.global.d1.top25_ios)} · Android ${range(rb.global.d1.top25_android)}`} />}
      {day === 'd7' && <Kpi label="Top 25% of all games" value={range(rb.global.d7.top25)} hint={`Median ${range(rb.global.d7.median)}`} />}
      {day === 'd28' && <Kpi label="All games" value="75% < 3%" hint="D28 retention" />}
    </div>}
    <p className="text-xs text-muted">Source: <a className="underline" href={rb.source.url} target="_blank" rel="noreferrer">{rb.source.publisher}, {rb.source.title}</a> — {rb.source.statistic.toLowerCase()}, {rb.source.data_period}, {rb.source.sample}. A genre median, not any competitor's data.{day === 'd28' ? ' GameAnalytics measures day 28, so it is a close reference for your D30, not the same day.' : ''}</p>
  </Card>;
}

export function Usage() {
  const { section = 'overview' } = useParams();
  const [params, setParams] = useSearchParams();
  const [range, setRange] = useState('90'); const [country, setCountry] = useState(''); const [importOpen, setImportOpen] = useState(false);
  const apps = useQuery({ queryKey: ['usage', 'apps'], queryFn: () => api<{ data: UApp[] }>('/usage/apps') });
  const list = apps.data?.data ?? [];
  const appId = Number(params.get('app')) || list.find(a => a.rows)?.id || list[0]?.id;
  const app = list.find(a => a.id === appId);
  const { start, end } = useMemo(() => {
    const days = RANGES[range];
    if (!days || !app?.to) return { start: undefined, end: undefined };
    const e = new Date(app.to); const s = new Date(e.getTime() - (days - 1) * 86400000);
    return { start: s.toISOString().slice(0, 10), end: app.to };
  }, [range, app?.to]);
  const needsMetrics = !['install-base', 'penetration', 'overlap', 'benchmark'].includes(section);
  const m = useQuery({ queryKey: ['usage', 'metrics', appId, start, end, country], enabled: !!appId && needsMetrics,
    queryFn: () => api<Metrics>(`/usage/${appId}/metrics`, { params: { start, end, country } }) });
  const benchTargets = useQuery({ queryKey: ['usage', 'benchmark', undefined, undefined], enabled: !!seriesViews[section],
    queryFn: () => api<{ targets: Record<string, number> }>('/usage/benchmark') });
  useEffect(() => { if (app && app.rows === 0) setImportOpen(true); }, [app?.id, app?.rows]);
  const s = m.data?.summary ?? {}; const series = m.data?.series ?? [];
  const view = seriesViews[section];
  const noData = app && app.rows === 0;
  const [benchGenre, setBenchGenre] = useState('');
  useEffect(() => setBenchGenre(''), [appId]);
  const benchDay = section in BENCH_DAY ? BENCH_DAY[section] : undefined;
  const rbq = useRetentionBench(appId, benchGenre, benchDay !== undefined || section === 'overview');
  const line = benchLine(rbq.data, benchDay ?? null);
  const benchCard = benchDay !== undefined && app ? <RetentionBenchCard rb={rbq.data} day={benchDay} yours={view ? (s[view.avgKey ?? view.key] as number | null) : null} genre={benchGenre} setGenre={setBenchGenre} /> : null;

  return <div className="space-y-5">
    <PageHeader title={usageViews[section] || 'Usage Intelligence'} subtitle="Your games' real usage from your own analytics, plus public install-base context" />
    {section !== 'install-base' && section !== 'penetration' && section !== 'overlap' && <>
      {apps.isLoading && <p>Loading your games…</p>}
      {!apps.isLoading && !list.length && <Card className="p-8 text-center"><h2 className="font-semibold">Add your own games first</h2><p className="mt-2 text-muted">Usage Intelligence works on games you own. Add them in <Link className="underline" to="/my-apps">My Applications</Link>, then import their analytics here.</p></Card>}
      {list.length > 0 && section !== 'benchmark' && <Card className="p-3"><div className="flex flex-wrap items-center gap-2">
        <Select aria-label="Choose game" value={appId ?? ''} onChange={e => { const p = new URLSearchParams(params); p.set('app', e.target.value); setParams(p, { replace: true }); setCountry(''); }}>{list.map(a => <option key={a.id} value={a.id}>{a.name}{a.rows ? '' : ' (no data)'}</option>)}</Select>
        <Select aria-label="Date range" value={range} onChange={e => setRange(e.target.value)}><option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="180">Last 180 days</option><option value="365">Last 365 days</option><option value="all">All data</option></Select>
        {(m.data?.countries.length ?? 0) > 0 && <Select aria-label="Country" value={country} onChange={e => setCountry(e.target.value)}><option value="">All countries</option>{m.data!.countries.map(c => <option key={c} value={c}>{c.toUpperCase()}</option>)}</Select>}
        <span className="ml-auto flex items-center gap-2 text-xs text-muted"><Badge tone="violet">First-party</Badge>{m.data?.sources.join(', ')}</span>
      </div></Card>}
      {app && section !== 'benchmark' && <ImportPanel app={app} open={importOpen} setOpen={setImportOpen} />}
    </>}

    {m.isError && <Card className="p-5"><p role="alert">{m.error.message}</p></Card>}
    {noData && needsMetrics && <Card className="p-6 text-center text-muted">Import a CSV from GameAnalytics, Firebase or Play Console above to see {usageViews[section]}.</Card>}
    {noData && benchCard}

    {section === 'overview' && app && !noData && <>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label="Avg DAU" value={n(s.avg_dau, '', 0)} hint={m.data?.growth?.dau_change_pct != null ? `${m.data.growth.dau_change_pct > 0 ? '▲' : '▼'} ${n(Math.abs(m.data.growth.dau_change_pct), '%')} vs previous 7 days` : `${s.days_with_data ?? 0} days of data`} />
        <Kpi label="MAU (latest)" value={n(s.latest_mau, '', 0)} hint="As reported by your analytics" />
        <Kpi label="DAU/MAU" value={n(s.dau_mau, '%')} hint="Stickiness" />
        <Kpi label="New users" value={n(s.total_new_users, '', 0)} hint="In the selected range" />
        <Kpi label="D1 retention" value={n(s.ret_d1, '%')} hint={`D7 ${n(s.ret_d7, '%')} · D30 ${n(s.ret_d30, '%')}`} />
        <Kpi label="Session length" value={n(s.session_minutes, 'min')} hint="Average" />
        <Kpi label="Sessions / user" value={n(s.sessions_per_user, '', 2)} hint="Per active user per day" />
        <Kpi label="Minutes / user" value={n(s.minutes_per_user, 'min')} hint="Daily time spent" />
      </div>
      <Card className="p-5"><h2 className="mb-2 font-semibold">Active users</h2><Chart data={series} keys={[{ key: 'dau', label: 'DAU', color: '#0d9488' }, { key: 'wau', label: 'WAU', color: '#6366f1' }, { key: 'mau', label: 'MAU', color: '#f59e0b' }]} /></Card>
      <Card className="p-5"><h2 className="mb-2 font-semibold">Retention by install day</h2>{rbq.data?.benchmark && <p className="mb-2 text-xs text-muted">Dashed line: {rbq.data.benchmark.genre} genre median D1 ({rbq.data.source.publisher}, {rbq.data.source.data_period}). Open D1/D7/D30 Retention for the full comparison.</p>}<Chart data={series} unit="%" bench={benchLine(rbq.data, 'd1')} keys={[{ key: 'ret_d1', label: 'D1', color: '#0d9488' }, { key: 'ret_d7', label: 'D7', color: '#6366f1' }, { key: 'ret_d14', label: 'D14', color: '#ec4899' }, { key: 'ret_d30', label: 'D30', color: '#f59e0b' }]} /></Card>
    </>}

    {view && app && !noData && <>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label={view.label} value={n(view.avgKey ? s[view.avgKey] : null, view.unit, 2)} hint={view.avgKey?.startsWith('latest') ? 'Latest reported' : 'Average in range'} />
        <Kpi label="Days with data" value={String(series.filter(d => d[view.key] != null).length)} hint={`of ${series.length} imported days`} />
        {benchTargets.data?.targets[view.key] != null && <Kpi label="Your target" value={n(benchTargets.data.targets[view.key], view.unit, 2)} hint={<Link className="underline" to="/usage/benchmark">Edit targets</Link>} />}
      </div>
      <Card className="p-5"><p className="mb-3 text-sm text-muted">{view.explain}</p><Chart data={series} unit={view.unit} target={benchTargets.data?.targets[view.key]} bench={line} keys={[{ key: view.key, label: view.label, color: '#0d9488' }]} /></Card>
      {benchCard}
      <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Date</th><th>{view.label}</th><th>DAU</th><th>New users</th><th>Basis</th></tr></thead><tbody>
        {[...series].reverse().slice(0, 60).map(d => <tr key={d.date}><td>{d.date}</td><td>{n(d[view.key], view.unit, 2)}</td><td>{n(d.dau, '', 0)}</td><td>{n(d.new_users, '', 0)}</td><td className="text-xs text-muted">{d.basis}</td></tr>)}
      </tbody></table></Card>
    </>}

    {section === 'growth' && app && !noData && <>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label="DAU change" value={m.data?.growth?.dau_change_pct != null ? `${m.data.growth.dau_change_pct > 0 ? '+' : ''}${n(m.data.growth.dau_change_pct, '%')}` : '—'} hint={m.data?.growth?.reason || 'Last 7 days vs the 7 before'} />
        <Kpi label="Avg DAU, last 7 days" value={n(m.data?.growth?.current_avg, '', 0)} />
        <Kpi label="Avg DAU, previous 7" value={n(m.data?.growth?.previous_avg, '', 0)} />
        <Kpi label="MAU change" value={m.data?.growth?.mau_change_pct != null ? `${n(m.data.growth.mau_change_pct, '%')}` : '—'} hint="First vs latest reported MAU in range" />
      </div>
      <Card className="p-5"><Chart data={series.map((d, i, a) => { const w = a.slice(Math.max(0, i - 6), i + 1).map(x => x.dau).filter((x: any) => x != null); return { ...d, dau7: w.length === 7 ? Math.round(w.reduce((p: number, c: number) => p + c, 0) / 7) : null }; })} keys={[{ key: 'dau', label: 'DAU', color: '#94a3b8' }, { key: 'dau7', label: '7-day average', color: '#0d9488' }, { key: 'new_users', label: 'New users', color: '#6366f1' }]} /></Card>
    </>}

    {section === 'geography' && app && !noData && (m.data?.geography.length ? <>
      <Card className="p-5"><h2 className="mb-3 font-semibold">Share of active users by country</h2><BarList rows={m.data.geography.slice(0, 15).map(g => ({ name: g.country.toUpperCase(), value: Math.round(g.avg_dau || 0) }))} /></Card>
      <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Country</th><th>Avg DAU</th><th>Share</th><th>New users</th><th>Sessions</th><th>D1</th><th>D7</th><th>D30</th><th>Days</th></tr></thead><tbody>
        {m.data.geography.map(g => <tr key={g.country}><td>{g.country.toUpperCase()}</td><td>{n(g.avg_dau, '', 0)}</td><td>{n(g.share_pct, '%')}</td><td>{n(g.new_users, '', 0)}</td><td>{n(g.sessions, '', 0)}</td><td>{n(g.ret_d1, '%')}</td><td>{n(g.ret_d7, '%')}</td><td>{n(g.ret_d30, '%')}</td><td>{g.days}</td></tr>)}
      </tbody></table></Card></> : <Card className="p-6 text-center text-muted">No per-country rows yet. Import a CSV with a <code>country</code> column (one row per country per day).</Card>)}

    {section === 'metro' && app && !noData && (m.data?.metros.length ? <>
      <Card className="p-5"><h2 className="mb-3 font-semibold">Top cities by active users</h2><BarList rows={m.data.metros.slice(0, 15).map(x => ({ name: `${x.city}, ${x.country.toUpperCase()}`, value: Math.round(x.avg_dau || 0) }))} /></Card>
      <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>City</th><th>Country</th><th>Avg DAU</th><th>Share of cities</th><th>New users</th><th>Sessions</th><th>Days</th></tr></thead><tbody>
        {m.data.metros.map(x => <tr key={x.city + x.country}><td>{x.city}</td><td>{x.country.toUpperCase()}</td><td>{n(x.avg_dau, '', 0)}</td><td>{n(x.share_pct, '%')}</td><td>{n(x.new_users, '', 0)}</td><td>{n(x.sessions, '', 0)}</td><td>{x.days}</td></tr>)}
      </tbody></table></Card></> : <Card className="p-6 text-center text-muted">No city rows yet. GA4/Firebase can export users by city: import it with <code>date,country,city,dau</code> columns.</Card>)}

    {(section === 'install-base' || section === 'penetration') && <InstallBase section={section} />}
    {section === 'benchmark' && <Benchmark start={start} end={end} />}
    {section === 'overlap' && <Card className="space-y-3 p-6">
      <h2 className="font-semibold">Audience overlap needs user-level data</h2>
      <p className="text-sm text-muted">Overlap means “what share of game A’s players also play game B”. That needs the same player identified across apps: either a consented device panel (how market-intelligence vendors do it) or your own cross-promotion IDs. Aggregate exports from GameAnalytics, Firebase or Play Console don’t include it, so this page doesn’t show estimates that would look precise but be made up.</p>
      <p className="text-sm text-muted"><b>What you can do now:</b> if your games share a user ID (for example a Firebase/GA4 user ID or GameAnalytics user ID), export unique users per game for the same period and the shared count from BigQuery. Then compare them in <Link className="underline" to="/usage/benchmark">Engagement Benchmarking</Link>.</p>
    </Card>}
    {needsMetrics && m.data && <p className="text-xs text-muted">{m.data.meta.note}</p>}
  </div>;
}
