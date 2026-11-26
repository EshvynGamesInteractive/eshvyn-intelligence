import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, post } from "@/lib/api";
import { AppCell, Stars } from "@/components/AppCells";
import { Button, Card, EmptyState, ErrorState, Field, Input, Notice, PageHeader, Select } from "@/components/ui";
import { fmtDateTime } from "@/lib/utils";

export function ASO() {
  const [term, setTerm] = useState("");
  const [store, setStore] = useState("google_play");
  const [country, setCountry] = useState("pk");
  const [selected, setSelected] = useState<any>(null);
  const qc = useQueryClient();
  const search = useMutation({ mutationFn: (body: any) => post("/aso/research", body), onSuccess: (_, body) => {
    setSelected(body); qc.invalidateQueries({ queryKey: ["keyword-history"] });
  } });
  const history = useQuery({ queryKey: ["keyword-history", selected], queryFn: () => api("/aso/history", { params: selected }), enabled: !!selected });
  return <div className="space-y-4"><PageHeader title="Keyword Research" subtitle="Live public search results, Google Play suggestions and recorded position history" />
    <Card className="p-4"><form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); search.mutate({ term: term.trim(), store, country }); }}>
      <Field label="Keyword"><Input value={term} onChange={(e) => setTerm(e.target.value)} placeholder="e.g. ludo or car racing" /></Field>
      <Field label="Store"><Select value={store} onChange={(e) => setStore(e.target.value)}><option value="google_play">Google Play</option><option value="ios">App Store</option></Select></Field>
      <Field label="Country"><Select value={country} onChange={(e) => setCountry(e.target.value)}>{["pk","us","in","gb","ae","sa","de","fr","jp"].map((cc) => <option key={cc} value={cc}>{cc.toUpperCase()}</option>)}</Select></Field>
      <Button disabled={search.isPending || term.trim().length < 2} variant="primary">{search.isPending ? "Researching…" : "Research keyword live"}</Button>
    </form></Card>
    {search.error && <ErrorState error={search.error} />}
    {search.data && <><Notice>{search.data.meta.note}</Notice>
      <Card className="flex flex-wrap gap-2 p-3"><b className="text-sm">Suggestions</b>{search.data.suggestions.length ? search.data.suggestions.map((s: string) => <Button size="sm" key={s} onClick={() => { setTerm(s); search.mutate({ term:s,store,country }); }}>{s}</Button>) : <span className="text-xs text-muted">No public suggestions returned for this store/keyword.</span>}</Card>
      <Card className="overflow-x-auto"><table className="data-table w-full text-sm"><thead><tr className="text-left"><th>Observed position</th><th>App</th><th>Rating</th></tr></thead><tbody>{search.data.data.map((a: any) => <tr key={a.id}><td>#{a.position}</td><td><AppCell a={a} /></td><td><Stars v={a.rating} /></td></tr>)}</tbody></table>{!search.data.data.length && <EmptyState title="No results in this storefront" />}</Card>
      <Card className="overflow-x-auto"><h2 className="p-3 font-semibold">Recorded keyword positions · {selected?.term}</h2><table className="data-table w-full text-sm"><thead><tr className="text-left"><th>Captured</th><th>App</th><th>Position</th></tr></thead><tbody>{(history.data?.data ?? []).map((r: any) => <tr key={r.captured_at+r.app_id}><td>{fmtDateTime(r.captured_at)}</td><td><Link to={`/apps/${r.app_id}`} className="hover:underline">{r.name}</Link></td><td>#{r.position}</td></tr>)}</tbody></table></Card>
    </>}
    <Notice>History begins when you run a keyword search. Search volume, keyword downloads and difficulty scores need additional evidence and are not inferred from result positions.</Notice>
  </div>;
}
