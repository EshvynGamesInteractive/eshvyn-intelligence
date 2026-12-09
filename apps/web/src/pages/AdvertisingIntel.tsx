import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, del, post } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { adViews } from '@/lib/advertising';
import { Button, Card, Input, Select, PageHeader } from '@/components/ui';

type Creative = {id:number; title:string; advertiser:string; network:string; format:string; first_seen:string; last_seen:string; source_url:string; messaging:string; cta:string; variation_group?:string; ai_analysis?:{text:string;model:string;at:string}};
type Metric = {rows:number; impressions:number|null; impressions_rows:number; clicks:number|null; clicks_rows:number; installs:number|null; installs_rows:number; spend:Record<string,number>; ctr:number|null; ctr_rows:number; cpi:Record<string,{value:number|null;rows:number}>};
type Group = Metric & {name:string;creatives:number;creative_ids:number[]};
type Analysis = {creatives:Creative[];groups:Record<string,Group[]>;daily:(Metric & {date:string})[];totals:Metric;terms:{term:string;creatives:number}[];scope:string;sources:string[]};
const fmt = (n:number|null|undefined) => n==null?'—':n.toLocaleString(undefined,{maximumFractionDigits:2});
const money = (m:Record<string,number>) => Object.entries(m).map(([cc,n])=>`${cc} ${fmt(n)}`).join(' · ')||'—';
const template = 'creative_id,date,country,publisher,placement,currency,impressions,clicks,installs,spend\n';

export function AdDataTools() {
 const {user} = useAuth(); const qc=useQueryClient();
 const [open,setOpen]=useState(false); const [csv,setCsv]=useState(template); const [source,setSource]=useState('');
 const [preview,setPreview]=useState<any>(null); const [term,setTerm]=useState(''); const [query,setQuery]=useState('');
 const pubs=useQuery({queryKey:['ad-publishers',query],queryFn:()=>api<{data:{id:number;name:string;store:string}[]}>('/advertising/discover',{params:{q:query}}),enabled:query.length>=2});
 const refresh=()=>{qc.invalidateQueries({queryKey:['advertising']});qc.invalidateQueries({queryKey:['ad-analysis']});};
 const importing=useMutation({mutationFn:(preview:boolean)=>post('/advertising/reports/import',{csv,source,preview}),onSuccess:r=>{setPreview(r);refresh();}});
 const discover=useMutation({mutationFn:(id:number)=>post('/advertising/discover/'+id),onSuccess:refresh});
 if(user?.role==='viewer') return null;
 return <Card className="p-4 space-y-3"><Button variant="ghost" onClick={()=>setOpen(!open)}>{open?'Hide data tools':'Add live ad samples / import performance report'}</Button>{open&&<div className="grid lg:grid-cols-2 gap-6">
 <section className="space-y-3"><h2 className="font-semibold">Public ad discovery</h2><p className="text-sm text-muted">Find a studio already in your app database, then fetch its Google Ads Transparency samples. US/PK coverage only; Google may rate-limit requests.</p><form className="flex gap-2" onSubmit={e=>{e.preventDefault();setQuery(term.trim());}}><Input aria-label="Find advertising studio" placeholder="Studio name" value={term} onChange={e=>setTerm(e.target.value)} minLength={2} required/><Button>Find studio</Button></form>
 {pubs.isFetching&&<p>Searching studios…</p>}{pubs.isError&&<p role="alert">{pubs.error.message}</p>}{pubs.data?.data.length===0&&<p>No local match. <Link className="underline" to="/search">Search the studio in App Discovery</Link> first.</p>}
 <div className="max-h-64 overflow-y-auto space-y-2">{pubs.data?.data.map(p=><div className="flex justify-between gap-2" key={p.id}><span>{p.name} <small>{p.store}</small></span><Button disabled={discover.isPending} onClick={()=>discover.mutate(p.id)}>Fetch ads</Button></div>)}</div>
 {discover.isPending&&<p>Fetching public samples…</p>}{discover.isError&&<p role="alert">{discover.error.message}</p>}{discover.data&&<p role="status">{discover.data.added} added. {discover.data.message}</p>}</section>
 <section className="space-y-3"><h2 className="font-semibold">Import daily performance CSV</h2><p className="text-sm text-muted">One non-overlapping row per creative ID, date, country, publisher and placement. Re-import replaces that slice, including blanks. Never mix totals and placement breakdowns. Blank metrics mean unknown; zero means measured zero. Spend requires currency.</p>
 <Input aria-label="Report source" placeholder="Report source, e.g. Google Ads account export" value={source} onChange={e=>{setSource(e.target.value);setPreview(null);}}/>
 <input aria-label="Choose report CSV" type="file" accept=".csv,text/csv" onChange={async e=>{const f=e.target.files?.[0];if(f){if(f.size>2000000){setPreview({error:'File exceeds 2 MB'});return;}setCsv(await f.text());setPreview(null);}}}/>
 <textarea aria-label="Performance CSV" rows={5} className="w-full bg-panel border rounded p-2 font-mono text-xs" value={csv} onChange={e=>{setCsv(e.target.value);setPreview(null);}}/>
 <div className="flex gap-2"><Button disabled={importing.isPending||!source.trim()} onClick={()=>importing.mutate(true)}>Preview import</Button>{preview?.preview&&<Button disabled={importing.isPending} onClick={()=>importing.mutate(false)}>Import {preview.rows} rows</Button>}</div>
 {importing.isError&&<p role="alert">{importing.error.message}</p>}{preview&&<div role="status" className="text-sm">{preview.error||`${preview.preview?'Preview':'Imported'}: ${preview.rows} rows · ${preview.new} new · ${preview.replaced} replaced`}{preview.sample&&<pre className="overflow-auto max-h-40 text-xs mt-2">{JSON.stringify(preview.sample,null,2)}</pre>}</div>}</section>
 </div>}</Card>;
}

