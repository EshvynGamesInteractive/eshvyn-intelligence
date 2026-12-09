import { useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, del, post } from '@/lib/api';
import { Badge, Button, Card, Input, Kpi, PageHeader, Select } from '@/components/ui';

const SECTIONS: Record<string, string> = { best: 'Best Clone Bets', google_play_new: 'Google Play New Free', ios_new: 'App Store New Free', google_play: 'Google Play Rising', ios: 'App Store Rising', steam: 'Steam Rising', roblox: 'Roblox Rising', shortlist: 'Trend Shortlist' };
const SRC: Record<string, { label: string; tone: string }> = { google_play_new: { label: 'Google Play New Free', tone: 'green' }, ios_new: { label: 'App Store New Free', tone: 'blue' },
  google_play: { label: 'Google Play Top Free', tone: 'green' }, ios: { label: 'App Store Top Free', tone: 'blue' }, steam: { label: 'Steam', tone: 'violet' }, roblox: { label: 'Roblox', tone: 'amber' } };
const FIT_TONE: Record<string, string> = { High: 'green', Medium: 'amber', Low: 'gray', Unclear: 'gray' };
const LEVEL_TONE: Record<string, string> = { Open: 'green', Contested: 'amber', Crowded: 'gray' };
const STATUS: Record<string, { label: string; tone: string }> = { rising: { label: '▲ Rising', tone: 'green' }, new: { label: 'New: trend pending', tone: 'blue' },
  stable: { label: '■ Stable', tone: 'gray' }, slowing: { label: '▼ Slowing', tone: 'gray' } };
const COMP_LABEL: Record<string, string> = { momentum: 'Momentum', freshness: 'Freshness', scale: 'Scale', approval: 'Approval' };

const num = (v: any, d = 0) => v == null ? '—' : Number(v).toLocaleString(undefined, { maximumFractionDigits: d });
const compact = (v: any) => v == null ? '—' : Number(v).toLocaleString(undefined, { notation: 'compact', maximumFractionDigits: 1 });
const age = (d: number | null) => d == null ? '' : d < 60 ? `${d} days old` : d < 730 ? `${Math.round(d / 30)} months old` : `${Math.round(d / 365)} years old`;

function useParam(key: string, dflt: string): [string, (v: string) => void] {
  const [p, setP] = useSearchParams();
  return [p.get(key) || dflt, (v: string) => { const n = new URLSearchParams(p); n.set(key, v); setP(n, { replace: true }); }];
}

function Signals({ r }: { r: any }) {
  const s = r.signals; const parts: string[] = [];
  if (['google_play', 'ios', 'google_play_new', 'ios_new'].includes(r.source)) {
    parts.push(`${s.list} #${s.list_rank}`);
    if (s.new_entry) parts.push('new on the list this week'); else if (s.rank_gain_7d != null) parts.push(s.rank_gain_7d > 0 ? `▲ ${s.rank_gain_7d} places in 7 days` : s.rank_gain_7d < 0 ? `▼ ${-s.rank_gain_7d} places in 7 days` : 'same place as 7 days ago');
    if (s.grossing_rank) parts.push(`Top Grossing #${s.grossing_rank}`);
    if (s.installs_per_day != null) parts.push(`${compact(s.installs_per_day)} downloads/day now`);
    if (s.installs_per_day_launch_avg != null) parts.push(`${compact(s.installs_per_day_launch_avg)}/day average since launch`);
    if (s.installs) parts.push(`${compact(s.installs)} installs`);
    if (s.ratings_per_day && r.source.startsWith('ios')) parts.push(`${num(s.ratings_per_day, 1)} ratings/day`);
    if (s.rating) parts.push(`★ ${s.rating.toFixed(1)} (${compact(s.rating_count)})`);
  } else if (r.source === 'steam') {
    if (s.top_sellers_rank) parts.push(`Top sellers #${s.top_sellers_rank}`);
    if (s.most_played_rank) parts.push(`Most played #${s.most_played_rank}`);
    if (s.new_releases_rank) parts.push(`New releases #${s.new_releases_rank}`);
    if (s.rank_gain_7d != null) parts.push(s.rank_gain_7d > 0 ? `▲ ${s.rank_gain_7d} vs last week` : `▼ ${-s.rank_gain_7d} vs last week`);
    if (s.peak_players || s.current_players) parts.push(`${compact(s.peak_players ?? s.current_players)} players`);
    if (s.reviews) parts.push(`${compact(s.reviews)} reviews (${num(s.reviews_per_day, 1)}/day)`);
    parts.push(s.is_free ? 'Free' : s.price != null ? `$${s.price}` : '');
  } else {
    parts.push(`${compact(s.playing)} playing now`);
    if (s.visits_per_day) parts.push(`${compact(s.visits_per_day)} visits/day (${s.visits_per_day_basis})`);
    parts.push(`${compact(s.visits)} visits`);
    if (s.like_ratio != null) parts.push(`👍 ${s.like_ratio}%`);
    const sorts = Object.entries(s.sorts ?? {}).map(([k, v]) => `${k.replace(/-/g, ' ')} #${v}`);
    if (sorts.length) parts.push(sorts.join(', '));
  }
  return <p className="text-xs text-muted">{parts.filter(Boolean).join(' · ')}</p>;
}

