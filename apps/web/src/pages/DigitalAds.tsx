import { useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQueries, useQuery } from '@tanstack/react-query';
import { api } from '@/lib/api';
import { Badge, Button, Card, Input, Kpi, PageHeader, Select } from '@/components/ui';
import { BarList } from '@/components/AdCreativeCard';
import { CHANNELS, digitalViews, fmtMoney, fmtN } from '@/lib/intel';
import { AdDataTools } from './AdvertisingIntel';
import { SeriesChart } from './IntelData';

type Creative = { id: number; title: string; advertiser: string; network: string; format: string; first_seen: string; last_seen: string; source_url: string; messaging: string; cta: string; country: string; campaign?: string; placement?: string; publisher?: string; variation_group?: string; promoted_app?: string; platforms?: string[] };
type Metric = { rows: number; impressions: number | null; impressions_rows: number; clicks: number | null; installs: number | null; installs_rows: number; spend: Record<string, number>; ctr: number | null; ctr_rows: number; cpi: Record<string, { value: number | null; rows: number }> };
type Group = Metric & { name: string; creatives: number; creative_ids: number[] };
type Analysis = { creatives: Creative[]; groups: Record<string, Group[]>; daily: (Metric & { date: string })[]; totals: Metric; sources: string[]; scope: string };

const span = (c: Creative) => Math.round((Date.parse(c.last_seen) - Date.parse(c.first_seen)) / 86400000) + 1;

function useAnalysis(p: { channel?: string; country?: string; q?: string; start?: string; end?: string }, enabled = true) {
  return useQuery({ queryKey: ['ad-analysis', 'digital', p], enabled, queryFn: () => api<Analysis>('/advertising/analysis', { params: p }) });
}

function Table({ rows, label }: { rows: Group[]; label: string }) {
  if (!rows.length) return <Card className="p-6 text-center text-sm text-muted">No creatives match. Add ads with the data tools above or the <Link className="underline" to="/advertising/explorer">creative library</Link>.</Card>;
  return <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>{label}</th><th>Creatives</th><th>Report slices</th><th>Impressions</th><th>Clicks</th><th>Installs</th><th>Reported spend</th><th>CTR</th><th>CPI</th></tr></thead><tbody>
    {rows.map(r => <tr key={r.name}><td>{r.name}</td><td>{r.creatives}</td><td>{r.rows}</td><td>{fmtN(r.impressions, '', 0)} <small className="text-muted">({r.impressions_rows}/{r.rows})</small></td><td>{fmtN(r.clicks, '', 0)}</td><td>{fmtN(r.installs, '', 0)}</td><td>{fmtMoney(r.spend)}</td>
      <td>{fmtN(r.ctr, '%', 2)}</td><td>{Object.entries(r.cpi).map(([c, v]) => `${c} ${fmtN(v.value, '', 2)}`).join(' · ') || '—'}</td></tr>)}</tbody></table></Card>;
}

function Totals({ d }: { d: Analysis }) {
  const advertisers = new Set(d.creatives.map(c => c.advertiser)).size;
  return <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
    <Kpi label="Creatives" value={d.creatives.length} hint="Ad library samples + your records" provenance="observed" /><Kpi label="Advertisers" value={advertisers} />
    <Kpi label="Reported impressions" value={fmtN(d.totals.impressions, '', 0)} hint={`${d.totals.impressions_rows}/${d.totals.rows} report slices`} provenance="first_party" />
    <Kpi label="Reported spend" value={fmtMoney(d.totals.spend)} /><Kpi label="CTR" value={fmtN(d.totals.ctr, '%', 2)} hint={`${d.totals.ctr_rows} paired slices`} />
  </div>;
}

