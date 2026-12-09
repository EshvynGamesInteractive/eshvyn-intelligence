import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, Search, Upload } from "lucide-react";
import { api, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { flag, fmtDate, fmtInt, storeImage } from "@/lib/utils";
import { AppIcon, Badge, Button, Card, CardHeader, Dialog, EmptyState, ErrorState, Field, InfoTip, Input, Kpi, Notice, PageHeader, ProvenanceBadge, Select, TableSkeleton } from "@/components/ui";
import { helpFor } from "@/lib/help";

const COUNTRIES = ["pk", "us", "in", "gb", "ae", "sa", "de", "fr", "jp", "ca", "au", "br", "id", "tr"];
const pct = (v?: number | null, d = 1) => (v === null || v === undefined ? "—" : `${(v * 100).toFixed(d)}%`);
const toneFor = (score?: number | null, invert = false) => {
  if (score === null || score === undefined) return "gray";
  const s = invert ? 100 - score : score;
  return s >= 75 ? "green" : s >= 50 ? "teal" : s >= 30 ? "amber" : "red";
};

function Bar({ v, tone = "bg-brand-600" }: { v?: number | null; tone?: string }) {
  return <span className="inline-block h-1.5 w-20 rounded bg-gray-200 align-middle dark:bg-white/10"><span className={`block h-1.5 rounded ${tone}`} style={{ width: `${Math.max(0, Math.min(100, v ?? 0))}%` }} /></span>;
}

function useParam(key: string, d: string): [string, (v: string) => void] {
  const [sp, setSp] = useSearchParams();
  return [sp.get(key) ?? d, (v) => { const n = new URLSearchParams(sp); v ? n.set(key, v) : n.delete(key); setSp(n, { replace: true }); }];
}

// ------------------------------------------------------------------ Keyword Traffic
export function KeywordTraffic() {
  const [term, setTerm] = useParam("term", "");
  const [country, setCountry] = useParam("country", "pk");
  const [input, setInput] = useState(term);
  const q = useQuery({ queryKey: ["kw-traffic", term, country], queryFn: () => api("/aso-intel/traffic", { params: { term, country } }), enabled: term.length >= 2, staleTime: 3600_000 });
  const tracked = useQuery({ queryKey: ["kw-traffic-tracked"], queryFn: () => api("/aso-intel/traffic/tracked"), staleTime: 3600_000 });
  const d = q.data;
  return (
    <div className="space-y-4">
      <PageHeader title="Keyword Traffic" subtitle="How much a keyword is searched, estimated from how early each store's own autocomplete suggests it" />
      <Card className="p-4"><form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); setTerm(input.trim().toLowerCase()); }}>
        <Field label="Keyword"><Input value={input} onChange={(e) => setInput(e.target.value)} placeholder="e.g. ludo, car parking" /></Field>
        <Field label="Country"><Select value={country} onChange={(e) => setCountry(e.target.value)}>{COUNTRIES.map((c) => <option key={c} value={c}>{flag(c)} {c.toUpperCase()}</option>)}</Select></Field>
        <Button variant="primary" disabled={input.trim().length < 2}><Search size={14} />Check traffic</Button>
      </form></Card>
      {q.isFetching && !d && <Card className="p-4 text-sm text-muted">Typing “{term}” letter by letter into both stores' autocomplete (about 5–15 s)…</Card>}
      {q.error && <ErrorState error={q.error} onRetry={q.refetch} />}
      {d && <>
        <div className="grid gap-4 md:grid-cols-2">{(["google_play", "ios"] as const).map((st) => { const t = d.stores[st]; return (
          <Card key={st} className="p-4">
            <div className="flex items-center justify-between"><b>{st === "google_play" ? "Google Play" : "App Store"} · {flag(country)} {country.toUpperCase()}</b><ProvenanceBadge p="estimated" /></div>
            <div className="mt-2 flex items-end gap-3"><span className="text-4xl font-semibold">{t.score}</span><span className="pb-1 text-sm text-muted">/ 100</span><Badge tone={toneFor(t.score)}>{t.label}</Badge></div>
            <p className="mt-2 text-xs">{t.note}</p>
            <div className="mt-3 text-xs"><div className="mb-1 text-muted">The store also suggests:</div><div className="flex flex-wrap gap-1">
              {d.suggestions[st].slice(0, 10).map((s: string) => <button key={s} onClick={() => { setInput(s); setTerm(s); }} className="rounded border border-app px-1.5 py-0.5 hover:bg-gray-50 dark:hover:bg-white/5">{s}</button>)}
              {!d.suggestions[st].length && <span className="text-muted">No suggestions.</span>}</div></div>
          </Card>); })}</div>
        <div className="flex flex-wrap gap-2 text-xs"><Link className="text-brand-700 hover:underline" to={`/aso/opportunities?seed=${encodeURIComponent(term)}&country=${country}`}>Find opportunities around “{term}” →</Link>
          <Link className="text-brand-700 hover:underline" to={`/aso/search-ads?term=${encodeURIComponent(term)}&country=${country}`}>Who advertises on “{term}” →</Link></div>
        <Notice>{d.meta.method}</Notice>
      </>}
      <Card className="overflow-hidden"><CardHeader title="Your tracked keywords" subtitle="Traffic score for each keyword in its own store and country" />
        {tracked.isLoading ? <TableSkeleton rows={4} /> : !tracked.data?.data.length ? <EmptyState title="No tracked keywords">Track keywords in Keyword Rankings.</EmptyState> :
          <table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>Keyword</th><th>Store</th><th>Traffic</th><th>How it was found</th></tr></thead>
            <tbody>{tracked.data.data.map((k: any) => <tr key={k.id}><td><button className="font-medium hover:underline" onClick={() => { setInput(k.term); setTerm(k.term); setCountry(k.country); }}>{k.term}</button></td>
              <td className="text-xs">{k.store === "google_play" ? "Play" : "iOS"} · {k.country.toUpperCase()}</td>
              <td className="whitespace-nowrap"><b className="mr-2 tabular-nums">{k.score}</b><Bar v={k.score} /> <Badge tone={toneFor(k.score)}>{k.label}</Badge></td><td className="text-xs text-muted">{k.note}</td></tr>)}</tbody></table>}
      </Card>
    </div>
  );
}

