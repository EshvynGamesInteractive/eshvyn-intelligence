import { Fragment, useEffect, useMemo, useState } from 'react';
import { Link, Navigate, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, del, post } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { Badge, Button, Card, Input, Kpi, PageHeader, Select } from '@/components/ui';
import { BarList } from '@/components/AdCreativeCard';
import { assistantViews, fmtN, genaiViews } from '@/lib/intel';
import { GroupTable, ImportBox, SeriesChart, useSummary } from './IntelData';

type Models = { available: boolean; models: string[]; message?: string };
type BStat = { brand: string; answers: number; mentions: number; mention_rate_pct: number | null; avg_rank: number | null; share_of_voice_pct: number | null };
type Vis = { runs: number; models: string[]; brands: { name: string; kind: string }[]; overall: BStat[]; by_model: { model: string; answers: number; brands: BStat[] }[];
  by_category: { category: string; answers: number; brands: BStat[] }[]; by_day: Record<string, any>[];
  prompts: { id: number; prompt: string; category: string; answers: number; brands: BStat[]; latest: { model: string; ran_at: string; answer: string; mentioned: string[] }[] }[]; meta: { note: string } };

function useModels() { return useQuery({ queryKey: ['genai', 'models'], queryFn: () => api<Models>('/genai/models') }); }

function ModelBox({ value, set }: { value: string; set: (v: string) => void }) {
  const m = useModels();
  const first = m.data?.models[0];
  useEffect(() => { if (first && (!value || !m.data?.models.includes(value))) set(first); }, [first, value, m.data, set]);
  if (m.isLoading) return <span className="text-sm text-muted">Checking local models…</span>;
  if (!m.data?.available || !m.data.models.length) return <Card className="w-full space-y-2 border-amber-300 p-4 text-sm">
    <p className="font-medium">Local AI is off</p><p className="text-muted">{m.data?.message || 'Ollama is running but has no text model.'} Then press Refresh. Nothing is sent to a paid or cloud AI.</p>
    <pre className="rounded bg-gray-50 p-2 text-xs dark:bg-white/5">ollama serve{'\n'}ollama pull llama3.2</pre><Button variant="ghost" onClick={() => m.refetch()}>Refresh</Button></Card>;
  return <Select aria-label="Local model" value={value || first} onChange={e => set(e.target.value)}>{m.data.models.map(x => <option key={x}>{x}</option>)}</Select>;
}

function StatTable({ rows, label = 'Brand' }: { rows: BStat[]; label?: string }) {
  return <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>{label}</th><th>Mention rate</th><th>Mentions / answers</th><th>Avg. rank when named</th><th>Share of voice</th></tr></thead><tbody>
    {rows.map(r => <tr key={r.brand}><td>{r.brand}</td><td className="min-w-32"><span className="tabular-nums">{fmtN(r.mention_rate_pct, '%')}</span><div className="mt-1 h-1.5 rounded bg-gray-100 dark:bg-white/10"><div className="h-1.5 rounded bg-brand-500" style={{ width: `${r.mention_rate_pct ?? 0}%` }} /></div></td>
      <td>{r.mentions} / {r.answers}</td><td>{fmtN(r.avg_rank, '', 2)}</td><td>{fmtN(r.share_of_voice_pct, '%')}</td></tr>)}</tbody></table></Card>;
}

