import { Fragment, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, del, post } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { Badge, Button, Card, Input, Kpi, PageHeader, Select } from '@/components/ui';
import { BarList } from '@/components/AdCreativeCard';
import { fmtN } from '@/lib/intel';

type Review = { country: string; note: string; evidence_url: string; reviewed_at: string } | null;
type Studio = { publisher_id: number; name: string; store: string; seller_name: string; website: string; store_url: string; source: string; source_label: string; review: Review;
  apps: number; games: number; charting_pk_now: number; best_pk_rank_now: number | null; best_pk_rank_ever: number | null; charting_us_now: number; ratings: number; avg_rating: number | null;
  installs: number | null; first_release: string | null; latest_release: string | null; years_active: number | null; releases_12m: number; median_days_between_releases: number | null;
  genres: string[]; engines: string[]; top_games: { id: number; name: string; genre: string; rating: number | null; ratings: number | null; installs: number | null; pk_rank_now: number | null; release_date: string | null }[] };
type Cand = { publisher_id: number; name: string; store: string; seller_name: string; website: string; store_url: string; signals: string[]; score: number; pk_charting_games: number };

const big = (v: number | null | undefined) => v == null ? '—' : Number(v).toLocaleString(undefined, { notation: v >= 1e6 ? 'compact' : 'standard', maximumFractionDigits: 1 });

function ReviewForm({ id, current, onDone }: { id: number; current?: Review; onDone: () => void }) {
  const qc = useQueryClient();
  const [country, setCountry] = useState(current?.country || 'PK'); const [note, setNote] = useState(current?.note || ''); const [url, setUrl] = useState(current?.evidence_url || '');
  const save = useMutation({ mutationFn: () => api(`/pakistan/publishers/${id}/review`, { method: 'PUT', body: JSON.stringify({ country, note, evidence_url: url }) }), onSuccess: () => { qc.invalidateQueries({ queryKey: ['pk-studios'] }); onDone(); } });
  const clear = useMutation({ mutationFn: () => del(`/pakistan/publishers/${id}/review`), onSuccess: () => { qc.invalidateQueries({ queryKey: ['pk-studios'] }); onDone(); } });
  return <div className="flex flex-wrap items-center gap-2 rounded border p-2">
    <Select aria-label="Studio country" value={country} onChange={e => setCountry(e.target.value)}><option value="PK">Based in Pakistan</option>{['AE', 'GB', 'US', 'IN', 'TR', 'SG', 'CN', 'DE', 'CY'].map(c => <option key={c} value={c}>Not Pakistan: {c}</option>)}</Select>
    <Input aria-label="Evidence link" className="max-w-56" placeholder="Evidence link (website, registry)" value={url} onChange={e => setUrl(e.target.value)} />
    <Input aria-label="Review note" className="max-w-56" placeholder="Note" value={note} onChange={e => setNote(e.target.value)} maxLength={500} />
    <Button disabled={save.isPending} onClick={() => save.mutate()}>Save</Button>{current && <Button variant="ghost" onClick={() => clear.mutate()}>Remove review</Button>}<Button variant="ghost" onClick={onDone}>Cancel</Button>
    {save.isError && <span role="alert" className="text-sm text-red-600">{save.error.message}</span>}
  </div>;
}

