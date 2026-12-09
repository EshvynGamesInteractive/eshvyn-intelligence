import { adViews, libraryViews } from "@/lib/advertising";
import { AdvertisingIntel, AdDataTools } from "./AdvertisingIntel";
import { useMemo, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useQuery, useQueryClient, useMutation } from '@tanstack/react-query';
import { api, post, del } from '@/lib/api';
import { Button, Card, Input, Select, PageHeader, Kpi } from '@/components/ui';
import { useAuth } from '@/lib/auth';
import { AdCreative as Creative, AdCreativeCard, BarList, daysRunning } from '@/components/AdCreativeCard';

const fresh = () => ({ title: '', advertiser: '', network: '', format: 'image', source_url: '', media_url: '', country: '', first_seen: new Date().toISOString().slice(0,10), last_seen: new Date().toISOString().slice(0,10), messaging: '', cta: '', publisher:'', campaign:'', placement:'', variation_group:'' });
const views = Object.fromEntries(Object.entries(adViews).filter(([key])=>libraryViews.includes(key)));
const PAGE = 48;
const count = (rows: Creative[], key: (c: Creative) => string | undefined) => {
  const m = new Map<string, number>();
  rows.forEach(r => { const k = key(r); if (k) m.set(k, (m.get(k) || 0) + 1); });
  return [...m.entries()].map(([name, value]) => ({ name, value })).sort((a, b) => b.value - a.value || a.name.localeCompare(b.name));
};

export function Advertising() {
 const {section='overview'}=useParams();
 return libraryViews.includes(section)?<CreativeLibrary/>:<AdvertisingIntel/>;
}

function Overview({ all, loading }: { all: Creative[]; loading: boolean }) {
  const nav = useNavigate();
  const weekAgo = new Date(Date.now() - 7 * 86400000).toISOString().slice(0, 10);
  const advertisers = count(all, c => c.advertiser);
  const games = count(all, c => c.promoted_app);
  const longest = [...all].sort((a, b) => (daysRunning(b) ?? 0) - (daysRunning(a) ?? 0)).slice(0, 6);
  const fresh7 = all.filter(c => c.first_seen >= weekAgo).sort((a, b) => b.first_seen.localeCompare(a.first_seen));
  const evergreen = all.filter(c => (daysRunning(c) ?? 0) >= 90).length;
  const v = (n: number) => loading ? '…' : n.toLocaleString();
  const open = (key: string, value: string) => nav(`/advertising/explorer?${key}=${encodeURIComponent(value)}`);
  return <div className="space-y-5">
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <Kpi label="Ads tracked" value={v(all.length)} hint="Public Google Ads samples + your own records" />
      <Kpi label="Advertisers" value={v(advertisers.length)} hint="Studios running these ads" />
      <Kpi label="Games promoted" value={v(games.length)} hint="Read from each ad's preview" />
      <Kpi label="Running 90+ days" value={v(evergreen)} hint="Long-running ads are usually the winners" />
    </div>
    <div className="grid gap-4 lg:grid-cols-3">
      <Card className="p-5 lg:col-span-1"><h2 className="mb-3 font-semibold">Top advertisers</h2><BarList rows={advertisers.slice(0, 10)} onPick={n => open('advertiser', n)} empty="No ads yet" /></Card>
      <Card className="p-5"><h2 className="mb-3 font-semibold">Most advertised games</h2><BarList rows={games.slice(0, 10)} onPick={n => open('game', n)} empty="Game names appear once ad previews are loaded" /></Card>
      <Card className="p-5"><h2 className="mb-3 font-semibold">Formats</h2><BarList rows={count(all, c => c.format)} />
        <h2 className="mb-3 mt-6 font-semibold">Countries</h2><BarList rows={count(all, c => c.country || 'Not supplied')} /></Card>
    </div>
    <section className="space-y-3">
      <div className="flex items-end justify-between gap-3"><div><h2 className="text-lg font-semibold">🔥 Longest-running ads</h2><p className="text-sm text-muted">Studios keep paying for ads that work: these have been shown the longest.</p></div><Link className="text-sm text-blue-700 underline dark:text-sky-300" to="/advertising/explorer?sort=longest">See all</Link></div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{longest.map(c => <AdCreativeCard key={c.id} c={c} compact />)}</div>
    </section>
    <section className="space-y-3">
      <div className="flex items-end justify-between gap-3"><div><h2 className="text-lg font-semibold">✨ New this week</h2><p className="text-sm text-muted">{fresh7.length ? `${fresh7.length} ads first seen in the last 7 days.` : 'No ads first seen in the last 7 days.'}</p></div>{fresh7.length > 0 && <Link className="text-sm text-blue-700 underline dark:text-sky-300" to="/advertising/explorer?sort=newest">See all</Link>}</div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{fresh7.slice(0, 6).map(c => <AdCreativeCard key={c.id} c={c} compact />)}</div>
    </section>
  </div>;
}