function ChannelMix() {
  const qs = useQueries({ queries: CHANNELS.map(([, channel]) => ({ queryKey: ['ad-analysis', 'digital', { channel }], queryFn: () => api<Analysis>('/advertising/analysis', { params: { channel } }) })) });
  const all = useAnalysis({});
  const rows = CHANNELS.map(([name], i) => ({ name, d: qs[i].data }));
  const total = all.data?.creatives.length ?? 0;
  const matched = new Set(rows.flatMap(r => r.d?.creatives.map(c => c.id) ?? []));
  return <div className="space-y-4">
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="p-5"><h2 className="mb-3 font-semibold">Creatives by channel</h2><BarList rows={rows.filter(r => r.d?.creatives.length).map(r => ({ name: `${r.name} · ${fmtN(total ? r.d!.creatives.length / total * 100 : null, '%')}`, value: r.d!.creatives.length }))} empty="No channel identified yet" /></Card>
      <Card className="p-5"><h2 className="mb-3 font-semibold">Reported impressions by channel</h2><BarList rows={rows.filter(r => r.d?.totals.impressions).map(r => ({ name: r.name, value: r.d!.totals.impressions! }))} empty="Import performance reports to compare impressions" /></Card>
    </div>
    <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Channel</th><th>Creatives</th><th>Advertisers</th><th>Impressions</th><th>Spend</th><th>CTR</th><th /></tr></thead><tbody>
      {rows.map(r => <tr key={r.name}><td>{r.name}</td><td>{r.d?.creatives.length ?? '…'}</td><td>{r.d ? new Set(r.d.creatives.map(c => c.advertiser)).size : '…'}</td><td>{fmtN(r.d?.totals.impressions, '', 0)}</td><td>{fmtMoney(r.d?.totals.spend)}</td><td>{fmtN(r.d?.totals.ctr, '%', 2)}</td>
        <td><Link className="underline" to={`/digital-ads/${({ 'CTV / OTT': 'ctv' } as Record<string, string>)[r.name] || r.name.toLowerCase()}`}>Open</Link></td></tr>)}
      <tr><td className="text-muted">No channel identified</td><td>{Math.max(0, total - matched.size)}</td><td colSpan={5} className="text-xs text-muted">Network, placement and platform fields didn’t name a channel (e.g. Google Ads Transparency samples without a surface).</td></tr>
    </tbody></table></Card>
    <p className="text-xs text-muted">A creative running on several platforms counts in each, so channel shares can add up to more than 100%.</p>
  </div>;
}

function Creatives({ d }: { d: Analysis }) {
  const [q, setQ] = useState(''); const [fmt, setFmt] = useState('');
  const rows = d.creatives.filter(c => (!fmt || c.format === fmt) && (!q || JSON.stringify(c).toLowerCase().includes(q.toLowerCase())));
  return <><Card className="flex flex-wrap gap-2 p-3"><Input aria-label="Search creatives" className="max-w-xs" placeholder="Search title, copy, advertiser" value={q} onChange={e => setQ(e.target.value)} />
    <Select aria-label="Format" value={fmt} onChange={e => setFmt(e.target.value)}><option value="">All formats</option>{['image', 'video', 'playable', 'text', 'other'].map(f => <option key={f}>{f}</option>)}</Select></Card>
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{rows.slice(0, 90).map(c => <Card key={c.id} className="space-y-1 p-4"><a className="font-medium underline" href={c.source_url} target="_blank" rel="noreferrer">{c.title}</a>
      <p className="text-xs text-muted">{c.advertiser} · {c.network}{c.platforms?.length ? ` (${c.platforms.join(', ')})` : ''} · {c.format}{c.country ? ` · ${c.country}` : ''}</p>
      <p className="line-clamp-3 text-sm">{c.messaging || <span className="text-muted">No copy captured</span>}</p><p className="text-xs text-muted">{c.first_seen} → {c.last_seen} · {span(c)} days observed{c.cta ? ` · CTA: ${c.cta}` : ''}</p></Card>)}</div>
    {rows.length > 90 && <p className="text-sm text-muted">Showing 90 of {rows.length}. Narrow the search, or open the full <Link className="underline" to="/advertising/explorer">creative library</Link>.</p>}</>;
}