function Panel() {
  const { user } = useAuth(); const qc = useQueryClient();
  const p = useQuery({ queryKey: ['genai', 'panel'], queryFn: () => api<{ brands: { id: number; name: string; kind: string; aliases: string[] }[]; prompts: { id: number; prompt: string; category: string; runs: number }[]; suggested_brands: string[] }>('/genai/panel') });
  const inv = () => { qc.invalidateQueries({ queryKey: ['genai'] }); };
  const [brand, setBrand] = useState(''); const [kind, setKind] = useState('own'); const [aliases, setAliases] = useState('');
  const [prompt, setPrompt] = useState(''); const [cat, setCat] = useState('General'); const [model, setModel] = useState('');
  const addB = useMutation({ mutationFn: (b: { name: string; kind: string; aliases: string[] }) => post('/genai/brands', b), onSuccess: () => { setBrand(''); setAliases(''); inv(); } });
  const addP = useMutation({ mutationFn: () => post('/genai/prompts', { prompt, category: cat }), onSuccess: () => { setPrompt(''); inv(); } });
  const run = useMutation({ mutationFn: () => post('/genai/panel/run', { model }), onSuccess: inv });
  const rm = useMutation({ mutationFn: (path: string) => del(path), onSuccess: inv });
  if (user?.role === 'viewer') return null;
  return <Card className="space-y-4 p-5">
    <h2 className="font-semibold">Prompt panel</h2>
    <p className="text-sm text-muted">Write the questions players would ask an AI assistant (without naming brands), add your brand and competitors, then run the panel on a local model. Each run records which brands the answer names and in what order.</p>
    <div className="grid gap-5 lg:grid-cols-2">
      <div className="space-y-2"><h3 className="text-sm font-medium">Brands</h3>
        <form className="flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); addB.mutate({ name: brand, kind, aliases: aliases.split(',').map(a => a.trim()).filter(Boolean) }); }}>
          <Input aria-label="Brand name" className="max-w-48" placeholder="Brand or game name" value={brand} onChange={e => setBrand(e.target.value)} required />
          <Input aria-label="Brand aliases" className="max-w-48" placeholder="Aliases, comma separated" value={aliases} onChange={e => setAliases(e.target.value)} />
          <Select aria-label="Brand kind" value={kind} onChange={e => setKind(e.target.value)}><option value="own">Yours</option><option value="competitor">Competitor</option></Select><Button>Add</Button></form>
        <div className="flex flex-wrap gap-2">{p.data?.brands.map(b => <span key={b.id} className="flex items-center gap-1 rounded border px-2 py-1 text-sm">{b.name}{b.kind === 'own' && <Badge tone="teal">yours</Badge>}<button aria-label={`Remove ${b.name}`} className="text-muted" onClick={() => rm.mutate(`/genai/brands/${b.id}`)}>×</button></span>)}</div>
        {!!p.data?.suggested_brands.length && <p className="text-xs text-muted">From your tracked apps: {p.data.suggested_brands.map(n => <button key={n} className="mr-2 underline" onClick={() => addB.mutate({ name: n, kind: 'competitor', aliases: [] })}>+ {n}</button>)}</p>}
      </div>
      <div className="space-y-2"><h3 className="text-sm font-medium">Prompts</h3>
        <form className="flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); addP.mutate(); }}>
          <Input aria-label="Prompt" className="min-w-64 flex-1" placeholder="e.g. What is the best offline ludo game for Android?" value={prompt} onChange={e => setPrompt(e.target.value)} required minLength={5} />
          <Input aria-label="Prompt category" className="max-w-36" placeholder="Category" value={cat} onChange={e => setCat(e.target.value)} /><Button>Add</Button></form>
        {addP.isError && <p role="alert" className="text-sm text-red-600">{addP.error.message}</p>}
        <ul className="max-h-48 space-y-1 overflow-y-auto text-sm">{p.data?.prompts.map(x => <li key={x.id} className="flex justify-between gap-2"><span><Badge>{x.category}</Badge> {x.prompt} <span className="text-xs text-muted">· {x.runs} runs</span></span><button aria-label="Remove prompt" className="text-muted" onClick={() => rm.mutate(`/genai/prompts/${x.id}`)}>×</button></li>)}</ul>
      </div></div>
    <div className="flex flex-wrap items-center gap-2 border-t pt-3"><ModelBox value={model} set={setModel} />
      <Button disabled={!model || run.isPending || !p.data?.brands.length || !p.data?.prompts.length} onClick={() => run.mutate()}>{run.isPending ? 'Asking the model… (can take a few minutes)' : 'Run panel now'}</Button>
      {run.isError && <span role="alert" className="text-sm text-red-600">{run.error.message}</span>}{run.data && <span role="status" className="text-sm">Ran {run.data.ran} prompts on {run.data.model}{run.data.skipped ? ` (${run.data.skipped} left: run again)` : ''}.</span>}</div>
  </Card>;
}

