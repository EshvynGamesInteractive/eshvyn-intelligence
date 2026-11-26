import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtInt } from "@/lib/utils";
import { AppCell, Stars } from "@/components/AppCells";
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, Notice, PageHeader, Select, TableSkeleton, Tabs, TabsContent, TabsList, TabsTrigger, Tip } from "@/components/ui";

export function GameIQ() {
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") ?? "explorer";
  return (
    <div className="space-y-4">
      <PageHeader title="Game IQ" subtitle="Original game taxonomy auto-tagged from public store descriptions. Every tag shows the phrases that matched." />
      <Tabs value={tab} onValueChange={(v) => setSp({ tab: v }, { replace: true })}>
        <TabsList>
          <TabsTrigger value="explorer">Game explorer</TabsTrigger>
          <TabsTrigger value="performance">Mechanic performance</TabsTrigger>
          <TabsTrigger value="concepts">Opportunity concepts (6-month roadmap)</TabsTrigger>
          <TabsTrigger value="taxonomy">Taxonomy</TabsTrigger>
        </TabsList>
        <TabsContent value="explorer" className="mt-4"><Explorer /></TabsContent>
        <TabsContent value="performance" className="mt-4"><Performance /></TabsContent>
        <TabsContent value="concepts" className="mt-4"><Concepts /></TabsContent>
        <TabsContent value="taxonomy" className="mt-4"><Taxonomy /></TabsContent>
      </Tabs>
    </div>
  );
}

function useTaxonomy() {
  return useQuery({ queryKey: ["gameiq-tax"], queryFn: () => api("/gameiq/taxonomy"), staleTime: 60_000 });
}

function TagChip({ t }: { t: any }) {
  return <Tip content={<>Matched: {t.matched_terms?.join(", ")}</>}><span><Badge tone={t.scheme === "mechanic" ? "teal" : t.scheme === "theme" ? "violet" : "gray"}>{t.tag}</Badge></span></Tip>;
}

function Explorer() {
  const tax = useTaxonomy();
  const [tags, setTags] = useState<string[]>([]);
  const [store, setStore] = useState("");
  const [noPuzzle, setNoPuzzle] = useState(true);
  const [charting, setCharting] = useState("");
  const [page, setPage] = useState(1);
  const q = useQuery({ queryKey: ["gameiq-ex", tags, store, noPuzzle, charting, page],
    queryFn: () => api("/gameiq/explorer", { params: { tag: tags, store, exclude_puzzle: noPuzzle, charting_in: charting, page } }) });
  const options = Object.values<any[]>(tax.data?.schemes ?? {}).flat().filter((t) => t.games > 0).sort((a, b) => b.games - a.games);
  return (
    <div className="space-y-3">
      <Card className="flex flex-wrap items-end gap-3 p-3">
        <Field label="Add tag filter (AND)"><Select value="" onChange={(e) => { if (e.target.value) { setTags([...new Set([...tags, e.target.value])]); setPage(1); } }}>
          <option value="">Choose tag…</option>{options.map((t) => <option key={t.tag} value={t.tag}>{t.tag} ({t.games})</option>)}</Select></Field>
        <Field label="Store"><Select value={store} onChange={(e) => setStore(e.target.value)}><option value="">Both</option><option value="google_play">Google Play</option><option value="ios">App Store</option></Select></Field>
        <Field label="Charting in"><Select value={charting} onChange={(e) => setCharting(e.target.value)}><option value="">Any</option><option value="pk">Pakistan</option><option value="us">US</option></Select></Field>
        <label className="flex items-center gap-2 pb-2 text-sm"><input type="checkbox" checked={noPuzzle} onChange={(e) => setNoPuzzle(e.target.checked)} />Exclude puzzle</label>
        <div className="flex flex-wrap gap-1 pb-2">{tags.map((t) => <button key={t} onClick={() => setTags(tags.filter((x) => x !== t))} className="rounded-full border border-app px-2 py-0.5 text-xs hover:border-red-400 cursor-pointer">{t} ×</button>)}</div>
      </Card>
      {q.error && <ErrorState error={q.error} />}
      <Card className="overflow-x-auto">
        {q.isLoading ? <TableSkeleton /> : !q.data?.data.length ? <EmptyState title="No games match">If no games are tagged yet, open the Taxonomy tab and run tagging.</EmptyState> : (
          <table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>Game</th><th>Store category</th><th>Rating</th><th className="text-right">Ratings</th><th>Installs (Play)</th><th>Tags (hover for evidence)</th></tr></thead>
            <tbody>{q.data.data.map((a: any) => <tr key={a.id}><td><AppCell a={a} /></td><td className="text-xs">{a.primary_genre}</td><td className="text-xs"><Stars v={a.rating} /></td>
              <td className="text-right text-xs">{fmtInt(a.rating_count)}</td><td className="text-xs">{a.install_bracket ?? "—"}</td>
              <td className="whitespace-normal"><div className="flex max-w-md flex-wrap gap-1">{a.tags.map((t: any) => <TagChip key={t.tag} t={t} />)}</div></td></tr>)}</tbody></table>)}
        <div className="flex items-center justify-between border-t border-app px-3 py-2 text-xs"><span>{fmtInt(q.data?.meta.total)} games</span>
          <div className="flex gap-2"><Button size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button><Button size="sm" disabled={!q.data || page * 50 >= q.data.meta.total} onClick={() => setPage(page + 1)}>Next</Button></div></div>
      </Card>
    </div>
  );
}