function Campaigns({ d, pk }: { d: Analysis; pk?: boolean }) {
  const camps = useMemo(() => {
    const by = new Map<string, Creative[]>();
    d.creatives.forEach(c => { const k = `${c.advertiser} — ${c.campaign || c.variation_group || c.promoted_app || 'Unassigned'}`; by.set(k, [...(by.get(k) || []), c]); });
    const g = Object.fromEntries((d.groups.campaign || []).map(x => [x.name, x]));
    return [...by.entries()].map(([name, cs]) => {
      const first = cs.map(c => c.first_seen).sort()[0], last = cs.map(c => c.last_seen).sort().slice(-1)[0];
      const camp = cs[0].campaign; const m = camp ? g[camp] : undefined;
      return { name, creatives: cs.length, first, last, days: Math.round((Date.parse(last) - Date.parse(first)) / 86400000) + 1, networks: [...new Set(cs.map(c => c.network))], formats: [...new Set(cs.map(c => c.format))], m };
    }).sort((a, b) => pk ? (b.days * Math.log2(1 + b.creatives)) - (a.days * Math.log2(1 + a.creatives)) : b.last.localeCompare(a.last));
  }, [d, pk]);
  return <><Card className="p-4 text-sm text-muted">{pk ? 'Ranked by a durability score = days observed × log₂(1 + creatives). Studios keep running and iterating ads that pay back, so long-lived campaigns with many variants are the best public signal of success. Where you imported performance, installs and CPI are shown; nothing else is estimated.' : 'Campaigns group creatives by advertiser and campaign name (or variation group / promoted game when no campaign is recorded). Dates are observation endpoints, not proof the campaign ran every day.'}</Card>
    <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Advertiser — campaign</th><th>Creatives</th><th>First seen</th><th>Last seen</th><th>Days observed</th><th>Networks</th><th>Formats</th><th>Installs</th><th>CPI</th></tr></thead><tbody>
      {camps.map(c => <tr key={c.name}><td>{c.name}</td><td>{c.creatives}</td><td>{c.first}</td><td>{c.last}</td><td>{c.days}</td><td>{c.networks.join(', ')}</td><td>{c.formats.join(', ')}</td><td>{fmtN(c.m?.installs, '', 0)}</td><td>{c.m ? Object.entries(c.m.cpi).map(([k, v]) => `${k} ${fmtN(v.value, '', 2)}`).join(' · ') || '—' : '—'}</td></tr>)}</tbody></table>
      {!camps.length && <p className="p-5 text-sm text-muted">{pk ? 'No creatives targeting Pakistan yet. Fetch public samples (US/PK) with the data tools above.' : 'No creatives yet.'}</p>}</Card></>;
}

function Brands({ d }: { d: Analysis }) {
  const all = (d.groups.advertiser || []).map(g => g.name);
  const [picked, setPicked] = useState<string[]>([]);
  const sel = picked.length ? picked : all.slice(0, 3);
  const qs = useQueries({ queries: CHANNELS.map(([, channel]) => ({ queryKey: ['ad-analysis', 'digital', { channel }], queryFn: () => api<Analysis>('/advertising/analysis', { params: { channel } }) })) });
  return <><Card className="flex flex-wrap gap-2 p-3">{all.slice(0, 40).map(a => <label key={a} className="flex items-center gap-1 text-sm"><input type="checkbox" checked={sel.includes(a)} onChange={e => setPicked(e.target.checked ? [...sel, a].slice(0, 5) : sel.filter(x => x !== a))} />{a}</label>)}</Card>
    <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th /> {sel.map(a => <th key={a}>{a}</th>)}</tr></thead><tbody>
      {[['Creatives', (g?: Group) => g?.creatives ?? 0], ['Impressions', (g?: Group) => fmtN(g?.impressions, '', 0)], ['Installs', (g?: Group) => fmtN(g?.installs, '', 0)], ['Spend', (g?: Group) => fmtMoney(g?.spend)], ['CTR', (g?: Group) => fmtN(g?.ctr, '%', 2)]].map(([label, f]: any) =>
        <tr key={label}><td>{label}</td>{sel.map(a => <td key={a}>{f(d.groups.advertiser?.find(g => g.name === a))}</td>)}</tr>)}
      {CHANNELS.map(([name], i) => <tr key={name}><td>{name} creatives</td>{sel.map(a => <td key={a}>{qs[i].data?.creatives.filter(c => c.advertiser === a).length ?? '…'}</td>)}</tr>)}
      <tr><td>Formats</td>{sel.map(a => <td key={a}>{[...new Set(d.creatives.filter(c => c.advertiser === a).map(c => c.format))].join(', ')}</td>)}</tr>
      <tr><td>Longest-running creative</td>{sel.map(a => { const c = d.creatives.filter(x => x.advertiser === a).sort((x, y) => span(y) - span(x))[0]; return <td key={a}>{c ? `${span(c)} days` : '—'}</td>; })}</tr>
    </tbody></table></Card></>;
}