function ScoreBar({ r }: { r: any }) {
  return <div className="w-40 shrink-0 space-y-1" title="Each part is this game's rank (0–100) among the other new games from the same source">
    <div className="flex items-baseline justify-between"><span className="text-xs text-muted">Trend score</span><span className="text-lg font-semibold tabular-nums">{r.score ?? '—'}</span></div>
    {Object.entries(r.components ?? {}).map(([k, v]: any) => <div key={k} className="flex items-center gap-1 text-[10px] text-muted">
      <span className="w-16">{COMP_LABEL[k]}</span><div className="h-1.5 flex-1 rounded bg-gray-100 dark:bg-white/10">{v != null && <div className="h-1.5 rounded bg-brand-500" style={{ width: `${v}%` }} />}</div>
      <span className="w-6 text-right tabular-nums">{v == null ? '—' : Math.round(v)}</span></div>)}
  </div>;
}

function Competition({ r, country }: { r: any; country: string }) {
  const [kw, setKw] = useState(r.keyword); const [res, setRes] = useState<any>(r.competition);
  const run = useMutation({ mutationFn: () => post<any>('/trends/competition', { keyword: kw, country }), onSuccess: setRes });
  return <div className="space-y-2 rounded-lg border border-app p-3">
    <div className="flex flex-wrap items-center gap-2 text-sm"><span className="font-medium">Google Play competition</span>
      <Input aria-label="Search phrase" value={kw} onChange={e => setKw(e.target.value)} className="h-8 w-48" />
      <Button variant="secondary" disabled={run.isPending || kw.trim().length < 2} onClick={() => run.mutate()}>{run.isPending ? 'Searching…' : res ? 'Check again' : 'Check'}</Button>
      {res && <Badge tone={LEVEL_TONE[res.level]}>{res.level}</Badge>}</div>
    {run.isError && <p role="alert" className="text-xs text-red-600">{run.error.message}</p>}
    {res && <><p className="text-xs text-muted">“{res.keyword}”: {res.results} games found, {res.with_1m_installs} with 1M+ installs, {res.launched_last_6_months} launched in the last 6 months.
      Open = room to enter; Crowded = 6+ big games already.</p>
      <ul className="space-y-1">{res.top.map((t: any) => <li key={t.id} className="flex items-center gap-2 text-xs"><img src={t.icon_url} alt="" className="h-5 w-5 rounded" />
        <Link to={`/apps/${t.id}`} className="truncate hover:underline">{t.name}</Link><span className="ml-auto tabular-nums text-muted">{compact(t.installs)} installs{t.rating ? ` · ★ ${t.rating.toFixed(1)}` : ''}</span></li>)}</ul></>}
  </div>;
}