function AiTraffic({ trends }: { trends?: boolean }) {
  const s = useSummary('web', { group: 'ai_platform', nonempty: 'ai_platform' });
  const all = useSummary('web', {});
  const plat = s.data?.groups ?? [];
  const byDay = useMemo(() => {
    if (!trends) return [];
    return s.data?.daily ?? [];
  }, [s.data, trends]);
  const share = all.data?.totals.visits ? (s.data?.totals.visits ?? 0) / all.data.totals.visits * 100 : null;
  return <div className="space-y-4">
    <Card className="p-4 text-sm text-muted">Visits to your websites whose referrer is an AI assistant (chatgpt.com, perplexity.ai, gemini.google.com, copilot.microsoft.com, claude.ai, deepseek.com, meta.ai...), from your imported web analytics. Import it in <Link className="underline" to="/web/explorer">Web Intelligence</Link>.</Card>
    {all.data?.all_rows === 0 ? <ImportBox dataset="web" title="web analytics" /> : <>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4"><Kpi label="AI referral visits" value={fmtN(s.data?.totals.visits, '', 0)} provenance="first_party" /><Kpi label="Share of all visits" value={fmtN(share, '%', 2)} /><Kpi label="AI platforms seen" value={plat.length} /><Kpi label="AI conversions" value={fmtN(s.data?.totals.conversions, '', 0)} /></div>
      <Card className="p-5"><SeriesChart data={byDay.length ? byDay : s.data?.daily ?? []} keys={[{ key: 'visits', label: 'AI referral visits' }, { key: 'conversions', label: 'Conversions' }]} /></Card>
      <GroupTable dataset="web" rows={plat} label="AI assistant" />
      {!plat.length && <p className="text-sm text-muted">No AI-assistant referrers in your imported data yet. Make sure the export includes the session source / referrer column.</p>}</>}
  </div>;
}

export function GenAI() {
  const { section = 'overview' } = useParams();
  const v = useQuery({ queryKey: ['genai', 'visibility'], queryFn: () => api<Vis>('/genai/visibility'), enabled: !['referrals', 'trends'].includes(section) });
  const d = v.data; const [open, setOpen] = useState<number | null>(null);
  const own = d?.overall.find(b => d.brands.find(x => x.name === b.brand)?.kind === 'own');
  return <div className="space-y-5">
    <PageHeader title={genaiViews[section] || 'Generative AI'} subtitle="How AI assistants talk about your games, measured with your own prompt panel on free local models, plus AI referral traffic to your sites" />
    {['visibility', 'prompts', 'categories', 'overview', 'platforms'].includes(section) && <Panel />}
    {d && ['visibility', 'prompts', 'categories', 'overview', 'platforms'].includes(section) && <Card className="p-4 text-sm text-muted">{d.meta.note}</Card>}
    {section === 'overview' && d && <>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4"><Kpi label="Answers collected" value={d.runs} /><Kpi label="Models used" value={d.models.length} hint={d.models.join(', ')} /><Kpi label="Your mention rate" value={fmtN(own?.mention_rate_pct, '%')} hint={own?.brand} /><Kpi label="Your share of voice" value={fmtN(own?.share_of_voice_pct, '%')} /></div>
      <StatTable rows={d.overall} /><AiTraffic /></>}
    {section === 'visibility' && d && <><StatTable rows={d.overall} />
      {d.by_day.length > 1 && <Card className="p-5"><h2 className="mb-2 font-semibold">Mention rate by run day</h2><SeriesChart data={d.by_day} keys={d.brands.map(b => ({ key: b.name, label: b.name }))} unit="%" /></Card>}</>}
    {section === 'platforms' && d && <>{d.by_model.map(m => <div key={m.model} className="space-y-2"><h2 className="font-semibold">{m.model} <span className="text-sm font-normal text-muted">· {m.answers} answers</span></h2><StatTable rows={m.brands} /></div>)}
      {!d.by_model.length && <Card className="p-6 text-sm text-muted">Run the panel on two or more local models to compare them.</Card>}<h2 className="font-semibold">Traffic from commercial AI assistants</h2><AiTraffic /></>}
    {section === 'categories' && d && <>{d.by_category.map(c => <div key={c.category} className="space-y-2"><h2 className="font-semibold">{c.category} <span className="text-sm font-normal text-muted">· {c.answers} answers</span></h2>
      <Card className="p-5"><BarList rows={c.brands.filter(b => b.mentions).map(b => ({ name: `${b.brand} · ${fmtN(b.share_of_voice_pct, '%')} SoV`, value: b.mentions }))} empty="No tracked brand was named in this category" /></Card></div>)}
      {!d.by_category.length && <Card className="p-6 text-sm text-muted">Give prompts a category (e.g. Board, Racing, Kids) and run the panel.</Card>}</>}
    {section === 'prompts' && d && <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Prompt</th><th>Category</th><th>Answers</th><th>Brands named</th><th /></tr></thead><tbody>
      {d.prompts.map(p => <Fragment key={p.id}><tr><td className="max-w-md">{p.prompt}</td><td>{p.category}</td><td>{p.answers}</td><td>{p.brands.filter(b => b.mentions).map(b => `${b.brand} (${fmtN(b.mention_rate_pct, '%', 0)})`).join(', ') || <span className="text-muted">none</span>}</td>
        <td><Button variant="ghost" onClick={() => setOpen(open === p.id ? null : p.id)}>{open === p.id ? 'Hide' : 'Answers'}</Button></td></tr>
        {open === p.id && <tr><td colSpan={5}>{p.latest.map((a, i) => <div key={i} className="mb-3"><p className="text-xs text-muted">{a.model} · {a.ran_at.slice(0, 16).replace('T', ' ')} · named: {a.mentioned.join(', ') || 'none'}</p><pre className="whitespace-pre-wrap font-sans text-sm">{a.answer}</pre></div>)}</td></tr>}</Fragment>)}
    </tbody></table>{!d.prompts.length && <p className="p-5 text-sm text-muted">No answers yet. Add prompts and run the panel.</p>}</Card>}
    {section === 'referrals' && <AiTraffic />}
    {section === 'trends' && <AiTraffic trends />}
  </div>;
}

