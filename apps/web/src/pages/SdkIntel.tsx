import { useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { API_BASE, api, authHeaders, del } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { Badge, Button, Card, Input, Kpi, PageHeader, Select } from '@/components/ui';
import { BarList } from '@/components/AdCreativeCard';
import { fmtN, sdkViews } from '@/lib/intel';
import { SeriesChart } from './IntelData';

type Sdk = { key: string; name: string; category: string; version: string; note?: string };
type Scan = { id: number; app_id: number | null; app_name: string | null; icon_url: string | null; label: string; version: string; platform: string; file_name: string; size: number; sha256: string; engine: string; engine_version: string; sdks: Sdk[]; scanned_at: string };
type Cat = { key: string; name: string; category: string; apps: number; share_pct: number | null; versions: { version: string; apps: number }[]; app_list: { scan_id: number; label: string; app_id: number | null; version: string }[] };
type Overview = { packages: number; scans: Scan[]; latest: Scan[]; catalog: Cat[]; categories: string[]; category_share: Record<string, { key: string; name: string; apps: number; share_of_category_pct: number }[]>;
  engines: { engine: string; apps: number; share_pct: number }[]; engine_versions: { engine: string; apps: number }[]; mediation: { stack: string; apps: number; share_pct: number }[];
  adoption: Record<string, any>[]; timelines: { package: string; app_id: number | null; scans: number; events: { scan_id: number; version: string; date: string; first: boolean; added: string[]; removed: string[]; updated: string[]; engine_change?: string | null }[] }[];
  scope: string; pk_charting_apps: number | null; meta: { note: string; signatures: number } };

function Upload() {
  const qc = useQueryClient(); const { user } = useAuth();
  const [file, setFile] = useState<File | null>(null); const [label, setLabel] = useState(''); const [version, setVersion] = useState(''); const [q, setQ] = useState(''); const [appId, setAppId] = useState<number | null>(null); const [ok, setOk] = useState(false);
  const apps = useQuery({ queryKey: ['sdk-app-search', q], enabled: q.length >= 2, queryFn: () => api<{ data: { id: number; name: string; store: string }[] }>('/apps', { params: { q, page_size: 8 } }) });
  const scan = useMutation({
    mutationFn: async () => {
      const res = await fetch(`${API_BASE}/sdk/scan?${new URLSearchParams({ label, version, file_name: file!.name, ...(appId ? { app_id: String(appId) } : {}) })}`, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/octet-stream', ...(await authHeaders()) }, body: file });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'Scan failed');
      return body as Scan & { files: number; dex_files: number };
    },
    onSuccess: () => { setFile(null); setVersion(''); qc.invalidateQueries({ queryKey: ['sdk'] }); },
  });
  if (user?.role === 'viewer') return null;
  return <Card className="space-y-3 p-5">
    <h2 className="font-semibold">Scan an app package</h2>
    <p className="text-sm text-muted">Upload an APK, XAPK/APKS bundle or IPA that you have the right to analyze: your own builds, or files a developer gave you. Eshvyn never downloads packages from Google Play or the App Store. The file is read once and deleted; only the detected engine and SDK list are saved.</p>
    <label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={ok} onChange={e => setOk(e.target.checked)} />I have the right to analyze this file.</label>
    <div className="grid gap-3 lg:grid-cols-2">
      <div className="space-y-2">
        <input aria-label="Choose package" type="file" accept=".apk,.xapk,.apks,.apkm,.ipa,.zip" onChange={e => setFile(e.target.files?.[0] ?? null)} />
        {file && <p className="text-xs text-muted">{file.name} · {(file.size / 1048576).toFixed(1)} MB</p>}
        <Input aria-label="Package version" placeholder="Version, e.g. 1.4.2 (for version tracking)" value={version} onChange={e => setVersion(e.target.value)} maxLength={60} />
        <Input aria-label="Label" placeholder="Label (optional; defaults to the linked app or file name)" value={label} onChange={e => setLabel(e.target.value)} maxLength={200} />
      </div>
      <div className="space-y-2">
        <Input aria-label="Link to app" placeholder="Link to an app in the database (search by name)" value={q} onChange={e => { setQ(e.target.value); setAppId(null); }} />
        <div className="max-h-40 space-y-1 overflow-y-auto text-sm">{apps.data?.data.map(a => <button key={a.id} type="button" className={`block w-full rounded px-2 py-1 text-left ${appId === a.id ? 'bg-brand-500/10 font-medium' : 'hover:bg-gray-50 dark:hover:bg-white/5'}`} onClick={() => setAppId(a.id)}>{a.name} <small className="text-muted">{a.store}</small></button>)}</div>
        {appId && <p className="text-xs">Linked to app #{appId}. Linking lets Pakistan and chart filters include this package.</p>}
      </div></div>
    <Button disabled={!file || !ok || scan.isPending} onClick={() => scan.mutate()}>{scan.isPending ? 'Uploading and scanning…' : 'Scan package'}</Button>
    {scan.isError && <p role="alert" className="text-sm text-red-600">{scan.error.message}</p>}
    {scan.data && <div role="status" className="rounded border p-3 text-sm"><p className="font-medium">{scan.data.label}: {scan.data.engine}{scan.data.engine_version ? ` ${scan.data.engine_version}` : ''} · {scan.data.sdks.length} SDKs found ({scan.data.files.toLocaleString()} files, {scan.data.dex_files} DEX)</p>
      <div className="mt-2 flex flex-wrap gap-1">{scan.data.sdks.map(s => <Badge key={s.key} title={s.category}>{s.name}{s.version ? ` ${s.version}` : ''}</Badge>)}</div></div>}
  </Card>;
}

function ScanList({ scans }: { scans: Scan[] }) {
  const qc = useQueryClient(); const { user } = useAuth();
  const rm = useMutation({ mutationFn: (id: number) => del(`/sdk/scans/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ['sdk'] }) });
  return <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Package</th><th>Version</th><th>Platform</th><th>Engine</th><th>SDKs</th><th>Scanned</th><th /></tr></thead><tbody>
    {scans.map(s => <tr key={s.id}><td>{s.app_id ? <Link className="underline" to={`/apps/${s.app_id}`}>{s.label}</Link> : s.label}<div className="text-xs text-muted">{s.file_name}</div></td><td>{s.version || '—'}</td><td>{s.platform}</td><td>{s.engine}{s.engine_version ? ` ${s.engine_version}` : ''}</td>
      <td className="max-w-md"><div className="flex flex-wrap gap-1">{s.sdks.map(x => <Badge key={x.key}>{x.name}{x.version ? ` ${x.version}` : ''}</Badge>)}</div></td><td className="text-xs">{s.scanned_at.slice(0, 10)}</td>
      <td>{user?.role !== 'viewer' && <Button variant="ghost" onClick={() => rm.mutate(s.id)}>Delete</Button>}</td></tr>)}</tbody></table>
    {!scans.length && <p className="p-5 text-sm text-muted">No packages scanned yet.</p>}</Card>;
}

function Pick({ catalog, value, set, label = 'SDK' }: { catalog: Cat[]; value: string; set: (v: string) => void; label?: string }) {
  return <Select aria-label={label} value={value} onChange={e => set(e.target.value)}>{catalog.map(c => <option key={c.key} value={c.key}>{c.name} · {c.category}{c.apps ? ` (${c.apps})` : ''}</option>)}</Select>;
}

export function SdkIntel() {
  const { section = 'explorer' } = useParams();
  const [params, setParams] = useSearchParams();
  const scope = params.get('scope') === 'pk' ? 'pk' : 'all';
  const q = useQuery({ queryKey: ['sdk', scope], queryFn: () => api<Overview>('/sdk/overview', { params: { scope } }) });
  const d = q.data;
  const sdkKey = params.get('sdk') || d?.catalog.find(c => c.apps)?.key || d?.catalog[0]?.key || '';
  const setSdk = (v: string) => { const p = new URLSearchParams(params); p.set('sdk', v); setParams(p, { replace: true }); };
  const [cmp, setCmp] = useState<string[]>([]); const [cat, setCat] = useState('Mediation');
  const sel = d?.catalog.find(c => c.key === sdkKey);
  const used = (d?.catalog ?? []).filter(c => c.apps);
  return <div className="space-y-5">
    <PageHeader title={sdkViews[section] || 'SDK Intelligence'} subtitle="Engines and SDKs detected in app packages your team scans" actions={<Select aria-label="Scope" value={scope} onChange={e => { const p = new URLSearchParams(params); e.target.value === 'pk' ? p.set('scope', 'pk') : p.delete('scope'); setParams(p, { replace: true }); }}><option value="all">All scanned packages</option><option value="pk">Games charting in Pakistan</option></Select>} />
    <Upload />
    {q.isLoading && <p>Loading…</p>}{q.isError && <Card className="p-5"><p role="alert">{q.error.message}</p></Card>}
    {d && <>
      <Card className="p-4 text-sm text-muted">{d.meta.note} {d.meta.signatures} SDK signatures.{scope === 'pk' && ` Pakistan scope: packages linked to the ${d.pk_charting_apps ?? 0} games in the latest PK charts.`}</Card>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4"><Kpi label="Packages" value={d.packages} hint="Latest scan per app" /><Kpi label="Scans" value={d.scans.length} /><Kpi label="Distinct SDKs found" value={used.length} /><Kpi label="Engines" value={d.engines.length} /></div>
      {section === 'explorer' && <><Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>SDK</th><th>Category</th><th>Packages using</th><th>Share</th><th /></tr></thead><tbody>
        {d.catalog.map(c => <tr key={c.key} className={c.apps ? '' : 'text-muted'}><td>{c.name}</td><td>{c.category}</td><td>{c.apps}</td><td>{fmtN(c.share_pct, '%')}</td><td>{c.apps > 0 && <Link className="underline" to={`/sdk/details?sdk=${c.key}${scope === 'pk' ? '&scope=pk' : ''}`}>Details</Link>}</td></tr>)}</tbody></table></Card><ScanList scans={d.scans} /></>}
      {section === 'details' && sel && <><Card className="p-3"><Pick catalog={d.catalog} value={sdkKey} set={setSdk} /></Card>
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4"><Kpi label="Category" value={sel.category} /><Kpi label="Packages using" value={sel.apps} /><Kpi label="Share of scanned" value={fmtN(sel.share_pct, '%')} /><Kpi label="Versions seen" value={sel.versions.filter(v => v.version !== 'unknown').length} /></div>
        <div className="grid gap-4 lg:grid-cols-2"><Card className="p-5"><h2 className="mb-3 font-semibold">Versions</h2><BarList rows={sel.versions.map(v => ({ name: v.version, value: v.apps }))} empty="Not found in any scanned package" /></Card>
          <Card className="p-5"><h2 className="mb-3 font-semibold">Packages</h2><ul className="space-y-1 text-sm">{sel.app_list.map(a => <li key={a.scan_id}>{a.app_id ? <Link className="underline" to={`/apps/${a.app_id}`}>{a.label}</Link> : a.label}{a.version && <span className="text-muted"> · {a.version}</span>}</li>)}</ul></Card></div></>}
      {section === 'apps' && <><Card className="p-3"><Pick catalog={d.catalog} value={sdkKey} set={setSdk} /></Card>
        <ScanList scans={d.latest.filter(s => s.sdks.some(x => x.key === sdkKey))} /></>}
      {section === 'versions' && <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th>Package</th><th>App version</th><th>Scanned</th><th>Engine</th>{used.filter(c => c.versions.some(v => v.version !== 'unknown')).map(c => <th key={c.key}>{c.name}</th>)}</tr></thead><tbody>
        {d.scans.map(s => <tr key={s.id}><td>{s.label}</td><td>{s.version || '—'}</td><td className="text-xs">{s.scanned_at.slice(0, 10)}</td><td>{s.engine} {s.engine_version}</td>
          {used.filter(c => c.versions.some(v => v.version !== 'unknown')).map(c => { const x = s.sdks.find(y => y.key === c.key); return <td key={c.key}>{x ? x.version || '✓' : ''}</td>; })}</tr>)}</tbody></table>
        <p className="p-3 text-xs text-muted">✓ = present, version not shipped in the package. Scan each release to build history.</p></Card>}
      {section === 'adoption' && <Card className="p-5"><h2 className="mb-1 font-semibold">Share of scanned packages using each SDK, by scan month</h2><p className="mb-3 text-sm text-muted">Each month counts every package’s latest scan up to that month. Grows as you scan more releases.</p>
        <SeriesChart data={d.adoption.map(a => ({ ...a, date: a.month + '-01' }))} keys={used.slice(0, 8).map(c => ({ key: c.name, label: c.name }))} unit="%" /></Card>}
      {section === 'market-share' && <><Card className="flex flex-wrap gap-2 p-3">{d.categories.map(c => <Button key={c} variant={c === cat ? 'secondary' : 'ghost'} onClick={() => setCat(c)}>{c}</Button>)}</Card>
        <Card className="p-5"><h2 className="mb-3 font-semibold">{cat}: share among packages using any {cat.toLowerCase()} SDK</h2><BarList rows={(d.category_share[cat] ?? []).map(r => ({ name: `${r.name} · ${fmtN(r.share_of_category_pct, '%')}`, value: r.apps }))} empty="No package uses an SDK in this category yet" /></Card></>}
      {section === 'compare' && <><Card className="flex flex-wrap gap-2 p-3">{used.map(c => <label key={c.key} className="flex items-center gap-1 text-sm"><input type="checkbox" checked={cmp.includes(c.key)} onChange={e => setCmp(e.target.checked ? [...cmp, c.key].slice(0, 5) : cmp.filter(x => x !== c.key))} />{c.name}</label>)}{!used.length && <span className="text-sm text-muted">Scan packages first.</span>}</Card>
        {cmp.length > 0 && <Card className="overflow-x-auto"><table className="data-table"><thead><tr><th /> {cmp.map(k => <th key={k}>{d.catalog.find(c => c.key === k)?.name}</th>)}</tr></thead><tbody>
          <tr><td>Category</td>{cmp.map(k => <td key={k}>{d.catalog.find(c => c.key === k)?.category}</td>)}</tr>
          <tr><td>Packages</td>{cmp.map(k => <td key={k}>{d.catalog.find(c => c.key === k)?.apps}</td>)}</tr>
          <tr><td>Share of scanned</td>{cmp.map(k => <td key={k}>{fmtN(d.catalog.find(c => c.key === k)?.share_pct, '%')}</td>)}</tr>
          <tr><td>Most common version</td>{cmp.map(k => <td key={k}>{d.catalog.find(c => c.key === k)?.versions[0]?.version ?? '—'}</td>)}</tr>
          {cmp.map(a => <tr key={a}><td>Also uses {d.catalog.find(c => c.key === a)?.name}</td>{cmp.map(b => { const A = new Set(d.catalog.find(c => c.key === a)?.app_list.map(x => x.label)); const B = d.catalog.find(c => c.key === b)?.app_list ?? []; return <td key={b}>{a === b ? '—' : `${B.filter(x => A.has(x.label)).length} of ${B.length}`}</td>; })}</tr>)}
        </tbody></table></Card>}</>}
      {section === 'timeline' && <div className="space-y-3">{d.timelines.map(t => <Card key={t.package} className="p-5"><h2 className="font-semibold">{t.package} <span className="text-sm font-normal text-muted">· {t.scans} scans</span></h2>
        <ol className="mt-2 space-y-2 border-l pl-4 text-sm">{t.events.map(e => <li key={e.scan_id}><span className="font-medium">{e.date}{e.version ? ` · v${e.version}` : ''}</span>{e.first ? <span className="text-muted"> · first scan: {e.added.length} SDKs</span> : <>
          {e.added.length > 0 && <div className="text-emerald-700 dark:text-emerald-300">+ {e.added.join(', ')}</div>}{e.removed.length > 0 && <div className="text-red-600">− {e.removed.join(', ')}</div>}
          {e.updated.length > 0 && <div className="text-muted">↑ {e.updated.join(', ')}</div>}{e.engine_change && <div className="text-muted">Engine: {e.engine_change}</div>}
          {!e.added.length && !e.removed.length && !e.updated.length && !e.engine_change && <span className="text-muted"> · no SDK changes</span>}</>}</li>)}</ol></Card>)}
        {!d.timelines.length && <Card className="p-6 text-sm text-muted">Scan two or more releases of the same app (link them to the same app) to see what was added, removed or upgraded.</Card>}</div>}
      {section === 'engines' && <div className="grid gap-4 lg:grid-cols-2"><Card className="p-5"><h2 className="mb-3 font-semibold">Game engines</h2><BarList rows={d.engines.map(e => ({ name: `${e.engine} · ${fmtN(e.share_pct, '%')}`, value: e.apps }))} empty="No packages scanned" /></Card>
        <Card className="p-5"><h2 className="mb-3 font-semibold">Engine versions</h2><BarList rows={d.engine_versions.map(e => ({ name: e.engine, value: e.apps }))} empty="No engine versions detected (Unity versions are read from game data)" /></Card></div>}
      {section === 'mediation' && <><Card className="p-5"><h2 className="mb-3 font-semibold">Mediation stacks</h2><BarList rows={d.mediation.map(m => ({ name: `${m.stack} · ${fmtN(m.share_pct, '%')}`, value: m.apps }))} empty="No packages scanned" /></Card>
        <Card className="p-5"><h2 className="mb-3 font-semibold">Ad networks bundled</h2><BarList rows={(d.category_share['Ad network'] ?? []).map(r => ({ name: r.name, value: r.apps }))} empty="No ad network SDKs found" /></Card>
        <p className="text-sm text-muted">For a public, no-upload signal of which ad networks studios work with, see <Link className="underline" to="/sdk-intelligence">app-ads.txt networks</Link>.</p></>}
    </>}
  </div>;
}