function Candidates() {
  const { user } = useAuth(); const qc = useQueryClient();
  const q = useQuery({ queryKey: ['pk-studios', 'candidates'], queryFn: () => api<{ data: Cand[]; total: number; meta: { note: string } }>('/pakistan/candidates', { params: { limit: 150 } }) });
  const [open, setOpen] = useState<number | null>(null); const [shown, setShown] = useState(25);
  const check = useMutation({ mutationFn: (ids: number[]) => post<{ results: { publisher_id: number; name: string; result: string }[]; skipped: { name: string; reason: string }[]; pakistani: number }>('/pakistan/publishers/check-address', { publisher_ids: ids }), onSuccess: () => qc.invalidateQueries({ queryKey: ['pk-studios'] }) });
  const rows = q.data?.data ?? [];
  const canWrite = user?.role !== 'viewer';
  return <Card className="space-y-3 p-5">
    <div className="flex flex-wrap items-center gap-2"><h2 className="font-semibold">Possible Pakistani studios to check</h2><Badge>{q.data?.total ?? 0}</Badge>
      {canWrite && rows.length > 0 && <Button className="ml-auto" disabled={check.isPending} onClick={() => check.mutate(rows.filter(r => r.store === 'google_play').slice(0, 40).map(r => r.publisher_id))}>{check.isPending ? 'Reading Google Play addresses…' : 'Check store addresses (top 40 Play studios)'}</Button>}</div>
    <p className="text-sm text-muted">{q.data?.meta.note}</p>
    {check.data && <div role="status" className="rounded border p-3 text-sm"><p className="font-medium">{check.data.pakistani} confirmed Pakistani by store address; they now appear in the lists above.</p>
      <ul className="mt-1 max-h-40 overflow-y-auto text-xs text-muted">{check.data.results.map(r => <li key={r.publisher_id}>{r.name}: {r.result}</li>)}{check.data.skipped.map(s => <li key={s.name}>{s.name}: {s.reason}</li>)}</ul></div>}
    {check.isError && <p role="alert" className="text-sm text-red-600">{check.error.message}</p>}
    <div className="overflow-x-auto"><table className="data-table"><thead><tr><th>Studio</th><th>Store</th><th>Signals</th><th /></tr></thead><tbody>
      {rows.slice(0, shown).map(c => <tr key={c.publisher_id}><td><Link className="underline" to={`/publishers/${c.publisher_id}`}>{c.name}</Link>{c.seller_name && c.seller_name !== c.name && <div className="text-xs text-muted">{c.seller_name}</div>}{c.website && <a className="block text-xs underline" href={c.website} target="_blank" rel="noreferrer">{c.website}</a>}</td>
        <td>{c.store === 'ios' ? 'App Store' : 'Google Play'}</td><td><div className="flex flex-wrap gap-1">{c.signals.map(s => <Badge key={s}>{s}</Badge>)}</div></td>
        <td className="min-w-48">{canWrite && (open === c.publisher_id ? <ReviewForm id={c.publisher_id} onDone={() => setOpen(null)} /> : <span className="flex gap-1">
          {c.store === 'google_play' && <Button variant="ghost" disabled={check.isPending} onClick={() => check.mutate([c.publisher_id])}>Check address</Button>}<Button variant="ghost" onClick={() => setOpen(c.publisher_id)}>Review</Button></span>)}</td></tr>)}
    </tbody></table></div>
    {rows.length > shown && <Button variant="ghost" onClick={() => setShown(shown + 50)}>Show more</Button>}
    {!q.isLoading && !rows.length && <p className="text-sm text-muted">No unreviewed candidates.</p>}
  </Card>;
}

function useStudios(kind: 'publishers' | 'developers') {
  return useQuery({ queryKey: ['pk-studios', kind], queryFn: () => api<any>(`/pakistan/${kind}`) });
}

function SourceCell({ s, onReview }: { s: Studio; onReview?: () => void }) {
  return <div className="text-xs"><Badge tone={s.source === 'team_review' ? 'teal' : s.source === 'google_play_legal_address' ? 'violet' : 'gray'}>{s.source_label}</Badge>
    {s.review?.evidence_url && <a className="ml-1 underline" href={s.review.evidence_url} target="_blank" rel="noreferrer">evidence</a>}
    {onReview && <button className="ml-1 underline text-muted" onClick={onReview}>{s.review ? 'edit' : 'review'}</button>}</div>;
}

