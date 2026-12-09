import { useEffect, useMemo, useState } from "react";
import { EChart, rankOption } from "@eshvyn/charts";
import { useUi } from "@/lib/store";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, post } from "@/lib/api";
import { AppCell, RankDelta, Stars } from "@/components/AppCells";
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, Input, Notice, PageHeader, Select } from "@/components/ui";
import { fmtDateTime } from "@/lib/utils";

export function ASO() {
  const [sp] = useSearchParams();
  const [term, setTerm] = useState(sp.get("term") ?? "");
  const [store, setStore] = useState(sp.get("store") ?? "google_play");
  const [country, setCountry] = useState(sp.get("country") ?? "pk");
  const [selected, setSelected] = useState<any>(null);
  const qc = useQueryClient();
  const search = useMutation({ mutationFn: (body: any) => post("/aso/research", body), onSuccess: (_, body) => {
    setSelected(body); qc.invalidateQueries({ queryKey: ["keyword-history"] });
  } });
  const history = useQuery({ queryKey: ["keyword-history", selected], queryFn: () => api("/aso/history", { params: selected }), enabled: !!selected });
  useEffect(() => { if (sp.get("term")) search.mutate({ term: sp.get("term"), store, country }); }, []);  // eslint-disable-line react-hooks/exhaustive-deps
  return <div className="space-y-4"><PageHeader title="Keyword Research" subtitle="Live public search results, each store's autocomplete suggestions, traffic, difficulty and recorded position history" />
    <Card className="p-4"><form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); search.mutate({ term: term.trim(), store, country }); }}>
      <Field label="Keyword"><Input value={term} onChange={(e) => setTerm(e.target.value)} placeholder="e.g. ludo or car racing" /></Field>
      <Field label="Store"><Select value={store} onChange={(e) => setStore(e.target.value)}><option value="google_play">Google Play</option><option value="ios">App Store</option></Select></Field>
      <Field label="Country"><Select value={country} onChange={(e) => setCountry(e.target.value)}>{["pk","us","in","gb","ae","sa","de","fr","jp"].map((cc) => <option key={cc} value={cc}>{cc.toUpperCase()}</option>)}</Select></Field>
      <Button disabled={search.isPending || term.trim().length < 2} variant="primary">{search.isPending ? "Researching…" : "Research keyword live"}</Button>
    </form></Card>
    {search.error && <ErrorState error={search.error} />}
    {search.data && <><Notice>{search.data.meta.note}</Notice>
      {search.data.difficulty?.score !== null && search.data.difficulty?.score !== undefined && (
        <Card className="flex flex-wrap items-center justify-between gap-3 p-3">
          <div className="flex items-center gap-2 text-sm">
            <b>Competition Difficulty:</b>
            <Badge tone={search.data.difficulty.score >= 75 ? "red" : search.data.difficulty.score >= 55 ? "amber" : search.data.difficulty.score >= 30 ? "blue" : "green"}>
              {search.data.difficulty.score}/100 · {search.data.difficulty.label}
            </Badge>
          </div>
          <span className="text-xs text-muted">Top-10 median ratings: {search.data.difficulty.median_ratings_top10?.toLocaleString() ?? "—"} · Exact title match: {search.data.difficulty.title_match_pct}%</span>
          {search.data.traffic && <div className="flex items-center gap-2 text-sm"><b>Traffic:</b><Badge tone={search.data.traffic.score >= 55 ? "green" : search.data.traffic.score >= 30 ? "blue" : "gray"}>{search.data.traffic.score}/100 · {search.data.traffic.label}</Badge>
            <b className="ml-2">Opportunity:</b><Badge tone={(search.data.opportunity ?? 0) >= 55 ? "green" : (search.data.opportunity ?? 0) >= 35 ? "amber" : "gray"}>{search.data.opportunity ?? "—"}/100</Badge>
            <Link className="text-xs text-brand-700 hover:underline" to={`/aso/opportunities?seed=${encodeURIComponent(selected?.term ?? "")}&store=${store}&country=${country}`}>Related opportunities →</Link></div>}
        </Card>
      )}
      <Card className="flex flex-wrap gap-2 p-3"><b className="text-sm">Suggestions</b>{search.data.suggestions.length ? search.data.suggestions.map((s: string) => <Button size="sm" key={s} onClick={() => { setTerm(s); search.mutate({ term:s,store,country }); }}>{s}</Button>) : <span className="text-xs text-muted">No public suggestions returned for this store/keyword.</span>}</Card>
      <Card className="overflow-x-auto"><table className="data-table w-full text-sm"><thead><tr className="text-left"><th>Observed position</th><th>App</th><th>Rating</th></tr></thead><tbody>{search.data.data.map((a: any) => <tr key={a.id}><td>#{a.position}</td><td><AppCell a={a} /></td><td><Stars v={a.rating} /></td></tr>)}</tbody></table>{!search.data.data.length && <EmptyState title="No results in this storefront" />}</Card>
      <Card className="overflow-x-auto"><h2 className="p-3 font-semibold">Recorded keyword positions · {selected?.term}</h2><table className="data-table w-full text-sm"><thead><tr className="text-left"><th>Captured</th><th>App</th><th>Position</th></tr></thead><tbody>{(history.data?.data ?? []).map((r: any) => <tr key={`${r.captured_at}-${r.app_id}-${r.position}`}><td>{fmtDateTime(r.captured_at)}</td><td><Link to={`/apps/${r.app_id}`} className="hover:underline">{r.name}</Link></td><td>#{r.position}</td></tr>)}</tbody></table></Card>
    </>}
    <Notice>History begins when you run a keyword search. Suggestions are the store's own autocomplete. Traffic is estimated from autocomplete depth, difficulty from the top-10 results; installs per keyword are in Keyword Download Estimates (your own apps).</Notice>
  </div>;
}

export function TrackedKeywords() {
  const qc = useQueryClient();
  const [term, setTerm] = useState("");
  const [store, setStore] = useState("google_play");
  const [country, setCountry] = useState("pk");
  const [selected, setSelected] = useState<number | null>(null);
  const [metaApp, setMetaApp] = useState("");
  const dark = useUi((s) => s.theme === "dark");
  const list = useQuery({ queryKey: ["tracked-keywords"], queryFn: () => api("/aso/keywords") });
  const gap = useQuery({ queryKey: ["keyword-gap"], queryFn: () => api("/aso/gap") });
  const mine = useQuery({ queryKey: ["my-apps", "own"], queryFn: () => api("/my-apps", { params: { kind: "own" } }) });
  const inv = () => { qc.invalidateQueries({ queryKey: ["tracked-keywords"] }); qc.invalidateQueries({ queryKey: ["keyword-gap"] }); qc.invalidateQueries({ queryKey: ["kw-hist"] }); qc.invalidateQueries({ queryKey: ["aso-visibility"] }); };
  const add = useMutation({ mutationFn: () => post("/aso/keywords", { term, store, country }), onSuccess: () => { setTerm(""); inv(); } });
  const remove = useMutation({ mutationFn: (id: number) => api(`/aso/keywords/${id}`, { method: "DELETE" }), onSuccess: inv });
  const refresh = useMutation({ mutationFn: () => post("/aso/keywords/refresh"), onSuccess: inv });
  const hist = useQuery({ queryKey: ["kw-hist", selected], queryFn: () => api(`/aso/keywords/${selected}/history`), enabled: !!selected });
  const meta = useQuery({ queryKey: ["aso-meta", metaApp, list.data?.data.length], queryFn: () => api(`/aso/metadata/${metaApp}`), enabled: !!metaApp });
  const visual = useQuery({ queryKey: ["aso-visual", metaApp], queryFn: () => api(`/aso/visual-audit/${metaApp}`), enabled: !!metaApp });
  const vis = useQuery({ queryKey: ["aso-visibility"], queryFn: () => api("/aso/visibility") });
  const loaded = !!list.data;
  const { hash } = useLocation();
  useEffect(() => {  // sidebar deep links: #rankings, #history, #gap, #visibility (also when already on this page)
    if (!loaded || !hash) return;
    const t = setTimeout(() => document.getElementById(hash.slice(1))?.scrollIntoView({ behavior: "smooth", block: "start" }), 300);
    return () => clearTimeout(t);
  }, [loaded, hash]);
  const option = useMemo(() => rankOption((hist.data?.series ?? []).map((s: any) => ({ name: `${s.name}${s.kind === "own" ? " (mine)" : ""}`,
    points: s.points.map((p: any) => [p.t + "Z", p.position]) }))), [hist.data]);
  return <div className="space-y-4">
    <PageHeader title="Keyword Tracking" subtitle="Save keywords; Eshvyn re-checks observed search positions daily for your apps and competitors"
      actions={<Button size="sm" disabled={refresh.isPending || !list.data?.data.length} onClick={() => refresh.mutate()}>{refresh.isPending ? "Checking…" : "Check all now"}</Button>} />
    <Card className="p-3"><form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
      <Field label="Keyword"><Input value={term} onChange={(e) => setTerm(e.target.value)} placeholder="e.g. car parking" /></Field>
      <Field label="Store"><Select value={store} onChange={(e) => setStore(e.target.value)}><option value="google_play">Google Play</option><option value="ios">App Store</option></Select></Field>
      <Field label="Country"><Select value={country} onChange={(e) => setCountry(e.target.value)}>{["pk","us","in","gb","ae","sa"].map((cc) => <option key={cc} value={cc}>{cc.toUpperCase()}</option>)}</Select></Field>
      <Button variant="primary" disabled={add.isPending || term.trim().length < 2}>Track keyword</Button>
    </form></Card>
    {[add.error, refresh.error, remove.error].filter(Boolean).map((e, i) => <ErrorState key={i} error={e} />)}
    {refresh.data && <Notice>Checked {refresh.data.checked} keyword(s){refresh.data.failed.length ? `; ${refresh.data.failed.length} failed: ${refresh.data.failed[0]}` : ""}.</Notice>}
    <Card id="rankings" className="overflow-x-auto">
      {!list.data?.data.length ? <EmptyState title="No tracked keywords yet">Track a keyword, then “Check all now”. Daily checks run automatically with Fetch data.</EmptyState> :
      <table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>Keyword</th><th>Store</th><th>My best position</th><th>Change</th><th>Best competitor</th><th>Results seen</th><th>Last checked</th><th></th></tr></thead>
        <tbody>{list.data.data.map((k: any) => <tr key={k.id} className={selected === k.id ? "bg-brand-50 dark:bg-brand-500/10" : ""}>
          <td><button className="font-medium hover:underline cursor-pointer" onClick={() => setSelected(k.id)}>{k.term}</button></td>
          <td className="text-xs">{k.store === "google_play" ? "Play" : "iOS"} · {k.country.toUpperCase()}</td>
          <td>{k.my_best_position ? <b>#{k.my_best_position}</b> : <span className="text-xs text-muted">not in top {k.results_observed || "results"}</span>}{k.my_best_app && <div className="text-xs text-muted">{k.my_best_app}</div>}</td>
          <td><RankDelta change={k.my_change} /></td>
          <td className="text-xs">{k.competitor_best_position ? `#${k.competitor_best_position} ${k.competitor_best_app}` : "—"}</td>
          <td className="text-xs">{k.results_observed}</td>
          <td className="text-xs">{k.last_checked_at ? fmtDateTime(k.last_checked_at) : "never"}{k.last_error && <div className="text-red-600">{k.last_error.slice(0, 80)}</div>}</td>
          <td><Button size="sm" variant="ghost" onClick={() => remove.mutate(k.id)}>Remove</Button></td></tr>)}</tbody></table>}
    </Card>
    {!selected && !!list.data?.data.length && <Card id="history" className="p-4 text-sm text-muted">Click a keyword above to see its position history for your apps and competitors.</Card>}
    {selected && <Card id="history"><CardHeader title={`Position history · ${hist.data?.term ?? ""}`} subtitle="Your tracked apps and competitors only" />
      <div className="p-3">{hist.data?.series.length ? <EChart option={option} height={280} dark={dark} /> : <EmptyState title="None of your tracked apps appeared in observed results yet" />}</div></Card>}
    <div className="grid gap-4 lg:grid-cols-2">
      <Card id="gap"><CardHeader title="Keyword gaps" subtitle="Competitors appear, your apps don't" />
        <ul className="space-y-1 p-4 text-sm">{(gap.data?.gaps ?? []).map((k: any) => <li key={k.id}><b>{k.term}</b> <span className="text-xs text-muted">{k.competitor_best_app} at #{k.competitor_best_position}</span></li>)}
          {!gap.data?.gaps.length && <li className="text-xs text-muted">No gaps found among tracked keywords.</li>}</ul></Card>
      <Card id="coverage"><CardHeader title="Listing keyword coverage" subtitle={<>Is each tracked keyword in your title/description? Full audit (any app): <Link to="/aso/listing" className="text-brand-700 underline">Listing Audit</Link></>} actions={
        <Select className="h-8 text-xs" value={metaApp} onChange={(e) => setMetaApp(e.target.value)}><option value="">Choose my app…</option>{(mine.data?.data ?? []).map((a: any) => <option key={a.id} value={a.id}>{a.name}</option>)}</Select>} />
        {meta.data ? <div className="p-4 text-xs">
          <table className="data-table w-full"><thead><tr className="text-left text-muted"><th>Keyword</th><th>In title</th><th>Description mentions</th><th>Density</th></tr></thead>
            <tbody>{meta.data.keywords.map((k: any) => <tr key={k.term}><td>{k.term}</td><td>{k.in_title ? "✓" : "—"}</td><td>{k.description_mentions}</td><td>{k.density_pct}%</td></tr>)}</tbody></table>
          <p className="mt-2 text-muted">Top description terms: {meta.data.top_description_terms.slice(0, 15).join(", ")}</p>
          {meta.data.recommendations.map((r: string) => <p key={r}>• {r}</p>)}
          {visual.data && (
            <div className="mt-3 border-t border-app pt-3">
              <div className="mb-1 font-semibold">Icon &amp; Screenshot Audit</div>
              <p className="text-muted">Icon: {visual.data.icon_present ? "Present" : "Missing"} · Screenshots: <b>{visual.data.screenshot_count}</b> (category median: {visual.data.category_median_screenshots} across {visual.data.compared_peers} leaders)</p>
              {visual.data.recommendations.map((r: string) => <p key={r} className="text-amber-700 dark:text-amber-300">• {r}</p>)}
            </div>
          )}
        </div> : <p className="p-4 text-xs text-muted">{mine.data?.data.length ? "Pick one of your apps." : "Add your apps in My Applications first."}</p>}</Card>
    </div>
    <Card id="visibility" className="overflow-x-auto">
      <CardHeader title="Organic Visibility" subtitle="Observed top-20 keyword visibility across your tracked apps and competitors" />
      {!vis.data?.data?.length ? <EmptyState title="No visibility data yet">Track apps in My Applications and check keywords to compute organic visibility.</EmptyState> : (
        <table className="data-table w-full text-sm">
          <thead><tr className="text-left text-xs text-muted"><th>App</th><th>Role</th><th>Visibility</th><th className="text-right">Top 3</th><th className="text-right">Top 10</th><th className="text-right">Top 20</th><th className="text-right">Best chart</th></tr></thead>
          <tbody>{vis.data.data.map((v: any) => (
            <tr key={v.app_id}>
              <td><Link to={`/apps/${v.app_id}`} className="font-medium hover:underline">{v.name}</Link></td>
              <td><Badge tone={v.kind === "own" ? "green" : "gray"}>{v.kind}</Badge></td>
              <td><b>{v.visibility_score}</b><span className="text-xs text-muted">/100</span></td>
              <td className="text-right tabular-nums">{v.top3}</td>
              <td className="text-right tabular-nums">{v.top10}</td>
              <td className="text-right tabular-nums">{v.top20}/{v.keywords_checked}</td>
              <td className="text-right tabular-nums">{v.best_chart_rank ? `#${v.best_chart_rank}` : "—"}</td>
            </tr>
          ))}</tbody>
        </table>
      )}
    </Card>
    <Notice>Positions are the observed order of public search results that Eshvyn fetched (about the top 20, unpersonalised). Search volume isn&apos;t published by the stores.</Notice>
  </div>;
}