export function DigitalAds() {
  const { section = 'overview' } = useParams();
  const view = digitalViews[section] || digitalViews.overview;
  const [country, setCountry] = useState(section === 'pk-campaigns' ? 'PK' : '');
  const [cpm, setCpm] = useState(''); const [cur, setCur] = useState('USD');
  const q = useAnalysis({ channel: view.channel, country: section === 'pk-campaigns' ? 'PK' : country });
  const d = q.data;
  const channelPage = !!view.channel;
  return <div className="space-y-5">
    <PageHeader title={view.title} subtitle="Ads observed in public ad libraries (Google Ads Transparency, Meta and TikTok libraries with your key) plus your own records and imported performance" actions={<Link className="text-sm underline" to="/advertising/explorer">Creative library</Link>} />
    <AdDataTools />
    {section !== 'pk-campaigns' && <Card className="flex flex-wrap items-center gap-2 p-3"><Input aria-label="Country" className="max-w-32" maxLength={2} placeholder="Country: PK" value={country} onChange={e => setCountry(e.target.value.toUpperCase())} />
      {channelPage && <Badge>Matches: {view.channel}</Badge>}<span className="ml-auto text-xs text-muted">{d?.sources.length ? `Performance: ${d.sources.join(', ')}` : 'No performance reports imported'}</span></Card>}
    <Card className="p-4 text-sm text-muted">{view.explain ? view.explain + ' ' : ''}{d?.scope || 'Workspace data only; not market-wide coverage.'} Spend and impressions are only what your imported reports contain; competitors’ spend is never invented.</Card>
    {q.isLoading && <p>Loading…</p>}{q.isError && <Card className="p-5"><p role="alert">{q.error.message}</p><Button onClick={() => q.refetch()}>Retry</Button></Card>}
    {d && <>
      <Totals d={d} />
      {(section === 'overview' || section === 'mix') && <ChannelMix />}
      {section === 'overview' && <Table rows={d.groups.network || []} label="Network" />}
      {channelPage && <><Table rows={d.groups.advertiser || []} label="Advertiser" /><Creatives d={d} /></>}
      {section === 'advertisers' && <><Card className="p-5"><BarList rows={(d.groups.advertiser || []).slice(0, 20).map(g => ({ name: g.name, value: g.creatives }))} /></Card><Table rows={d.groups.advertiser || []} label="Advertiser" /></>}
      {section === 'publishers' && <><Card className="p-4 text-sm text-muted">Publishers are the sites/apps that showed the ads (from placement data and your reports), not the advertisers.</Card><Table rows={d.groups.publisher || []} label="Publisher" /></>}
      {section === 'spend' && <><Table rows={d.groups.network || []} label="Network" /><Table rows={d.groups.advertiser || []} label="Advertiser" /></>}
      {section === 'impressions' && <><Card className="space-y-3 p-5"><h2 className="font-semibold">Impressions from spend (scenario)</h2>
        <p className="text-sm text-muted">Where reports carry spend but not impressions: impressions ≈ spend ÷ your assumed CPM × 1,000. A scenario you control, not a measurement.</p>
        <div className="flex flex-wrap gap-2"><Input aria-label="Assumed CPM" type="number" min="0" step="any" placeholder="Assumed CPM" value={cpm} onChange={e => setCpm(e.target.value)} className="max-w-40" /><Input aria-label="CPM currency" maxLength={3} value={cur} onChange={e => setCur(e.target.value.toUpperCase())} className="max-w-24" /></div>
        <p role="status">{Number(cpm) > 0 && d.totals.spend[cur] != null ? `≈ ${fmtN(d.totals.spend[cur] / Number(cpm) * 1000, '', 0)} impressions from ${cur} ${fmtN(d.totals.spend[cur])} reported spend` : `Enter a CPM; reported ${cur} spend: ${fmtN(d.totals.spend[cur])}`}</p></Card>
        <Card className="p-5"><SeriesChart data={d.daily} keys={[{ key: 'impressions', label: 'Reported impressions' }, { key: 'clicks', label: 'Clicks' }]} /></Card><Table rows={d.groups.network || []} label="Network" /></>}
      {section === 'sov' && <Card className="space-y-2 p-5"><h2 className="font-semibold">Share of voice</h2><p className="text-sm text-muted">{d.totals.impressions ? 'Share of reported impressions in your imported reports.' : 'No impressions imported, so share of creatives observed is shown instead.'}</p>
        <BarList rows={(d.groups.advertiser || []).map(g => ({ name: `${g.name} · ${fmtN(d.totals.impressions ? (g.impressions ?? 0) / d.totals.impressions * 100 : g.creatives / Math.max(1, d.creatives.length) * 100, '%')}`, value: d.totals.impressions ? g.impressions ?? 0 : g.creatives }))} /></Card>}
      {section === 'creatives' && <Creatives d={d} />}
      {section === 'campaigns' && <Campaigns d={d} />}
      {section === 'pk-campaigns' && <Campaigns d={d} pk />}
      {section === 'programmatic' && <Table rows={d.groups.network || []} label="Network / exchange" />}
      {section === 'brands' && <Brands d={d} />}
    </>}
  </div>;
}