function Performance() {
  const [store, setStore] = useState("google_play");
  const [country, setCountry] = useState("pk");
  const [scheme, setScheme] = useState("mechanic");
  const q = useQuery({ queryKey: ["gameiq-perf", store, country, scheme], queryFn: () => api("/gameiq/performance", { params: { store, country, scheme, exclude_puzzle: true } }) });
  return (
    <div className="space-y-3">
      <Card className="flex flex-wrap gap-3 p-3">
        <Field label="Store"><Select value={store} onChange={(e) => setStore(e.target.value)}><option value="google_play">Google Play</option><option value="ios">App Store</option></Select></Field>
        <Field label="Country"><Select value={country} onChange={(e) => setCountry(e.target.value)}><option value="pk">Pakistan</option><option value="us">US</option></Select></Field>
        <Field label="Dimension"><Select value={scheme} onChange={(e) => setScheme(e.target.value)}><option value="mechanic">Mechanic</option><option value="theme">Theme</option><option value="mode">Mode</option><option value="monetization">Monetization</option></Select></Field>
      </Card>
      {q.data && <Notice>{q.data.meta.definition} Based on {q.data.meta.chart_games} charting games and {q.data.meta.collected_games} collected games (puzzle excluded).</Notice>}
      <Card className="overflow-x-auto">{q.isLoading ? <TableSkeleton /> : !q.data?.data.length ? <EmptyState title="No tagged games for this store yet" /> : (
        <table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>Tag</th><th>Demand/supply</th><th>Chart positions</th><th>Collected games</th><th>Median installs in chart</th><th>Avg rating in chart</th><th>Examples</th></tr></thead>
          <tbody>{q.data.data.map((r: any) => <tr key={r.tag}><td><Badge tone="teal">{r.tag}</Badge></td><td className="font-semibold">{r.demand_supply_ratio ?? "—"}</td>
            <td>{r.chart_positions} <span className="text-xs text-muted">({Math.round(r.chart_share * 100)}%)</span></td><td>{r.collected_games}</td>
            <td className="text-xs">{r.median_install_bracket_in_chart ? `${fmtInt(r.median_install_bracket_in_chart)}+` : "—"}</td><td className="text-xs">{r.avg_rating_in_chart ?? "—"}</td>
            <td className="whitespace-normal text-xs">{r.examples.map((e: any) => e.name).join(", ")}</td></tr>)}</tbody></table>)}</Card>
    </div>
  );
}

function Concepts() {
  const [store, setStore] = useState("google_play");
  const [country, setCountry] = useState("pk");
  const q = useQuery({ queryKey: ["gameiq-concepts", store, country], queryFn: () => api("/gameiq/concepts", { params: { store, country, limit: 30 } }) });
  return (
    <div className="space-y-3">
      <Card className="flex flex-wrap gap-3 p-3">
        <Field label="Store"><Select value={store} onChange={(e) => setStore(e.target.value)}><option value="google_play">Google Play</option><option value="ios">App Store</option></Select></Field>
        <Field label="Market"><Select value={country} onChange={(e) => setCountry(e.target.value)}><option value="pk">Pakistan</option><option value="us">US</option></Select></Field>
      </Card>
      {q.data && <Notice><b>Method:</b> {q.data.meta.method} <b>Caveat:</b> {q.data.meta.caveat} Excluded: {q.data.meta.excludes.join(", ")}.</Notice>}
      <Card className="overflow-x-auto">{q.isLoading ? <TableSkeleton /> : !q.data?.data.length ? <EmptyState title="Not enough evidence yet">Each concept needs at least two charting games. Collect charts and run Game IQ tagging first.</EmptyState> : (
        <table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>#</th><th>Concept</th><th>Slot</th><th>Demand/supply</th><th>Charting examples</th><th>Supply</th><th>Evidence</th></tr></thead>
          <tbody>{q.data.data.map((c: any) => <tr key={c.rank}><td>{c.rank}</td><td className="font-medium">{c.concept}</td><td><Badge tone="blue">{c.suggested_slot}</Badge></td>
            <td>{c.demand_supply_ratio}</td><td>{c.charting_examples}</td><td>{c.collected_supply}</td>
            <td className="whitespace-normal text-xs">{c.evidence.map((e: any) => <a key={e.id} href={`/apps/${e.id}`} className="mr-2 text-brand-700 hover:underline">{e.name}</a>)}</td></tr>)}</tbody></table>)}</Card>
    </div>
  );
}

function Taxonomy() {
  const qc = useQueryClient();
  const { user } = useAuth();
  const tax = useTaxonomy();
  const retag = useMutation({ mutationFn: () => post("/gameiq/retag"), onSuccess: () => qc.invalidateQueries() });
  const canRetag = user && ["analyst", "admin", "owner"].includes(user.role);
  return (
    <div className="space-y-3">
      <Card className="flex items-center justify-between p-3 text-sm"><span>Method <b>{tax.data?.method}</b>. {tax.data?.note}</span>
        {canRetag && <Button size="sm" variant="primary" disabled={retag.isPending} onClick={() => retag.mutate()}>{retag.isPending ? "Tagging…" : "Re-tag all games"}</Button>}</Card>
      {retag.data && <Notice>Tagged {fmtInt(retag.data.tagged_games)} games.</Notice>}
      <div className="grid gap-3 md:grid-cols-2">{Object.entries<any[]>(tax.data?.schemes ?? {}).map(([scheme, tags]) => (
        <Card key={scheme}><CardHeader title={scheme} />
          <ul className="max-h-80 space-y-1 overflow-y-auto p-4 text-xs">{tags.map((t) => <li key={t.tag}><b>{t.tag}</b> <span className="text-muted">({t.games} games)</span>: {t.phrases.join(", ")}</li>)}</ul></Card>))}</div>
    </div>
  );
}