function CreativeLibrary() {
  const { section = 'overview' } = useParams();
  const [params, setParams] = useSearchParams();
  const { user } = useAuth();
  const canEdit = user?.role !== 'viewer';
  const qc = useQueryClient();
  const [q,setQ] = useState('');
  const [format,setFormat] = useState('');
  const [selected,setSelected] = useState<number[]>([]);
  const [editing,setEditing] = useState<number | null>(null);
  const [showForm,setShowForm] = useState(false);
  const [draft,setDraft] = useState(fresh);
  const [pendingDelete,setPendingDelete] = useState<number | null>(null);
  const [shown,setShown] = useState(PAGE);
  const advertiser = params.get('advertiser') || '';
  const game = params.get('game') || '';
  const sort = params.get('sort') || 'recent';
  const setParam = (key: string, value: string) => { const p = new URLSearchParams(params); value ? p.set(key, value) : p.delete(key); setParams(p, { replace: true }); setShown(PAGE); };
  const library = useQuery({queryKey:['advertising'], queryFn:()=>api<{data:Creative[]}>('/advertising/creatives')});
  const mutation = useMutation({mutationFn: async (action: {type:string; row?:Creative}) => {
    if(action.type==='save') return editing === null ? post('/advertising/creatives',draft) : api(`/advertising/creatives/${editing}`,{method:'PUT',body:JSON.stringify(draft)});
    if(action.type==='delete') return del(`/advertising/creatives/${action.row!.id}`);
    return post(`/advertising/creatives/${action.row!.id}/bookmark`,{bookmarked:!action.row!.bookmarked});
  }, onSuccess:(_,action)=>{qc.invalidateQueries({queryKey:['advertising']}); if(action.type==='save'){setShowForm(false);setDraft(fresh());setEditing(null);} setPendingDelete(null);}});
  const all = library.data?.data ?? [];
  const activeFormat = ['image','video','playable'].includes(section) ? section : format;
  const advertisers = useMemo(() => count(all, c => c.advertiser), [all]);
  const games = useMemo(() => count(all, c => c.promoted_app), [all]);
  const rows = useMemo(() => {
    const filtered = all.filter(r=>(!activeFormat || r.format===activeFormat) && (section!=='bookmarks'||r.bookmarked)
      && (!advertiser || r.advertiser===advertiser) && (!game || r.promoted_app===game)
      && (!q || [r.title,r.advertiser,r.network,r.country,r.messaging,r.cta,r.promoted_app].join(' ').toLowerCase().includes(q.toLowerCase())));
    const by: Record<string,(a:Creative,b:Creative)=>number> = {
      recent:(a,b)=>b.last_seen.localeCompare(a.last_seen)||b.id-a.id, newest:(a,b)=>b.first_seen.localeCompare(a.first_seen),
      longest:(a,b)=>(daysRunning(b)??0)-(daysRunning(a)??0), az:(a,b)=>(a.promoted_app||a.title).localeCompare(b.promoted_app||b.title)};
    return filtered.sort(by[sort] || by.recent);
  }, [all, activeFormat, section, advertiser, game, q, sort]);
  const compare = all.filter(r=>selected.includes(r.id));
  const edit = (row:Creative) => { const pick = Object.fromEntries(Object.keys(fresh()).map(k=>[k,(row as any)[k] ?? ''])); setDraft({...fresh(),...pick} as ReturnType<typeof fresh>);setEditing(row.id);setShowForm(true); };
  const filtersOn = !!(q || advertiser || game || format);
  return <div className="space-y-5">
    <PageHeader title={views[section] || 'Creative Explorer'} subtitle="Real ads from Google Ads Transparency (US & PK), refreshed daily, plus ads you add yourself" actions={canEdit && <Button onClick={()=>{setDraft(fresh());setEditing(null);setShowForm(true);}}>Add creative</Button>} />
    <nav className="flex flex-wrap gap-2">{Object.entries(views).map(([key,title])=><Link key={key} to={`/advertising/${key}`} className={`rounded-lg border px-3 py-2 text-sm ${section===key?'bg-blue-50 text-blue-700 dark:bg-sky-500/15 dark:text-sky-300':'bg-panel text-muted'}`}>{title}</Link>)}</nav>
    {library.isError && <Card className="p-5"><p role="alert">{library.error.message}</p><Button onClick={()=>library.refetch()}>Retry</Button></Card>}
    {section==='overview' && <Overview all={all} loading={library.isLoading} />}
    {showForm && <Card className="p-5"><form className="space-y-4" onSubmit={e=>{e.preventDefault();mutation.mutate({type:'save'});}}>
      <h2 className="font-semibold">{editing===null?'Add creative':'Edit creative'}</h2>
      <div className="grid sm:grid-cols-2 gap-4">{(['title','advertiser','network','source_url','media_url','country','first_seen','last_seen','cta','publisher','campaign','placement','variation_group'] as const).map(key=><label key={key} className="text-sm space-y-1"><span className="block capitalize">{key.replaceAll('_',' ')}{['title','advertiser','network','source_url','first_seen','last_seen'].includes(key)?' *':''}</span><Input aria-label={key.replaceAll('_',' ')} value={draft[key]} required={['title','advertiser','network','source_url','first_seen','last_seen'].includes(key)} type={key.endsWith('_url')?'url':key.endsWith('_seen')?'date':'text'} maxLength={key==='country'?2:undefined} placeholder={key==='country'?'PK (optional)':undefined} onChange={e=>setDraft({...draft,[key]:key==='country'?e.target.value.toUpperCase():e.target.value})}/></label>)}
      <label className="text-sm">Format<Select aria-label="Creative format" value={draft.format} onChange={e=>setDraft({...draft,format:e.target.value})}>{['image','video','playable','text','other'].map(f=><option key={f}>{f}</option>)}</Select></label></div>
      <label className="block text-sm">Creative messaging<textarea className="mt-1 block w-full border rounded-lg p-3 bg-panel" maxLength={5000} value={draft.messaging} onChange={e=>setDraft({...draft,messaging:e.target.value})}/></label>
      <div className="flex gap-2"><Button disabled={mutation.isPending} type="submit">Save creative</Button><Button type="button" variant="ghost" onClick={()=>setShowForm(false)}>Cancel</Button></div>
    </form></Card>}
    {mutation.isError && <p role="alert" className="text-red-600">{mutation.error.message}</p>}
    {section!=='overview' && <>
      <Card className="p-3"><div className="flex flex-wrap items-center gap-2">
        <Input className="max-w-xs" aria-label="Search creatives" placeholder="Search game, advertiser, CTA…" value={q} onChange={e=>{setQ(e.target.value);setShown(PAGE);}}/>
        <Select aria-label="Filter advertiser" value={advertiser} onChange={e=>setParam('advertiser',e.target.value)}><option value="">All advertisers ({advertisers.length})</option>{advertisers.map(a=><option key={a.name} value={a.name}>{a.name} ({a.value})</option>)}</Select>
        <Select aria-label="Filter game" value={game} onChange={e=>setParam('game',e.target.value)}><option value="">All games ({games.length})</option>{games.map(a=><option key={a.name} value={a.name}>{a.name} ({a.value})</option>)}</Select>
        {!['image','video','playable'].includes(section)&&<Select aria-label="Filter format" value={format} onChange={e=>{setFormat(e.target.value);setShown(PAGE);}}><option value="">All formats</option>{['image','video','playable','text','other'].map(f=><option key={f}>{f}</option>)}</Select>}
        <Select aria-label="Sort creatives" value={sort} onChange={e=>setParam('sort',e.target.value==='recent'?'':e.target.value)}><option value="recent">Recently seen</option><option value="newest">Newest first seen</option><option value="longest">Longest running</option><option value="az">Game A–Z</option></Select>
        {filtersOn && <Button variant="ghost" onClick={()=>{setQ('');setFormat('');setParams({},{replace:true});setShown(PAGE);}}>Clear</Button>}
        <span className="ml-auto text-sm text-muted">{rows.length.toLocaleString()} ads{section==='comparison'?' · tick up to 4 to compare':''}</span>
      </div></Card>
      {section==='comparison' && (compare.length<2 ? <Card className="p-5">Tick “Compare” on 2–4 ads below to see them side by side.</Card> : <section aria-label="Selected creatives" className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">{compare.map(c=><AdCreativeCard key={c.id} c={c}><Button variant="ghost" onClick={()=>setSelected(selected.filter(id=>id!==c.id))}>Remove</Button></AdCreativeCard>)}</section>)}
      {library.isLoading && <p>Loading ads…</p>}
      {!library.isLoading&&!library.isError&&rows.length===0&&<Card className="p-10 text-center"><h2 className="font-semibold">{all.length?'No matching ads':'No ads yet'}</h2><p className="text-muted mt-2">{all.length?'Adjust your search or filters.':'Ads from top chart studios are added automatically with the daily collection. You can also add your own.'}</p></Card>}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">{rows.slice(0,shown).map(row=><AdCreativeCard key={row.id} c={row}>
        <div className="flex flex-wrap items-center gap-1">
          {canEdit&&<><Button size="sm" variant="ghost" disabled={mutation.isPending} onClick={()=>mutation.mutate({type:'bookmark',row})}>{row.bookmarked?'★ Saved':'☆ Save'}</Button><Button size="sm" variant="ghost" onClick={()=>edit(row)}>Edit</Button><Button size="sm" variant="ghost" onClick={()=>setPendingDelete(row.id)}>Delete</Button></>}
          <label className="ml-auto flex items-center gap-1 text-xs"><input type="checkbox" aria-label={`Compare ${row.title}`} checked={selected.includes(row.id)} disabled={!selected.includes(row.id)&&selected.length>=4} onChange={e=>setSelected(e.target.checked?[...selected,row.id]:selected.filter(id=>id!==row.id))}/>Compare</label>
        </div>
        {pendingDelete===row.id&&<div className="mt-2 text-sm">Remove this ad permanently?<div className="mt-1 flex gap-2"><Button size="sm" disabled={mutation.isPending} onClick={()=>mutation.mutate({type:'delete',row})}>Confirm delete</Button><Button size="sm" variant="ghost" onClick={()=>setPendingDelete(null)}>Cancel</Button></div></div>}
      </AdCreativeCard>)}</div>
      {rows.length>shown && <div className="text-center"><Button variant="ghost" onClick={()=>setShown(shown+PAGE)}>Show more ({(rows.length-shown).toLocaleString()} left)</Button></div>}
    </>}
    <AdDataTools/>
    <p className="text-xs text-muted">Public ads are samples from Google Ads Transparency Center (US & PK), not every ad a studio runs. “Days running” is Google's count of days shown; spend and impressions are never guessed.</p>
  </div>;
}