type Library = {key:'meta'|'tiktok'; name:string; source:string; configured:boolean; hint:string; status:string|null; message:string; checked_at:string|null;
 teammates_connected:number; studios_checked:number; studios_matched:number; ads:number; matches:{advertisers:string[];ads:number}[]};
const SETUP:Record<string,{steps:string[];url:string}> = {
 meta:{url:'https://www.facebook.com/ads/library/api',steps:['Confirm your identity and location at facebook.com/ads/library/api (Meta requires this for Ad Library API access).','Create an app at developers.facebook.com and generate a long-lived user access token (Graph API Explorer → your app → Generate token).']},
 tiktok:{url:'https://developers.tiktok.com/products/commercial-content-api',steps:['Apply for the Commercial Content API at developers.tiktok.com (TikTok reviews each application).','After approval, open your research project and copy its client key and client secret.']},
};
const STATUS:Record<string,[string,string]> = {ok:['Connected','bg-emerald-100 text-emerald-800'],rate_limited:['Connected · rate limited','bg-amber-100 text-amber-800'],
 unchecked:['Saved · not checked yet','bg-amber-100 text-amber-800'],error:['Connected · last run failed','bg-amber-100 text-amber-800'],auth:['Key not working','bg-red-100 text-red-800']};

function KeyForm({l,onDone}:{l:Library;onDone:()=>void}) {
 const [token,setToken]=useState(''); const [ck,setCk]=useState(''); const [cs,setCs]=useState('');
 const save=useMutation({mutationFn:()=>api(`/advertising/libraries/${l.key}/key`,{method:'PUT',body:JSON.stringify(l.key==='meta'?{token}:{client_key:ck,client_secret:cs})}),
  onSuccess:()=>{setToken('');setCk('');setCs('');onDone();}});
 const ready=l.key==='meta'?token.trim():ck.trim()&&cs.trim();
 return <form className="space-y-2" onSubmit={e=>{e.preventDefault();if(ready)save.mutate();}}>
  {l.key==='meta'?<Input type="password" autoComplete="off" aria-label="Your Meta access token" placeholder="Your Meta access token" value={token} onChange={e=>setToken(e.target.value)}/>
   :<><Input autoComplete="off" aria-label="Your TikTok client key" placeholder="Your TikTok client key" value={ck} onChange={e=>setCk(e.target.value)}/>
     <Input type="password" autoComplete="off" aria-label="Your TikTok client secret" placeholder="Your TikTok client secret" value={cs} onChange={e=>setCs(e.target.value)}/></>}
  <Button type="submit" disabled={!ready||save.isPending}>{save.isPending?'Checking key…':l.configured?'Replace key':'Check and save key'}</Button>
  {save.isError&&<p role="alert" className="text-sm text-red-700">{save.error.message}</p>}
  <p className="text-xs text-muted">Checked with one request to {l.source}, then stored encrypted. It is never shown again, not even to admins.</p>
 </form>;
}