// ------------------------------------------------------------------ Keyword Opportunity Score
export function KeywordOpportunities() {
  const [sp] = useSearchParams();
  const [seed, setSeed] = useState(sp.get("seed") ?? "");
  const [store, setStore] = useState(sp.get("store") ?? "google_play");
  const [country, setCountry] = useState(sp.get("country") ?? "pk");
  const run = useMutation({ mutationFn: () => post("/aso-intel/opportunities", { seed: seed.trim(), store, country }) });
  useEffect(() => { if (sp.get("seed")) run.mutate(); }, []);  // eslint-disable-line react-hooks/exhaustive-deps
  const d: any = run.data;
  return (
    <div className="space-y-4">
      <PageHeader title="Keyword Opportunity Score" subtitle="Keywords around a seed term ranked by traffic (searched a lot) against difficulty (weak competition)" />
      <Card className="p-4"><form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); run.mutate(); }}>
        <Field label="Seed keyword"><Input value={seed} onChange={(e) => setSeed(e.target.value)} placeholder="e.g. carrom" /></Field>
        <Field label="Store"><Select value={store} onChange={(e) => setStore(e.target.value)}><option value="google_play">Google Play</option><option value="ios">App Store</option></Select></Field>
        <Field label="Country"><Select value={country} onChange={(e) => setCountry(e.target.value)}>{COUNTRIES.map((c) => <option key={c} value={c}>{flag(c)} {c.toUpperCase()}</option>)}</Select></Field>
        <Button variant="primary" disabled={run.isPending || seed.trim().length < 2}>{run.isPending ? "Scoring ~12 keywords (≈1 min)…" : "Find opportunities"}</Button>
      </form></Card>
      {run.error && <ErrorState error={run.error} />}
      {d && <>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Keywords scored" value={d.data.length} provenance="estimated" />
          <Kpi label="Best opportunity" value={<span className="text-base">{d.data[0]?.term ?? "—"}</span>} provenance="estimated" hint={d.data[0] ? `score ${d.data[0].opportunity}` : undefined} />
          <Kpi label="Seed traffic" value={d.data.find((x: any) => x.is_seed)?.traffic ?? "—"} provenance="estimated" />
          <Kpi label="Seed difficulty" value={d.data.find((x: any) => x.is_seed)?.difficulty ?? "—"} provenance="estimated" />
        </div>
        <Card className="overflow-hidden"><CardHeader title={`Opportunities around “${d.seed}”`} subtitle={d.meta.formula} />
          <table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>Keyword</th><th>Opportunity</th><th>Traffic</th><th>Difficulty</th><th>Top results</th><th></th></tr></thead>
            <tbody>{d.data.map((r: any) => <tr key={r.term}>
              <td><span className="font-medium">{r.term}</span>{r.is_seed && <Badge tone="violet" className="ml-1">seed</Badge>}</td>
              <td className="whitespace-nowrap">{r.opportunity === null ? <span className="text-xs text-muted">Search failed</span> : <><b className="mr-2 tabular-nums">{r.opportunity}</b><Bar v={r.opportunity} tone="bg-emerald-600" /></>}</td>
              <td className="whitespace-nowrap text-xs" title={r.traffic_note}><b className="tabular-nums">{r.traffic}</b> <span className="text-muted">{r.traffic_label}</span></td>
              <td className="whitespace-nowrap text-xs" title={r.median_ratings_top10 ? `Top-10 median ratings ${fmtInt(r.median_ratings_top10)} · title match ${r.title_match_pct}%` : undefined}>{r.difficulty ?? "—"} <span className="text-muted">{r.difficulty_label}</span></td>
              <td><div className="flex -space-x-1">{r.top.map((a: any) => <Link key={a.id} to={`/apps/${a.id}`} title={`${a.name} · ${fmtInt(a.rating_count)} ratings`}><AppIcon src={a.icon_url} name={a.name} size={22} /></Link>)}</div></td>
              <td className="whitespace-nowrap text-xs"><Link className="text-brand-700 hover:underline" to={`/aso?term=${encodeURIComponent(r.term)}&store=${d.store}&country=${d.country}`}>Results</Link></td></tr>)}</tbody></table></Card>
        <Notice>Traffic is estimated from the store's autocomplete and difficulty from the observed top-10 results; neither is a search-volume figure. Use the score to compare keywords against each other.</Notice>
      </>}
    </div>
  );
}