function GameCard({ r, i, country, showSource }: { r: any; i: number; country: string; showSource?: boolean }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false); const [note, setNote] = useState(''); const [saving, setSaving] = useState(false);
  const save = useMutation({ mutationFn: () => post('/trends/shortlist', { source: r.source, key: r.key, name: r.name, note, snapshot: r }),
    onSuccess: () => { setSaving(false); qc.invalidateQueries({ queryKey: ['trends'] }); } });
  const f = r.fit;
  return <Card className="p-4">
    <div className="flex flex-wrap items-start gap-4">
      <span className="w-6 pt-1 text-right text-lg font-semibold tabular-nums text-muted">{i}</span>
      {r.icon_url ? <img src={r.icon_url} alt="" loading="lazy" className={r.source === 'steam' ? 'h-12 w-24 rounded object-cover' : 'h-12 w-12 rounded-lg object-cover'} /> : <div className="h-12 w-12 rounded-lg bg-gray-100" />}
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          {r.link ? <Link to={r.link} className="font-semibold hover:underline">{r.name}</Link> : <a href={r.url} target="_blank" rel="noreferrer" className="font-semibold hover:underline">{r.name}</a>}
          {showSource && <Badge tone={SRC[r.source].tone}>{SRC[r.source].label}</Badge>}
          <Badge tone={STATUS[r.trend?.status]?.tone ?? 'gray'} title={r.trend?.why}>{STATUS[r.trend?.status]?.label ?? '—'}</Badge>
          <Badge tone={FIT_TONE[f.label]}>Google Play fit: {f.label}</Badge>
          {r.competition && <Badge tone={LEVEL_TONE[r.competition.level]}>Play: {r.competition.level}</Badge>}
          {r.signals.on_google_play === false && <Badge tone="teal">Not on Google Play</Badge>}
          {r.shortlisted && <Badge tone="teal">★ Shortlisted</Badge>}
        </div>
        <p className="text-xs text-muted">{[r.developer, r.genre, age(r.age_days), r.release_date && `released ${r.release_date}`].filter(Boolean).join(' · ')}</p>
        <Signals r={r} />
        {r.trend?.why && <p className="text-xs"><span className="text-muted">Trend:</span> {r.trend.why}</p>}
        {f.genres?.length > 0 && <p className="text-xs"><span className="text-muted">Idea type:</span> {f.genres.join(', ')}{f.model_text ? <><span className="text-muted"> · Model:</span> {f.model_text}</> : null}</p>}
      </div>
      <ScoreBar r={r} />
    </div>
    <div className="mt-3 flex flex-wrap gap-2 pl-10">
      <Button variant="ghost" onClick={() => setOpen(!open)}>{open ? 'Hide details' : 'Details & competition'}</Button>
      {!r.shortlisted && (saving ? <><Input aria-label="Note" placeholder="Why this one? (optional)" value={note} onChange={e => setNote(e.target.value)} className="h-9 w-64" />
        <Button disabled={save.isPending} onClick={() => save.mutate()}>Save</Button><Button variant="ghost" onClick={() => setSaving(false)}>Cancel</Button></>
        : <Button variant="secondary" onClick={() => setSaving(true)}>★ Add to shortlist</Button>)}
    </div>
    {open && <div className="mt-3 grid gap-3 pl-10 lg:grid-cols-2">
      <div className="space-y-2 text-sm">
        {r.description && <><p className="font-medium">What the store page says</p><p className="whitespace-pre-line text-xs text-muted">{r.description.slice(0, 500)}{r.description.length > 500 ? '…' : ''}</p></>}
        {f.reasons?.length > 0 && <p className="text-xs text-muted">Fit read from: {f.reasons.join(' · ')}</p>}
        {f.mechanics?.length > 0 && <p className="text-xs text-muted">Mechanics tagged: {f.mechanics.join(', ')}</p>}
      </div>
      <Competition r={r} country={country} />
    </div>}
  </Card>;
}