export function AdLibraries() {
 const {user}=useAuth(); const qc=useQueryClient(); const [replace,setReplace]=useState<string|null>(null);
 const q=useQuery({queryKey:['ad-libraries'],queryFn:()=>api<{libraries:Library[];note:string}>('/advertising/libraries')});
 const refresh=()=>{qc.invalidateQueries({queryKey:['ad-libraries']});qc.invalidateQueries({queryKey:['ad-analysis']});qc.invalidateQueries({queryKey:['advertising']});};
 const scan=useMutation({mutationFn:(network:string)=>post('/advertising/libraries/scan',{network,limit:10}),onSettled:refresh});
 const remove=useMutation({mutationFn:(network:string)=>del(`/advertising/libraries/${network}/key`),onSettled:refresh});
 if(!q.data) return q.isError?<Card className="p-4"><p role="alert">{q.error.message}</p></Card>:null;
 const canEdit=user?.role!=='viewer';
 return <Card className="p-5 space-y-4"><div><h2 className="font-semibold">More ad networks: connect your own keys</h2><p className="text-sm text-muted">{q.data.note}</p></div>
 <div className="grid lg:grid-cols-2 gap-4">{q.data.libraries.map(l=>{const [label,tone]=l.configured?STATUS[l.status??'unchecked']??STATUS.unchecked:['Not connected','bg-gray-100 text-gray-700'];
  return <section key={l.key} className="rounded-lg border p-4 space-y-2">
  <div className="flex items-center gap-2"><h3 className="font-semibold">{l.name}</h3><span className={'ml-auto shrink-0 rounded px-2 py-0.5 text-xs '+tone}>{label}</span></div>
  {l.teammates_connected>0&&<p className="text-xs text-muted">{l.teammates_connected} teammate{l.teammates_connected>1?'s have':' has'} connected their own key; their ads already appear in this workspace.</p>}
  {l.configured&&<>
   <p className="text-sm">Your key {l.hint} · {l.studios_checked} studios checked · {l.studios_matched} found · {l.ads} ads{l.checked_at?` · last check ${l.checked_at.slice(0,16).replace('T',' ')}`:''}</p>
   {l.message&&<p role="alert" className={'text-sm '+(l.status==='auth'?'text-red-700':'text-amber-800')}>{l.message}</p>}
   {l.matches.length>0&&<p className="text-xs text-muted">Top: {l.matches.slice(0,6).map(m=>`${m.advertisers.join(' / ')} (${m.ads})`).join(' · ')}</p>}
   {canEdit&&<div className="flex flex-wrap gap-2">
    <Button disabled={scan.isPending||l.status==='auth'} onClick={()=>scan.mutate(l.key)}>{scan.isPending&&scan.variables===l.key?'Checking 10 studios…':'Check 10 more studios now'}</Button>
    <Button variant="ghost" onClick={()=>setReplace(replace===l.key?null:l.key)}>Replace key</Button>
    <Button variant="ghost" disabled={remove.isPending} onClick={()=>{if(confirm(`Remove your ${l.source} key? Ads already added stay in the library.`))remove.mutate(l.key);}}>Remove key</Button>
   </div>}
   {scan.isError&&scan.variables===l.key&&<p role="alert" className="text-sm text-red-700">{scan.error.message}</p>}
   {replace===l.key&&<KeyForm l={l} onDone={()=>{setReplace(null);refresh();}}/>}
   <p className="text-xs text-muted">Your key also runs with the daily collection (40 studios per run).</p>
  </>}
  {!l.configured&&<div className="text-sm space-y-3"><ol className="list-decimal pl-5 space-y-1">{SETUP[l.key].steps.map(x=><li key={x}>{x}</li>)}<li>Paste it below.</li></ol>
   <a className="text-blue-700 underline" href={SETUP[l.key].url} target="_blank" rel="noreferrer">Official instructions</a>
   {canEdit?<KeyForm l={l} onDone={refresh}/>:<p className="text-muted">Viewers cannot connect keys.</p>}</div>}
 </section>;})}</div></Card>;
}