export function PkPublishers() {
  const { user } = useAuth(); const q = useStudios('publishers');
  const [search, setSearch] = useState(''); const [open, setOpen] = useState<number | null>(null); const [expanded, setExpanded] = useState<number | null>(null);
  const rows: Studio[] = (q.data?.data ?? []).filter((r: Studio) => !search || `${r.name} ${r.seller_name} ${r.genres.join(' ')}`.toLowerCase().includes(search.toLowerCase()));
  const t = q.data?.totals;
  return <div className="space-y-5">
    <PageHeader title="Pakistani Game Publishers" subtitle="Game studios based in Pakistan, ranked by their presence in Pakistan's charts, Play installs and ratings" />
    {q.isLoading && <p>Loading…</p>}{q.isError && <Card className="p-5"><p role="alert">{q.error.message}</p></Card>}
    {q.data && <>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5"><Kpi label="Pakistani studios" value={fmtN(t.studios, '', 0)} provenance="observed" /><Kpi label="Their games" value={fmtN(t.games, '', 0)} />
        <Kpi label="Studios in PK charts now" value={t.charting_pk_now} /><Kpi label="Play installs (lower bound)" value={big(t.installs)} provenance="observed" /><Kpi label="Ratings" value={big(t.ratings)} /></div>
      <Card className="space-y-2 p-4 text-sm text-muted"><p>{q.data.meta.note}</p><div className="flex flex-wrap gap-1">{q.data.sources.map((s: any) => <Badge key={s.source}>{s.label}: {s.studios}</Badge>)}</div></Card>
      <Card className="p-3"><Input aria-label="Search studios" className="max-w-xs" placeholder="Search studio or genre" value={search} onChange={e => setSearch(e.target.value)} /></Card>
      <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>#</th><th>Studio</th><th>Games</th><th>In PK charts now</th><th>Best PK rank</th><th>In US charts</th><th>Play installs</th><th>Ratings</th><th>Avg rating</th><th>Genres</th><th>Country evidence</th></tr></thead><tbody>
        {rows.slice(0, 300).map((r, i) => <Fragment key={r.publisher_id}>
          <tr key={r.publisher_id}><td>{i + 1}</td><td><button className="text-left font-medium underline" onClick={() => setExpanded(expanded === r.publisher_id ? null : r.publisher_id)}>{r.name}</button><div className="text-xs text-muted">{r.store === 'ios' ? 'App Store' : 'Google Play'}{r.seller_name && r.seller_name !== r.name ? ` · ${r.seller_name}` : ''}</div></td>
            <td>{r.games}</td><td>{r.charting_pk_now || '—'}</td><td>{r.best_pk_rank_now ? `#${r.best_pk_rank_now}` : r.best_pk_rank_ever ? <span className="text-muted">#{r.best_pk_rank_ever} (past)</span> : '—'}</td><td>{r.charting_us_now || '—'}</td>
            <td>{big(r.installs)}</td><td>{big(r.ratings)}</td><td>{fmtN(r.avg_rating, '', 2)}</td><td className="text-xs">{r.genres.join(', ')}</td>
            <td><SourceCell s={r} onReview={user?.role !== 'viewer' ? () => setOpen(r.publisher_id) : undefined} /></td></tr>
          {open === r.publisher_id && <tr key={r.publisher_id + 'r'}><td colSpan={11}><ReviewForm id={r.publisher_id} current={r.review} onDone={() => setOpen(null)} /></td></tr>}
          {expanded === r.publisher_id && <tr key={r.publisher_id + 'g'}><td colSpan={11}><div className="flex flex-wrap gap-3 py-1 text-sm">{r.top_games.map(g => <Link key={g.id} className="rounded border px-2 py-1 hover:bg-gray-50 dark:hover:bg-white/5" to={`/apps/${g.id}`}>{g.name} <span className="text-xs text-muted">{g.genre} · ★{fmtN(g.rating, '', 1)} · {big(g.ratings)} ratings{g.installs ? ` · ${big(g.installs)}+ installs` : ''}{g.pk_rank_now ? ` · PK #${g.pk_rank_now}` : ''}</span></Link>)}
            <Link className="self-center underline" to={`/publishers/${r.publisher_id}`}>Full profile →</Link></div></td></tr>}
        </Fragment>)}
      </tbody></table>{!rows.length && <p className="p-5 text-sm text-muted">No Pakistani studios found yet.</p>}</Card>
    </>}
    <Candidates />
  </div>;
}

export function PkDevelopers() {
  const { user } = useAuth(); const q = useStudios('developers');
  const [search, setSearch] = useState(''); const [genre, setGenre] = useState(''); const [open, setOpen] = useState<number | null>(null);
  const all: Studio[] = q.data?.data ?? [];
  const rows = all.filter(r => (!genre || r.genres.includes(genre)) && (!search || r.name.toLowerCase().includes(search.toLowerCase())));
  return <div className="space-y-5">
    <PageHeader title="Pakistani Game Developers" subtitle="Directory of Pakistani studios: how long they have shipped, how often, which genres and engines" />
    {q.isLoading && <p>Loading…</p>}{q.isError && <Card className="p-5"><p role="alert">{q.error.message}</p></Card>}
    {q.data && <>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4"><Kpi label="Studios" value={all.length} provenance="observed" /><Kpi label="Shipped in last 12 months" value={q.data.active_12m} />
        <Kpi label="Median studio age" value={(() => { const y = all.map(r => r.years_active).filter((v): v is number => v != null).sort((a, b) => a - b); return y.length ? `${y[Math.floor(y.length / 2)]} yrs` : '—'; })()} hint="Since first collected release" />
        <Kpi label="Games" value={all.reduce((s, r) => s + r.games, 0)} /></div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="p-5"><h2 className="mb-3 font-semibold">Studios by year of first release</h2><BarList rows={q.data.founded_by_year.map(([y, n]: [string, number]) => ({ name: y, value: n }))} /></Card>
        <Card className="p-5"><h2 className="mb-3 font-semibold">Lead genre of each studio</h2><BarList rows={q.data.lead_genres.map(([g, n]: [string, number]) => ({ name: g, value: n }))} onPick={setGenre} /></Card></div>
      <Card className="p-4 text-sm text-muted">{q.data.meta.note}</Card>
      <Card className="flex flex-wrap gap-2 p-3"><Input aria-label="Search developers" className="max-w-xs" placeholder="Search studio" value={search} onChange={e => setSearch(e.target.value)} />
        {genre && <Button variant="ghost" onClick={() => setGenre('')}>Genre: {genre} ✕</Button>}<span className="ml-auto text-sm text-muted">{rows.length} studios</span></Card>
      <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Studio</th><th>Games</th><th>First release</th><th>Latest release</th><th>Years active</th><th>Releases, 12 months</th><th>Median days between releases</th><th>Genres</th><th>Engines (scanned)</th><th>Website</th><th>Country evidence</th></tr></thead><tbody>
        {rows.slice(0, 300).map(r => <Fragment key={r.publisher_id}>
          <tr key={r.publisher_id}><td><Link className="font-medium underline" to={`/publishers/${r.publisher_id}`}>{r.name}</Link><div className="text-xs text-muted">{r.top_games.slice(0, 3).map(g => g.name).join(', ')}</div></td>
            <td>{r.games}</td><td>{r.first_release ?? '—'}</td><td>{r.latest_release ?? '—'}</td><td>{fmtN(r.years_active)}</td><td>{r.releases_12m || '—'}</td><td>{fmtN(r.median_days_between_releases, '', 0)}</td>
            <td className="text-xs">{r.genres.join(', ')}</td><td className="text-xs">{r.engines.join(', ') || <Link className="text-muted underline" to="/sdk/explorer">scan a build</Link>}</td>
            <td className="text-xs">{r.website ? <a className="underline" href={r.website} target="_blank" rel="noreferrer">{r.website.replace(/^https?:\/\//, '').slice(0, 30)}</a> : '—'}</td>
            <td><SourceCell s={r} onReview={user?.role !== 'viewer' ? () => setOpen(r.publisher_id) : undefined} /></td></tr>
          {open === r.publisher_id && <tr key={r.publisher_id + 'r'}><td colSpan={11}><ReviewForm id={r.publisher_id} current={r.review} onDone={() => setOpen(null)} /></td></tr>}
        </Fragment>)}
      </tbody></table>{!rows.length && <p className="p-5 text-sm text-muted">No studios match.</p>}</Card>
    </>}
    <Candidates />
  </div>;
}