function Shortlist() {
  const qc = useQueryClient();
  const d = useQuery({ queryKey: ['trends', 'shortlist'], queryFn: () => api<{ data: any[] }>('/trends/shortlist') });
  const rm = useMutation({ mutationFn: (id: number) => del(`/trends/shortlist/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ['trends'] }) });
  const rows = d.data?.data ?? [];
  if (!rows.length) return <Card className="p-6 text-sm text-muted">{d.isLoading ? 'Loading…' : 'Nothing saved yet. Use “★ Add to shortlist” on any game to keep it here with a note for your team.'}</Card>;
  return <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Game</th><th>Source</th><th>Score when saved</th><th>Fit</th><th>Note</th><th>Saved</th><th /></tr></thead><tbody>
    {rows.map(r => <tr key={r.id}>
      <td><a href={r.snapshot?.url} target="_blank" rel="noreferrer" className="flex items-center gap-2 hover:underline">{r.snapshot?.icon_url && <img src={r.snapshot.icon_url} alt="" className="h-7 w-7 rounded object-cover" />}{r.name}</a></td>
      <td><Badge tone={SRC[r.source].tone}>{SRC[r.source].label}</Badge></td><td className="tabular-nums">{r.snapshot?.score ?? '—'}</td>
      <td>{r.snapshot?.fit?.label ? <Badge tone={FIT_TONE[r.snapshot.fit.label]}>{r.snapshot.fit.label}</Badge> : '—'}</td>
      <td className="max-w-[320px] whitespace-pre-line text-xs">{r.note || '—'}</td><td className="text-xs">{r.added_at.slice(0, 10)}</td>
      <td><Button variant="ghost" disabled={rm.isPending} onClick={() => rm.mutate(r.id)}>Remove</Button></td></tr>)}
  </tbody></table></Card>;
}

const COUNTRIES: Record<string, string> = { us: 'United States', pk: 'Pakistan', in: 'India', gb: 'United Kingdom', ca: 'Canada', au: 'Australia',
  de: 'Germany', fr: 'France', br: 'Brazil', mx: 'Mexico', id: 'Indonesia', ph: 'Philippines', tr: 'Turkey', sa: 'Saudi Arabia',
  ae: 'United Arab Emirates', jp: 'Japan', kr: 'South Korea' };

export function TrendFinder() {
  const { section = 'best' } = useParams();
  const qc = useQueryClient();
  const [country, setCountry] = useParam('country', 'us'); const [maxAge, setMaxAge] = useParam('age', '180');
  const [show, setShow] = useParam('show', 'rising'); const [n, setN] = useParam('n', '50'); const [free, setFree] = useParam('free', 'true');
  const [showMethod, setShowMethod] = useState(false);
  const d = useQuery({ queryKey: ['trends', 'finder', country, maxAge, show, free, n], enabled: section !== 'shortlist',
    queryFn: () => api<any>('/trends/finder', { params: { source: 'all', country, max_age: maxAge, limit: n, show, free_only: free } }) });
  const collect = useMutation({ mutationFn: () => post<any>('/trends/collect'), onSuccess: () => qc.invalidateQueries({ queryKey: ['trends'] }) });
  const src = d.data?.sources?.[section];
  const rows: any[] = section === 'best' ? d.data?.best_bets ?? [] : src?.rows ?? [];
  const all = Object.values(d.data?.sources ?? {}) as any[];
  return <div className="space-y-4">
    <PageHeader title={SECTIONS[section] ?? 'Trend Finder'} subtitle="New games gaining ground on Google Play, the App Store, Steam and Roblox, and how well each idea would work as a free Google Play game" />
    {section !== 'shortlist' && <Card className="flex flex-wrap items-center gap-2 p-3">
      <Select aria-label="Mobile chart country" value={country} onChange={e => setCountry(e.target.value)}>{Object.entries(d.data?.countries ?? COUNTRIES).map(([k, v]) => <option key={k} value={k}>Mobile charts: {v as string}</option>)}</Select>
      <Select aria-label="How new" value={maxAge} onChange={e => setMaxAge(e.target.value)}><option value="90">Released in the last 3 months</option><option value="180">Last 6 months</option><option value="365">Last 12 months</option></Select>
      <Select aria-label="How many games" value={n} onChange={e => setN(e.target.value)}><option value="50">Top 50 per list</option><option value="100">Top 100 per list</option><option value="200">Top 200 per list</option></Select>
      <Select aria-label="Trend" value={show} onChange={e => setShow(e.target.value)}><option value="rising">Rising downloads only</option><option value="all">Rising, stable and slowing</option></Select>
      <Select aria-label="Price" value={free} onChange={e => setFree(e.target.value)}><option value="true">Free games only</option><option value="false">Free and paid (Steam)</option></Select>
      <Button variant="ghost" onClick={() => setShowMethod(!showMethod)}>{showMethod ? 'Hide method' : 'How the score works'}</Button>
      <Button className="ml-auto" variant="secondary" disabled={collect.isPending} onClick={() => collect.mutate()}>{collect.isPending ? 'Updating (2–4 minutes)…' : 'Update lists now'}</Button>
      {collect.data && <span className="w-full text-xs text-muted">Saved {collect.data.roblox_games ?? 0} Roblox games, {collect.data.steam_new_releases ?? 0} Steam new releases, {collect.data.play_genre_lists ?? 0} Google Play genre-list rows, {collect.data.ios_new_free ?? 0} App Store new free games and {collect.data.play_new_counters ?? 0} install counters{collect.data.errors?.length ? ` · failed: ${collect.data.errors.join('; ')}` : ''}.</span>}
    </Card>}
    {showMethod && d.data && <Card className="space-y-2 p-4 text-sm">
      <p>{d.data.method.note}</p>
      <ul className="list-disc space-y-1 pl-5 text-muted">
        {Object.entries(d.data.method.momentum).map(([k, v]: any) => <li key={k}><b>Momentum, {SRC[k].label}:</b> {v}</li>)}
        <li><b>Rising / stable / slowing:</b> {d.data.method.status}</li>
        <li><b>Freshness:</b> {d.data.method.freshness}. <b>Approval:</b> {d.data.method.approval}.</li>
        <li><b>Google Play fit:</b> {d.data.method.fit}</li><li><b>Best bets:</b> {d.data.method.bet}</li>
      </ul></Card>}
    {section !== 'shortlist' && <div className="grid grid-cols-2 gap-4 lg:grid-cols-3">
      {Object.entries(SRC).map(([k, s]) => { const x = d.data?.sources?.[k]; const c = x?.counts ?? {}; return <Kpi key={k} label={`${s.label}: rising new games`} value={num(c.rising)}
        hint={x?.as_of ? `${num(c.new)} too new to measure · ${num(c.stable)} stable · ${num(c.slowing)} slowing · as of ${String(x.as_of).slice(0, 10)}` : 'Not collected yet'} provenance="observed" />; })}
    </div>}
    {section === 'shortlist' ? <Shortlist /> : d.isLoading ? <Card className="p-6 text-sm text-muted">Loading…</Card>
      : d.isError ? <Card className="p-6"><p role="alert">{d.error.message}</p></Card>
      : !rows.length ? <Card className="p-6 text-sm text-muted">{['roblox', 'steam', 'google_play_new', 'ios_new'].includes(section) ? 'No rising new games here yet. Press “Update lists now”, or show stable games too / allow paid (Steam).' : 'No rising new games on this chart within the chosen age. Try a longer age range or show stable games too.'}</Card>
      : <div className="space-y-3">{rows.map((r, i) => <GameCard key={r.source + r.key} r={r} i={i + 1} country={country} showSource={section === 'best'} />)}</div>}
    {section !== 'shortlist' && d.data && <p className="text-xs text-muted">{d.data.ip_note} {section === 'best' ? `Drawn from the top ${n} of each source (${all.map(a => a.rows.length).reduce((s: number, n: number) => s + n, 0)} games).` : ''}</p>}
  </div>;
}