// ------------------------------------------------------------------ shared: own-app picker + search-term import
function OwnAppPicker({ value, onChange, kind }: { value: string | null; onChange: (id: string) => void; kind: "organic" | "paid" }) {
  const apps = useQuery({ queryKey: ["search-term-apps"], queryFn: () => api("/aso-intel/search-terms") });
  const list = apps.data?.data ?? [];
  useEffect(() => { if (!value && list[0]) onChange(String(list[0].id)); }, [list.length]);  // eslint-disable-line react-hooks/exhaustive-deps
  if (apps.isLoading) return <TableSkeleton rows={2} />;
  if (!list.length) return <Card><EmptyState title="Add your own app first">Go to <Link to="/my-apps" className="text-brand-700 underline">My Applications</Link> and add an app as your own.</EmptyState></Card>;
  return <Card className="flex flex-wrap items-end gap-3 p-3"><Field label="Your app"><Select value={value ?? ""} onChange={(e) => onChange(e.target.value)}>
    {list.map((a: any) => <option key={a.id} value={a.id}>{a.name} ({a.store === "google_play" ? "Play" : "iOS"}) · {a[kind]?.terms ? `${a[kind].terms} terms` : "no data"}</option>)}</Select></Field></Card>;
}

function TermsImport({ appId, sources, onDone }: { appId: string; sources: [string, string][]; onDone: () => void }) {
  const [text, setText] = useState("");
  const [source, setSource] = useState(sources[0][0]);
  const run = useMutation({ mutationFn: (preview: boolean) => post(`/aso-intel/search-terms/${appId}/import`, { csv: text, source, preview }), onSuccess: (r: any) => { if (!r.preview) onDone(); } });
  const r: any = run.data;
  return (
    <div className="space-y-3">
      <Field label="Report"><Select value={source} onChange={(e) => setSource(e.target.value)}>{sources.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select></Field>
      <Field label="CSV file"><input type="file" accept=".csv,text/csv" onChange={async (e) => { const f = e.target.files?.[0]; if (f) setText(await f.text()); }} /></Field>
      <Field label="…or paste CSV"><textarea className="h-36 w-full rounded-md border border-app bg-panel p-2 font-mono text-xs" value={text} onChange={(e) => setText(e.target.value)} placeholder={"Search term,Store listing visitors,Store listing acquirers\nludo,5400,1210\nludo game,2100,380"} /></Field>
      {run.error && <ErrorState error={run.error} />}
      {r?.preview && <Notice>{fmtInt(r.rows)} rows · {r.terms} terms · {fmtInt(r.installs)} installs{r.spend !== null ? ` · spend ${r.spend}` : ""}{r.from ? ` · ${fmtDate(r.from)} → ${fmtDate(r.to)}` : ""}. Top: {r.top_terms.slice(0, 4).map(([t, n]: any) => `${t} (${fmtInt(n)})`).join(", ")}</Notice>}
      <div className="flex justify-end gap-2"><Button onClick={() => run.mutate(true)} disabled={!text || run.isPending}>Check file</Button>
        <Button variant="primary" onClick={() => run.mutate(false)} disabled={!r?.preview || run.isPending}>Import {r?.rows ? `${fmtInt(r.rows)} rows` : ""}</Button></div>
    </div>
  );
}

// ------------------------------------------------------------------ Keyword Download Estimates (first-party)
export function KeywordDownloads() {
  const [appId, setAppId] = useParam("app", "");
  const { canWrite } = useAuth();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const q = useQuery({ queryKey: ["search-terms", appId, "organic"], queryFn: () => api(`/aso-intel/search-terms/${appId}`, { params: { kind: "organic" } }), enabled: !!appId });
  const d = q.data;
  return (
    <div className="space-y-4">
      <PageHeader title="Keyword Download Estimates" subtitle="Installs per search term for your own apps, from Google Play Console's search-terms report"
        actions={canWrite && appId && <Button size="sm" variant="primary" onClick={() => setOpen(true)}><Upload size={14} />Import search terms</Button>} />
      <Notice>Stores publish installs per keyword only to the app's developer (Play Console → Grow → Store performance → Search terms, or Acquisition reports). Competitors' keyword downloads aren't public; use Keyword Traffic and Opportunity for those.</Notice>
      <OwnAppPicker value={appId || null} onChange={setAppId} kind="organic" />
      {appId && (q.error ? <ErrorState error={q.error} /> : !d ? <TableSkeleton /> : !d.terms.length ? (
        <Card><EmptyState title="No search-term data for this app yet"><div className="space-y-1 text-left text-xs">
          <p><b>Play Console:</b> Grow users → Store performance → Store listing acquisition → Search terms → Export CSV. Columns used: Search term, Store listing visitors, Store listing acquirers (optional Date).</p>
          <p>Any CSV with <code>search term, installs[, visitors][, date]</code> works.</p>
          {canWrite && <Button size="sm" variant="primary" onClick={() => setOpen(true)}><Upload size={14} />Import search terms</Button>}</div></EmptyState></Card>
      ) : <>
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted"><ProvenanceBadge p="first_party" />{d.summary.sources.join(", ")}{d.summary.from && <span>· {fmtDate(d.summary.from)} → {fmtDate(d.summary.to)}</span>}</div>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Installs from search" value={fmtInt(d.summary.installs)} provenance="first_party" />
          <Kpi label="Search terms" value={d.summary.terms} provenance="first_party" />
          <Kpi label="Top term" value={<span className="text-base">{d.terms[0]?.term}</span>} provenance="first_party" hint={pct(d.terms[0]?.share)} />
          <Kpi label="Top 3 terms' share" value={pct(d.summary.top3_share)} provenance="first_party" />
        </div>
        <Card className="overflow-hidden"><CardHeader title="Search terms" subtitle="Conversion = installs ÷ store listing visitors from that search" />
          <table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>Search term</th><th className="text-right">Installs</th><th>Share</th><th className="text-right">Visitors</th><th className="text-right">Conversion</th><th className="text-right">Observed position</th></tr></thead>
            <tbody>{d.terms.map((t: any) => <tr key={t.term}><td className="font-medium">{t.term}</td><td className="text-right tabular-nums">{fmtInt(t.installs)}</td>
              <td className="whitespace-nowrap text-xs"><Bar v={(t.share ?? 0) * 100} /> {pct(t.share)}</td><td className="text-right text-xs tabular-nums">{fmtInt(t.impressions)}</td>
              <td className="text-right text-xs">{pct(t.conversion)}</td><td className="text-right text-xs">{t.position ? `#${t.position}` : <Link className="text-brand-700 hover:underline" to={`/aso?term=${encodeURIComponent(t.term)}`}>Check</Link>}</td></tr>)}</tbody></table></Card>
      </>)}
      <Dialog open={open} onOpenChange={setOpen} title="Import search terms" className="max-w-2xl">
        {appId && <TermsImport appId={appId} sources={[["play_console", "Google Play Console · Search terms"], ["other", "Other organic export"]]} onDone={() => { setOpen(false); qc.invalidateQueries({ queryKey: ["search-terms"] }); qc.invalidateQueries({ queryKey: ["search-term-apps"] }); }} />}
      </Dialog>
    </div>
  );
}

// ------------------------------------------------------------------ Search Ads Intelligence
export function SearchAdsIntel() {
  const [term, setTerm] = useParam("term", "");
  const [store, setStore] = useParam("store", "google_play");
  const [country, setCountry] = useParam("country", "pk");
  const [input, setInput] = useState(term);
  const [appId, setAppId] = useParam("app", "");
  const { canWrite } = useAuth();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const q = useQuery({ queryKey: ["search-ads", term, store, country], queryFn: () => api("/aso-intel/search-ads", { params: { term, store, country } }), enabled: term.length >= 2 });
  const scan = useMutation({ mutationFn: () => post(`/aso-intel/search-ads/scan?term=${encodeURIComponent(term)}&store=${store}&country=${country}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["search-ads"] }) });
  const paid = useQuery({ queryKey: ["search-terms", appId, "paid"], queryFn: () => api(`/aso-intel/search-terms/${appId}`, { params: { kind: "paid" } }), enabled: !!appId });
  const d = q.data;
  const range = (r?: number[]) => (r ? (r[0] === r[1] ? fmtInt(r[0]) : `${fmtInt(r[0])}–${fmtInt(r[1])}`) : "—");
  return (
    <div className="space-y-4">
      <PageHeader title="Search Ads Intelligence" subtitle="Who competes for a keyword and buys ads, plus your own Apple Search Ads / Google Ads search-term results" />
      <Card className="p-4"><form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); setTerm(input.trim().toLowerCase()); }}>
        <Field label="Keyword"><Input value={input} onChange={(e) => setInput(e.target.value)} placeholder="e.g. ludo" /></Field>
        <Field label="Store"><Select value={store} onChange={(e) => setStore(e.target.value)}><option value="google_play">Google Play</option><option value="ios">App Store</option></Select></Field>
        <Field label="Country"><Select value={country} onChange={(e) => setCountry(e.target.value)}>{COUNTRIES.map((c) => <option key={c} value={c}>{flag(c)} {c.toUpperCase()}</option>)}</Select></Field>
        <Button variant="primary" disabled={input.trim().length < 2}>Analyze keyword</Button>
      </form></Card>
      {q.isFetching && !d && <Card className="p-4 text-sm text-muted">Fetching the top results and their publishers' ad activity…</Card>}
      {q.error && <ErrorState error={q.error} onRetry={q.refetch} />}
      {d && <>
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted"><ProvenanceBadge p="observed" />{d.meta.source}
          {canWrite && <Button size="sm" onClick={() => scan.mutate()} disabled={scan.isPending}><RefreshCw size={12} className={scan.isPending ? "animate-spin" : ""} />{scan.isPending ? "Checking ads…" : "Check ads for these publishers"}</Button>}</div>
        {scan.data?.stopped && <Notice>{scan.data.message}</Notice>}
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Keyword traffic" value={d.summary.traffic} provenance="estimated" hint={d.summary.traffic_label} />
          <Kpi label={`Top-10 publishers advertising in ${d.summary.region.toUpperCase()}`} value={`${d.summary.advertising} / ${d.summary.top10}`} provenance="observed" hint={`${d.summary.scanned} publishers checked`} />
          <Kpi label="Paid pressure" value={d.summary.paid_pressure === null ? "—" : `${d.summary.paid_pressure}%`} provenance="observed" hint={d.summary.checked ? `Of the ${d.summary.checked} checked publishers, share that ran Google ads in the last 30 days` : "Use “Check ads for these publishers”"} />
          <Kpi label="Your paid installs on this term" value={d.own_paid.installs ? fmtInt(d.own_paid.installs) : "—"} provenance={d.own_paid.installs ? "first_party" : "unavailable"} hint={d.own_paid.spend ? `spend ${d.own_paid.spend}` : "Import your Search Ads report below"} />
        </div>
        <Card className="overflow-hidden"><CardHeader title={`Top 10 for “${d.term}”`} subtitle="Observed search order with each publisher's Google ad activity" />
          <div className="overflow-x-auto"><table className="data-table w-full text-xs"><thead><tr className="text-left text-muted"><th>#</th><th>App</th><th>Publisher</th><th>Verified advertiser</th><th className="text-right">Ads US · 30d</th><th className="text-right">Ads PK · 30d</th><th>Formats</th></tr></thead>
            <tbody>{d.results.map((r: any) => { const a = r.ads; return <tr key={r.position}><td>#{r.position}</td>
              <td><Link to={`/apps/${r.app.id}`} className="flex items-center gap-2 hover:text-brand-700"><AppIcon src={r.app.icon_url} name={r.app.name} size={22} /><span className="max-w-[200px] truncate">{r.app.name}</span></Link></td>
              <td>{r.publisher ? <Link to={`/publishers/${r.publisher.id}`} className="hover:underline">{r.publisher.name}</Link> : "—"}</td>
              {!a ? <td colSpan={4} className="text-muted">Not checked yet</td> : a.status !== "matched" ? <td colSpan={4} className="text-muted">{a.status === "no_match" ? "No verified Google advertiser" : a.status === "ambiguous" ? "Name shared by several advertisers" : "Retry later"}</td>
                : <><td><a href={a.url} target="_blank" rel="noreferrer" className="text-brand-700 hover:underline">{a.advertiser_name}</a></td><td className="text-right tabular-nums">{range(a.regions?.us)}</td><td className="text-right tabular-nums">{range(a.regions?.pk)}</td><td>{Object.keys(a.formats || {}).join(", ")}</td></>}
            </tr>; })}</tbody></table></div></Card>
      </>}
      <div className="flex items-center justify-between"><h2 className="flex items-center gap-1.5 font-semibold">Your Search Ads results<InfoTip text={helpFor("Your Search Ads results")} /></h2>{canWrite && appId && <Button size="sm" variant="primary" onClick={() => setOpen(true)}><Upload size={14} />Import search-term report</Button>}</div>
      <OwnAppPicker value={appId || null} onChange={setAppId} kind="paid" />
      {appId && (paid.error ? <ErrorState error={paid.error} /> : !paid.data ? <TableSkeleton rows={3} /> : !paid.data.terms.length ? (
        <Card><EmptyState title="No paid search-term data for this app"><p className="text-xs">Apple Search Ads: Reports → Search terms → Download CSV. Google Ads: Keywords → Search terms → Download. Columns used: Search term, Impressions, Taps/Clicks, Installs/Conversions, Spend/Cost.</p></EmptyState></Card>
      ) : <>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Paid installs" value={fmtInt(paid.data.summary.installs)} provenance="first_party" />
          <Kpi label="Spend" value={paid.data.summary.spend ?? "—"} provenance="first_party" hint={paid.data.terms[0]?.currency} />
          <Kpi label="Cost per install" value={paid.data.summary.cpi ?? "—"} provenance="first_party" />
          <Kpi label="Search terms" value={paid.data.summary.terms} provenance="first_party" />
        </div>
        <Card className="overflow-hidden"><table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>Search term</th><th className="text-right">Impressions</th><th className="text-right">Taps</th><th className="text-right">TTR</th><th className="text-right">Installs</th><th className="text-right">Conv.</th><th className="text-right">Spend</th><th className="text-right">CPT</th><th className="text-right">CPI</th></tr></thead>
          <tbody>{paid.data.terms.map((t: any) => <tr key={t.term}><td><button className="font-medium hover:underline" onClick={() => { setInput(t.term); setTerm(t.term); }}>{t.term}</button></td>
            <td className="text-right text-xs tabular-nums">{fmtInt(t.impressions)}</td><td className="text-right text-xs tabular-nums">{fmtInt(t.taps)}</td><td className="text-right text-xs">{pct(t.ttr)}</td>
            <td className="text-right tabular-nums">{fmtInt(t.installs)}</td><td className="text-right text-xs">{pct(t.conversion)}</td><td className="text-right text-xs">{t.spend ?? "—"}</td>
            <td className="text-right text-xs">{t.cpt ? t.cpt.toFixed(2) : "—"}</td><td className="text-right text-xs">{t.cpi ? t.cpi.toFixed(2) : "—"}</td></tr>)}</tbody></table></Card>
      </>)}
      <Notice>Competitor ad data is Google Ads Transparency Center at the publisher level (Search, YouTube, Display, Play). Apple doesn't publish which apps bid on a keyword; your own Apple Search Ads results come from your report.</Notice>
      <Dialog open={open} onOpenChange={setOpen} title="Import search-term report" className="max-w-2xl">
        {appId && <TermsImport appId={appId} sources={[["apple_search_ads", "Apple Search Ads · Search terms"], ["google_ads", "Google Ads · Search terms"], ["other", "Other paid export"]]} onDone={() => { setOpen(false); qc.invalidateQueries({ queryKey: ["search-terms"] }); qc.invalidateQueries({ queryKey: ["search-term-apps"] }); }} />}
      </Dialog>
    </div>
  );
}

// ------------------------------------------------------------------ Listing audit (Metadata / Description / Icon / Screenshots / Recommendations)
function ListingPicker({ onPick }: { onPick: (id: number) => void }) {
  const [q, setQ] = useState("");
  const found = useQuery({ queryKey: ["apps-find", q], queryFn: () => api<any>("/apps", { params: { q, page_size: 9 } }), enabled: q.trim().length >= 2 });
  const tracked = useQuery({ queryKey: ["my-apps-all"], queryFn: async () => {
    const [own, comp] = await Promise.all([api<any>("/my-apps", { params: { kind: "own" } }), api<any>("/my-apps", { params: { kind: "competitor" } })]);
    return [...(own.data ?? []).map((a: any) => ({ ...a, _k: "own" })), ...(comp.data ?? []).map((a: any) => ({ ...a, _k: "competitor" }))];
  } });
  const list = q.trim().length >= 2 ? found.data?.data ?? [] : tracked.data ?? [];
  return <Card className="space-y-3 p-4">
    <div className="relative"><Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" /><Input className="pl-8" placeholder="Search any collected app" value={q} onChange={(e) => setQ(e.target.value)} /></div>
    <div className="text-xs text-muted">{q.trim().length >= 2 ? "Search results" : "Your apps and competitors"}</div>
    <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{list.map((a: any) => <button key={a.id} onClick={() => onPick(a.id)} className="flex min-w-0 items-center gap-2 rounded-lg border border-app p-2 text-left hover:bg-gray-50 dark:hover:bg-white/5">
      <AppIcon src={a.icon_url} name={a.name} size={32} /><span className="min-w-0"><span className="block truncate text-sm font-medium">{a.name}</span>
        <span className="block text-[11px] text-muted">{a.store === "google_play" ? "Google Play" : "App Store"}{a._k ? ` · ${a._k === "own" ? "your app" : "competitor"}` : ""}</span></span></button>)}
      {!list.length && <p className="text-sm text-muted">{q.trim().length >= 2 ? "No collected app matches." : "No tracked apps yet. Search above."}</p>}</div>
  </Card>;
}

export function ListingAudit({ focus = "" }: { focus?: string }) {
  const [appId, setAppId] = useParam("app", "");
  const q = useQuery({ queryKey: ["listing-audit", appId], queryFn: () => api(`/aso-intel/listing-audit/${appId}`), enabled: !!appId, staleTime: 10 * 60_000 });
  const d = q.data;
  useEffect(() => { if (d && focus) setTimeout(() => document.getElementById(focus)?.scrollIntoView({ behavior: "smooth", block: "start" }), 300); }, [d, focus]);
  const TITLES: Record<string, string> = { metadata: "Metadata Optimization", description: "Description Analysis", icon: "App Icon Analysis", screenshots: "Screenshot Analysis", recommendations: "ASO Recommendations" };
  const tone = (p: string) => (p === "high" ? "red" : p === "medium" ? "amber" : "gray");
  return (
    <div className="space-y-4">
      <PageHeader title={TITLES[focus] ?? "Listing Audit"} subtitle="Title, keywords, description, icon and screenshots of any app compared with its category's most-rated apps"
        actions={appId && <Button size="sm" onClick={() => setAppId("")}>Pick another app</Button>} />
      {!appId ? <ListingPicker onPick={(id) => setAppId(String(id))} /> : q.error ? <ErrorState error={q.error} onRetry={q.refetch} /> : !d ? <Card className="p-4 text-sm text-muted">Analyzing the listing, icon colors and screenshots against category leaders…</Card> : <>
        <Card className="flex flex-wrap items-center justify-between gap-3 p-4">
          <Link to={`/apps/${d.app.id}`} className="flex items-center gap-3 hover:text-brand-700"><AppIcon src={d.app.icon_url} name={d.app.name} size={44} /><span><b>{d.app.name}</b><span className="block text-xs text-muted">{d.app.store === "google_play" ? "Google Play" : "App Store"} · {d.app.primary_genre} · compared with {d.peers} category leaders</span></span></Link>
          <ProvenanceBadge p="observed" />
        </Card>
        <Card id="recommendations"><CardHeader title="ASO recommendations" subtitle="Rule-based, from the checks below; most important first" />
          <ul className="space-y-1.5 p-4 text-sm">{d.recommendations.map((r: any, i: number) => <li key={i} className="flex gap-2"><Badge tone={tone(r.priority)}>{r.priority}</Badge><span className="text-xs font-semibold">{r.area}</span><span>{r.text}</span></li>)}
            {!d.recommendations.length && <li className="text-muted">No issues found against category leaders.</li>}</ul></Card>
        <div className="grid gap-4 lg:grid-cols-2">
          <Card id="metadata"><CardHeader title="Metadata" subtitle={`Keywords checked: ${d.keywords_scope}`} />
            <div className="space-y-3 p-4 text-sm">
              <div><div className="text-xs text-muted">Title</div><div className="font-medium">{d.metadata.title}</div>
                <div className="mt-1 flex items-center gap-2 text-xs"><Bar v={(d.metadata.title_length / d.metadata.title_limit) * 100} tone={d.metadata.title_length > d.metadata.title_limit ? "bg-red-600" : "bg-brand-600"} />{d.metadata.title_length}/{d.metadata.title_limit} characters{d.metadata.peer_title_median ? ` · leaders' median ${d.metadata.peer_title_median}` : ""}</div></div>
              {d.metadata.keywords.length ? <table className="data-table w-full text-xs"><thead><tr className="text-left text-muted"><th>Keyword</th><th>In title</th><th className="text-right">Description</th><th className="text-right">Density</th><th className="text-right">Position</th></tr></thead>
                <tbody>{d.metadata.keywords.map((k: any) => <tr key={k.term}><td title={k.why ? `Checked because ${k.why}` : undefined}>{k.term}{k.why && <span className="block text-[10px] text-muted">{k.why}</span>}</td><td>{k.in_title ? "✓" : "—"}</td><td className="text-right">{k.description_mentions}×</td><td className="text-right">{k.density_pct}%</td>
                  <td className="text-right">{(() => { const p = d.keyword_positions.find((x: any) => x.term === k.term)?.position; return p ? `#${p}` : "—"; })()}</td></tr>)}</tbody></table>
                : <p className="text-xs text-muted">None of your tracked keywords relate to this app. Track keywords in <Link to="/aso/tracking" className="text-brand-700 underline">Keyword Rankings</Link>; check new ideas in <Link to="/aso/traffic" className="text-brand-700 underline">Keyword Traffic</Link>.</p>}
              {d.keywords_not_relevant?.length > 0 && <p className="text-[11px] text-muted">Not checked (unrelated to this app: it doesn't rank for them, their words aren't in the listing and its category doesn't rank for them): {d.keywords_not_relevant.join(", ")}</p>}
            </div></Card>
          <Card id="description"><CardHeader title="Description" info="Word count against the category leaders' median, number of lines, bullets and emoji, the first line users see before “more”, the most used terms, and terms common in the leaders' descriptions that this one lacks." subtitle={`${fmtInt(d.description.words)} words${d.description.peer_median_words ? ` · leaders' median ${fmtInt(d.description.peer_median_words)}` : ""}`} />
            <div className="space-y-3 p-4 text-xs">
              <div className="grid grid-cols-3 gap-2 text-center"><div className="rounded border border-app p-2"><div className="text-muted">Lines</div><b>{d.description.lines}</b></div><div className="rounded border border-app p-2"><div className="text-muted">Bullets</div><b>{d.description.bullets}</b></div><div className="rounded border border-app p-2"><div className="text-muted">Emoji</div><b>{d.description.emoji}</b></div></div>
              {d.description.first_line && <div><div className="text-muted">First line (what users see first)</div><p className="italic">“{d.description.first_line}”</p></div>}
              <div><div className="mb-1 text-muted">Most used terms</div><div className="flex flex-wrap gap-1">{d.description.top_terms.slice(0, 16).map((t: any) => <Badge key={t.term}>{t.term} <span className="text-muted">{t.count}</span></Badge>)}</div></div>
              {d.description.missing_category_terms.length > 0 && <div><div className="mb-1 text-muted">Terms common in the category's leaders but missing here</div><div className="flex flex-wrap gap-1">{d.description.missing_category_terms.map((t: string) => <Badge key={t} tone="amber">{t}</Badge>)}</div></div>}
            </div></Card>
          <Card id="icon"><CardHeader title="App icon" subtitle="Colors measured from the store icon, compared with category leaders" />
            <div className="space-y-3 p-4 text-xs">{!d.icon.features ? <p className="text-muted">The icon couldn't be read.</p> : <>
              <div className="flex items-center gap-4"><AppIcon src={d.icon.url} name={d.app.name} size={72} />
                <div className="space-y-1"><div>Average color <span className="ml-1 inline-block h-3 w-6 rounded align-middle" style={{ background: d.icon.features.avg_hex }} /> {d.icon.features.avg_hex}</div>
                  <div>Brightness {pct(d.icon.features.brightness, 0)} · Contrast {pct(d.icon.features.contrast, 0)} · Saturation {pct(d.icon.features.saturation, 0)}</div>
                  <div>Dominant: {d.icon.features.dominant.map((x: any) => `${x.color} ${pct(x.share, 0)}`).join(", ")}</div></div></div>
              {d.icon.vs_peers && <div className="rounded border border-app p-2"><div>Distinctiveness vs leaders: <b>{pct(d.icon.vs_peers.uniqueness, 0)}</b> {d.icon.vs_peers.uniqueness < 0.25 ? <Badge tone="amber">blends in</Badge> : <Badge tone="green">stands out</Badge>}</div>
                <div className="mt-1 flex items-center gap-2">Closest in color: <AppIcon src={d.icon.vs_peers.closest.icon_url} name={d.icon.vs_peers.closest.name} size={22} /> {d.icon.vs_peers.closest.name}</div>
                <div className="mt-1 text-muted">Leaders' dominant colors: {d.icon.vs_peers.peer_dominant.map(([c, n]: any) => `${c} (${n})`).join(", ")}</div></div>}
              <div className="flex flex-wrap gap-2">{d.icon.peers.map((p: any) => <Link key={p.id} to={`/apps/${p.id}`} title={`${p.name} · ${p.avg_hex}`}><AppIcon src={p.icon_url} name={p.name} size={32} /></Link>)}</div>
            </>}</div></Card>
          <Card id="screenshots"><CardHeader title="Screenshots" subtitle={`Main set ${d.screenshots.main_set ?? d.screenshots.count}${d.screenshots.peer_median !== null && d.screenshots.peer_median !== undefined ? ` · leaders' main sets median ${d.screenshots.peer_median}` : ""} · compared on the ${d.screenshots.basis ?? "screenshots"}`} />
            <div className="space-y-3 p-4 text-xs">
              {d.screenshots.sets?.length > 0 && <div><div className="mb-1 text-muted">Screenshot sets on Google Play (grouped by image size; the largest is treated as the main, usually phone, set)</div>
                <div className="flex flex-wrap gap-1">{d.screenshots.sets.map((x: any, i: number) => <Badge key={i} tone={i === 0 ? "teal" : "gray"}>{x.count} × {x.width}×{x.height} {x.orientation}{i === 0 ? " · main" : ""}</Badge>)}</div>
                {d.screenshots.peer_total_median ? <div className="mt-1 text-muted">Leaders' total across all sets: median {d.screenshots.peer_total_median} (includes tablet/Chromebook sets)</div> : null}</div>}
              <div>Main set orientation: {Object.entries(d.screenshots.orientation).map(([k, v]: any) => `${v} ${k}`).join(", ") || "—"} <span className="text-muted">· leaders' main sets: {Object.entries(d.screenshots.peer_orientation).map(([k, v]: any) => `${v} ${k}`).join(", ") || "—"}</span></div>
              <div className="flex gap-2 overflow-x-auto pb-1">{d.screenshots.urls.map((u: string) => <img key={u} src={storeImage(u)} alt="" loading="lazy" className="h-40 min-w-[4rem] rounded border border-app bg-gray-100 dark:bg-white/5" />)}</div>
              {!d.screenshots.count && <p className="text-muted">No screenshots collected; refresh the app.</p>}
            </div></Card>
        </div>
        <p className="text-[11px] text-muted">{d.meta.note}</p>
      </>}
    </div>
  );
}
export const MetadataOptimization = () => <ListingAudit focus="metadata" />;
export const DescriptionAnalysis = () => <ListingAudit focus="description" />;
export const IconAnalysis = () => <ListingAudit focus="icon" />;
export const ScreenshotAnalysis = () => <ListingAudit focus="screenshots" />;
export const AsoRecommendations = () => <ListingAudit focus="recommendations" />;