/* ------------------------------------------------------------------ AI Assistant */
type Report = { id: number; kind: string; title: string; model: string; created_at: string; text?: string; context?: any };

function Markdown({ text }: { text: string }) {
  return <div className="space-y-1 text-sm leading-relaxed">{text.split('\n').map((l, i) => {
    const b = (s: string) => s.split(/(\*\*[^*]+\*\*)/).map((p, j) => p.startsWith('**') ? <b key={j}>{p.slice(2, -2)}</b> : p);
    if (/^#{1,6}\s/.test(l)) return <h3 key={i} className="pt-3 font-semibold">{b(l.replace(/^#+\s/, ''))}</h3>;
    if (/^\s*[-*]\s/.test(l)) return <p key={i} className="pl-4">• {b(l.replace(/^\s*[-*]\s/, ''))}</p>;
    if (/^\s*\d+\.\s/.test(l)) return <p key={i} className="pl-4">{b(l.trim())}</p>;
    return l.trim() ? <p key={i}>{b(l)}</p> : <div key={i} className="h-1" />;
  })}</div>;
}

export function Assistant() {
  const { section = '' } = useParams();
  // Ask Eshvyn and Market Reports are turned off: old links land on the Opportunity Generator.
  return assistantViews[section] ? <AssistantPage key={section} /> : <Navigate to="/assistant/opportunities" replace />;
}

function AssistantPage() {
  const { section = 'opportunities' } = useParams(); const qc = useQueryClient(); const { user } = useAuth();
  const [model, setModel] = useState(''); const [question, setQuestion] = useState(''); const [store, setStore] = useState('google_play'); const [country, setCountry] = useState('pk');
  const [current, setCurrent] = useState<Report | null>(null); const [showCtx, setShowCtx] = useState(false);
  const list = useQuery({ queryKey: ['assistant', section], queryFn: () => api<{ data: Report[] }>('/genai/assistant/reports', { params: { kind: section } }) });
  const run = useMutation({ mutationFn: () => post<Report>('/genai/assistant/run', { kind: section, model, question, store, country }), onSuccess: r => { setCurrent(r); qc.invalidateQueries({ queryKey: ['assistant'] }); } });
  const open = useMutation({ mutationFn: (id: number) => api<Report>(`/genai/assistant/reports/${id}`), onSuccess: r => setCurrent(r) });
  const remove = useMutation({ mutationFn: (id: number) => del(`/genai/assistant/reports/${id}`), onSuccess: () => { setCurrent(null); qc.invalidateQueries({ queryKey: ['assistant'] }); } });
  const concepts = useQuery({ queryKey: ['assistant', 'concepts', store, country], enabled: section === 'opportunities' || section === 'roadmap',
    queryFn: () => api<{ data: { rank: number; concept: string; charting_examples: number; collected_supply: number; demand_supply_ratio: number; suggested_slot: string; evidence: { id: number; name: string }[] }[]; meta: { method: string } }>('/gameiq/concepts', { params: { store, country, limit: 30 } }) });
  const placeholder = { ask: 'e.g. Which genres are over-represented in Pakistan’s top free chart, and who are the leading publishers?', report: 'Optional focus, e.g. “focus on casual and board games”', opportunities: 'Optional constraints, e.g. “2-person team, 3-month builds, hyper-casual or casual”', roadmap: 'Optional constraints, e.g. “one soft launch per month, Unity, offline-first”' }[section];
  return <div className="space-y-5">
    <PageHeader title={assistantViews[section] || 'AI Assistant'} subtitle="Answers and reports written by a free local model, only from the chart, market and Game IQ evidence in this database" />
    {user?.role !== 'viewer' && <Card className="space-y-3 p-5">
      <div className="flex flex-wrap items-center gap-2"><ModelBox value={model} set={setModel} />
        <Select aria-label="Store" value={store} onChange={e => setStore(e.target.value)}><option value="google_play">Google Play</option><option value="ios">App Store</option></Select>
        <Select aria-label="Country" value={country} onChange={e => setCountry(e.target.value)}><option value="pk">Pakistan</option><option value="us">United States</option></Select></div>
      <textarea aria-label="Question" rows={3} className="w-full rounded border bg-panel p-2 text-sm" placeholder={placeholder} value={question} onChange={e => setQuestion(e.target.value)} />
      <div className="flex flex-wrap items-center gap-2"><Button disabled={!model || run.isPending || (section === 'ask' && question.trim().length < 3)} onClick={() => run.mutate()}>{run.isPending ? 'Writing… (a local model can take a minute or two)' : section === 'ask' ? 'Ask' : 'Generate'}</Button>
        {run.isError && <span role="alert" className="text-sm text-red-600">{run.error.message}</span>}</div>
    </Card>}
    {(section === 'opportunities' || section === 'roadmap') && <Card className="overflow-x-auto"><h2 className="p-4 pb-0 font-semibold">Evidence: Game IQ concept ranking ({country.toUpperCase()}, {store === 'google_play' ? 'Google Play' : 'App Store'})</h2><p className="px-4 text-xs text-muted">{concepts.data?.meta.method}</p>
      <table className="data-table"><thead><tr><th>#</th><th>Concept</th><th>Charting examples</th><th>Collected supply</th><th>Demand/supply</th><th>Slot</th><th>Examples</th></tr></thead><tbody>
        {(concepts.data?.data ?? []).map(c => <tr key={c.rank}><td>{c.rank}</td><td>{c.concept}</td><td>{c.charting_examples}</td><td>{c.collected_supply}</td><td>{c.demand_supply_ratio}</td><td>{c.suggested_slot}</td><td>{c.evidence.map(e => <Link key={e.id} className="mr-2 underline" to={`/apps/${e.id}`}>{e.name}</Link>)}</td></tr>)}</tbody></table>
      {concepts.data && !concepts.data.data.length && <p className="p-4 text-sm text-muted">No concepts yet: collect charts (Fetch data) and run Game IQ tagging.</p>}</Card>}
    {current && <Card className="space-y-3 p-5"><div className="flex flex-wrap items-center gap-2"><h2 className="font-semibold">{current.title}</h2><Badge tone="violet">AI-written · {current.model}</Badge><span className="text-xs text-muted">{current.created_at.slice(0, 16).replace('T', ' ')}</span>
      <span className="ml-auto flex gap-2"><Button variant="ghost" onClick={() => navigator.clipboard?.writeText(current.text || '')}>Copy</Button><Button variant="ghost" onClick={() => setShowCtx(!showCtx)}>{showCtx ? 'Hide evidence' : 'Show evidence'}</Button>{user?.role !== 'viewer' && <Button variant="ghost" onClick={() => remove.mutate(current.id)}>Delete</Button>}</span></div>
      <p className="text-xs text-muted">Written by a local model from the evidence below. Check figures against the evidence before acting; the model can still make mistakes.</p>
      <Markdown text={current.text || ''} />
      {showCtx && <pre className="max-h-96 overflow-auto rounded bg-gray-50 p-3 text-xs dark:bg-white/5">{JSON.stringify(current.context, null, 2)}</pre>}</Card>}
    <Card className="p-4"><h2 className="mb-2 font-semibold">Saved</h2><ul className="space-y-1 text-sm">{(list.data?.data ?? []).map(r => <li key={r.id}><button className="underline" onClick={() => open.mutate(r.id)}>{r.title}</button> <span className="text-xs text-muted">· {r.model} · {r.created_at.slice(0, 10)}</span></li>)}</ul>
      {!list.data?.data.length && <p className="text-sm text-muted">Nothing saved yet.</p>}</Card>
  </div>;
}