function GroupTable({rows,label}:{rows:Group[];label:string}) {
 return <Card className="overflow-x-auto"><table className="data-table"><thead><tr>{[label,'Library creatives','Report slices','Impressions','Clicks','Installs','Reported spend','CTR (paired rows)','CPI (paired rows)'].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{rows.map(r=><tr key={r.name}><td>{r.name}</td><td>{r.creatives}</td><td>{r.rows}</td><td>{fmt(r.impressions)} <small>({r.impressions_rows}/{r.rows})</small></td><td>{fmt(r.clicks)}</td><td>{fmt(r.installs)} <small>({r.installs_rows}/{r.rows})</small></td><td>{money(r.spend)}</td><td>{fmt(r.ctr)}{r.ctr!=null?'%':''} <small>({r.ctr_rows} rows)</small></td><td>{Object.entries(r.cpi).map(([cc,c])=>`${cc} ${fmt(c.value)} (${c.rows} rows)`).join(' · ')||'—'}</td></tr>)}</tbody></table>{!rows.length&&<p className="p-6 text-muted">No records match this view. Add creatives or import report data above.</p>}</Card>;
}

function AIAnalysis({creatives}:{creatives:Creative[]}) {
 const {user}=useAuth();const qc=useQueryClient();const [id,setId]=useState('');const [model,setModel]=useState('');
 const models=useQuery({queryKey:['ad-ai-models'],queryFn:()=>api<{models:string[];available:boolean;message?:string}>('/advertising/ai/models')});
 const run=useMutation({mutationFn:()=>post('/advertising/ai/analyze',{creative_id:Number(id),model}),onSuccess:()=>{qc.invalidateQueries({queryKey:['ad-analysis']});qc.invalidateQueries({queryKey:['advertising']});}});
 const saved=creatives.find(c=>c.id===Number(id))?.ai_analysis;
 return <Card className="p-5 space-y-4"><h2 className="font-semibold">Local AI copy analysis</h2><p className="text-muted text-sm">Analyze the supplied messaging and CTA; generate testable copy variations. This model does not view images/video or predict campaign performance. Runs through local Ollama on the API machine, without a paid API.</p>
 {models.isLoading&&<p>Checking local models…</p>}{models.isError&&<p role="alert">{models.error.message}</p>}{(!models.data?.available||models.data?.models.length===0)&&!models.isLoading&&<p>Install/start Ollama and download a local text model on the server machine, then refresh models. No model is downloaded by this app.</p>}
 <Button variant="ghost" onClick={()=>models.refetch()}>Refresh models</Button><Select aria-label="Creative to analyze" value={id} onChange={e=>{setId(e.target.value);run.reset();}}><option value="">Choose creative</option>{creatives.map(c=><option key={c.id} value={c.id}>{c.title}</option>)}</Select><Select aria-label="Local AI model" value={model} onChange={e=>setModel(e.target.value)}><option value="">Choose installed model</option>{models.data?.models.map(m=><option key={m}>{m}</option>)}</Select>
 {user?.role!=='viewer'&&<Button disabled={!id||!model||run.isPending} onClick={()=>run.mutate()}>{run.isPending?'Analyzing…':'Analyze creative copy'}</Button>}{run.isError&&<p role="alert">{run.error.message}</p>}{(run.data||saved)&&<div><p className="text-xs text-muted">{(run.data||saved).model} · {(run.data||saved).at} · AI-generated hypotheses</p><pre className="whitespace-pre-wrap font-sans text-sm mt-3">{(run.data||saved).text}</pre></div>}</Card>;
}

export function AdvertisingIntel() {
 const {section='advertisers'}=useParams();const [q,setQ]=useState('');const [country,setCountry]=useState('');const [network,setNetwork]=useState('');const [start,setStart]=useState('');const [end,setEnd]=useState('');const [low,setLow]=useState('');const [high,setHigh]=useState('');const [currency,setCurrency]=useState('USD');
 const result=useQuery({queryKey:['ad-analysis',q,country,network,start,end],queryFn:()=>api<Analysis>('/advertising/analysis',{params:{q,country,network,start,end}})});
 const d=result.data;const dimension:Record<string,string>={advertisers:'advertiser',publishers:'publisher',networks:'network',formats:'format',geography:'country',campaigns:'campaign',placements:'placement',cta:'cta',acquisition:'network',impressions:'advertiser'};
 const groups=d?.groups[dimension[section]]??[];
 const sorted=[...(d?.creatives??[])].sort((a,b)=>section==='first'?b.first_seen.localeCompare(a.first_seen):b.last_seen.localeCompare(a.last_seen));
 const validCpm=low!==''&&high!==''&&Number.isFinite(Number(low))&&Number.isFinite(Number(high))&&Number(low)>=0&&Number(high)>=Number(low)&&/^[A-Z]{3}$/.test(currency);
 return <div className="space-y-5"><PageHeader title={adViews[section]||'Advertising Intelligence'} subtitle="Research your saved creatives and supplied performance reports" actions={<Link className="text-blue-700 underline" to="/advertising/explorer">Open creative library</Link>}/>
 <AdDataTools/>
 <Card className="p-4 text-sm text-muted">{d?.scope||'Analysis covers your workspace dataset, not the entire advertising market.'} No imported data is represented as zero. Publishers are sites/apps showing ads, not the advertisers buying them.</Card>
 <div className="flex flex-wrap gap-3"><Input aria-label="Filter advertising" className="max-w-xs" placeholder="Advertiser, campaign or messaging" value={q} onChange={e=>setQ(e.target.value)}/><Input aria-label="Country filter" className="max-w-32" placeholder="Country: PK" maxLength={2} value={country} onChange={e=>setCountry(e.target.value.toUpperCase())}/><Input aria-label="Network filter" className="max-w-48" placeholder="Exact network name" value={network} onChange={e=>setNetwork(e.target.value)}/><label className="text-sm">From<Input type="date" value={start} onChange={e=>setStart(e.target.value)}/></label><label className="text-sm">To<Input type="date" value={end} onChange={e=>setEnd(e.target.value)}/></label><Button variant="ghost" onClick={()=>{setQ('');setCountry('');setNetwork('');setStart('');setEnd('');}}>Clear filters</Button></div>
 {result.isLoading&&<p>Loading analysis…</p>}{result.isError&&<Card className="p-5"><p role="alert">{result.error.message}</p><Button onClick={()=>result.refetch()}>Retry</Button></Card>}
 {d&&<>
 <div className="flex flex-wrap gap-4 text-sm text-muted"><span>{d.creatives.length} library creatives in observed date range</span><span>{d.totals.rows} imported daily slices</span><span>Sources: {d.sources.join(', ')||'No performance reports imported'}</span></div>
 {(section==='networks'||section==='acquisition')&&<AdLibraries/>}
 {dimension[section]&&<><p className="text-sm text-muted">{section==='advertisers'||section==='publishers'?'Ranked by creative count in this dataset. ':''}Parentheses show metric coverage. CTR and CPI use only report slices containing both required inputs.</p><GroupTable rows={groups} label={dimension[section]}/></>}
 {['first','last','timeline'].includes(section)&&<Card className="overflow-auto"><p className="p-4 text-sm text-muted">First/last seen are observation endpoints, not campaign start/end or proof of continuous activity between them. Date filters match overlapping observation ranges.</p><table className="data-table"><thead><tr><th>Creative</th><th>Advertiser</th><th>First seen</th><th>Last seen</th><th>Observation span (days)</th></tr></thead><tbody>{sorted.map(c=><tr key={c.id}><td><a className="underline" href={c.source_url} target="_blank" rel="noreferrer">{c.title}</a></td><td>{c.advertiser}</td><td>{c.first_seen}</td><td>{c.last_seen}</td><td>{Math.round((Date.parse(c.last_seen)-Date.parse(c.first_seen))/86400000)+1}</td></tr>)}</tbody></table>{!sorted.length&&<p className="p-5">No observed creatives in this range.</p>}</Card>}
 {['timeline','campaigns','impressions','acquisition'].includes(section)&&<Card className="overflow-auto"><h2 className="p-4 font-semibold">Daily reported performance</h2><p className="px-4 text-sm text-muted">Missing dates mean no report, not zero activity. Apply a campaign search above to isolate a campaign.</p><table className="data-table"><thead><tr><th>Date</th><th>Slices</th><th>Impressions</th><th>Clicks</th><th>Installs</th><th>Spend</th></tr></thead><tbody>{d.daily.map(r=><tr key={r.date}><td>{r.date}</td><td>{r.rows}</td><td>{fmt(r.impressions)} ({r.impressions_rows}/{r.rows})</td><td>{fmt(r.clicks)}</td><td>{fmt(r.installs)}</td><td>{money(r.spend)}</td></tr>)}</tbody></table>{!d.daily.length&&<p className="p-5">Import daily reports to see this timeline.</p>}</Card>}
 {section==='voice'&&<Card className="p-5 space-y-3"><h2 className="font-semibold">Share of reported impressions</h2><p className="text-sm text-muted">Denominator: {fmt(d.totals.impressions)} impressions across {d.totals.impressions_rows}/{d.totals.rows} imported slices. This is dataset share, not market share of voice; missing advertisers and unreported impressions are excluded.</p>{d.groups.advertiser.map(r=><div key={r.name} className="space-y-1"><div className="flex justify-between"><span>{r.name}</span><span>{d.totals.impressions&&r.impressions!=null?fmt(r.impressions/d.totals.impressions*100)+'%':'Unknown'}</span></div><div className="bg-gray-100 h-2 rounded"><div className="bg-blue-500 h-2 rounded" style={{width:`${d.totals.impressions&&r.impressions!=null?r.impressions/d.totals.impressions*100:0}%`}}/></div></div>)}{!d.totals.impressions&&<p>No nonzero reported impression denominator. Import impressions first.</p>}</Card>}
 {section==='spend'&&<Card className="p-5 space-y-4"><h2 className="font-semibold">Reported spend</h2><p>{money(d.totals.spend)}</p><h2 className="font-semibold">CPM scenario estimate</h2><p className="text-sm text-muted">Estimate = reported impressions ÷ 1,000 × your assumed CPM. This is a scenario, not measured competitor spend or a confidence interval. Includes only {d.totals.impressions_rows}/{d.totals.rows} slices with reported impressions.</p><div className="flex gap-3 flex-wrap"><Input aria-label="Low CPM" placeholder="Low CPM" type="number" min="0" step="any" value={low} onChange={e=>setLow(e.target.value)}/><Input aria-label="High CPM" placeholder="High CPM" type="number" min="0" step="any" value={high} onChange={e=>setHigh(e.target.value)}/><Input aria-label="Scenario currency" maxLength={3} value={currency} onChange={e=>setCurrency(e.target.value.toUpperCase())}/></div><p role="status">{validCpm&&d.totals.impressions!=null?`Scenario: ${currency} ${fmt(d.totals.impressions/1000*Number(low))} – ${fmt(d.totals.impressions/1000*Number(high))}`:'Supply valid low/high CPM and a 3-letter currency; reported impressions are required.'}</p></Card>}
 {section==='variations'&&<div className="space-y-4"><p className="text-sm text-muted">Groups are explicitly assigned in Edit creative. These are not automatically detected visual similarities.</p>{d.groups.variation_group.filter(g=>g.name!=='Not supplied').map(g=><Card key={g.name} className="p-5"><h2 className="font-semibold">{g.name} · {g.creatives} variants</h2><div className="grid md:grid-cols-3 gap-4 mt-3">{d.creatives.filter(c=>g.creative_ids.includes(c.id)).map(c=><div key={c.id}><p className="font-medium">{c.title}</p><p>{c.format} · {c.cta||'No CTA'}</p><p className="text-sm text-muted whitespace-pre-wrap">{c.messaging||'No copy supplied'}</p></div>)}</div></Card>)}{!d.groups.variation_group.some(g=>g.name!=='Not supplied')&&<Card className="p-5">Assign the same variation group to related creatives in the library.</Card>}</div>}
 {section==='messaging'&&<><Card className="p-5"><h2 className="font-semibold">Recurring copy terms</h2><p className="text-sm text-muted">Number of creatives mentioning each term, counted once per creative.</p><div className="flex flex-wrap gap-2 mt-3">{d.terms.map(t=><span key={t.term} className="border rounded px-3 py-1">{t.term} · {t.creatives}</span>)}</div>{!d.terms.length&&<p>No messaging supplied yet.</p>}</Card><div className="grid md:grid-cols-2 gap-4">{d.creatives.map(c=><Card key={c.id} className="p-5"><h2 className="font-semibold">{c.title}</h2><p className="whitespace-pre-wrap mt-2">{c.messaging||'No copy supplied'}</p><p className="text-sm text-muted mt-2">CTA: {c.cta||'Not supplied'} · {c.messaging?.length||0} characters</p></Card>)}</div></>}
 {section==='ai'&&<AIAnalysis creatives={d.creatives}/>}
 </>}
 </div>;
}
