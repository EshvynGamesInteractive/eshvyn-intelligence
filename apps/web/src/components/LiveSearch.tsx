import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, post, type AppRow } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { AppCell, DownloadsCell, PlayInstallsCell, Stars } from "@/components/AppCells";
import { Button, Card, EmptyState, ErrorState, Field, Input, Notice, Select } from "@/components/ui";
import { fmtDateTime, fmtInt } from "@/lib/utils";

export function LiveSearch({ initialQuery = "", initialStore = "google_play", initialKind = "auto", autoRun = false }: {
  initialQuery?: string; initialStore?: string; initialKind?: string; autoRun?: boolean;
}) {
  const [query, setQuery] = useState(initialQuery);
  const [store, setStore] = useState(initialStore || "google_play");
  const [country, setCountry] = useState("pk");
  const [kind, setKind] = useState(initialKind);
  const [results, setResults] = useState<AppRow[]>([]);
  const [added, setAdded] = useState<Record<number, string>>({});
  const qc = useQueryClient();
  const { user } = useAuth();
  const canWrite = user && user.role !== "viewer";
  const search = useMutation({
    mutationFn: (body: { query: string; store: string; country: string; kind: string }) => post("/discover", body),
    onMutate: () => { setResults([]); setAdded({}); },
    onSuccess: (r) => { setResults(r.data); qc.invalidateQueries({ queryKey: ["apps"] }); qc.invalidateQueries({ queryKey: ["publishers"] }); },
  });
  const ran = useRef("");
  useEffect(() => {
    if (autoRun && canWrite && initialQuery.trim().length >= 2 && ran.current !== initialQuery) {
      ran.current = initialQuery;
      setQuery(initialQuery);
      search.mutate({ query: initialQuery, store: initialStore || "google_play", country, kind: initialKind });
    }
  }, [autoRun, initialQuery, initialStore, initialKind, canWrite]);
  const track = useMutation({
    mutationFn: async ({ ids, kind }: { ids: number[]; kind: string }) => {
      for (const id of ids) {
        await post(`/my-apps/${id}`, { kind });
        setAdded((s) => ({ ...s, [id]: kind }));
      }
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-apps"] }),
  });
  const refresh = useMutation({
    mutationFn: async (id: number) => {
      const result = await post(`/apps/${id}/refresh?country=${country}`);
      if (result.jobs?.some((j: any) => j.status === "failed")) throw new Error(result.jobs.map((j: any) => j.error).join("; "));
      const app = await api<AppRow>(`/apps/${id}`);
      setResults((rows) => rows.map((a) => a.id === id ? app : a));
    },
  });
  return <div className="space-y-3">
    <Card className="space-y-3 p-4">
      <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); search.mutate({ query: query.trim(), store, country, kind }); }}>
        <Field label="Live store search" className="min-w-64 flex-1"><Input aria-label="Live store search" placeholder="App or studio name, package ID, app/developer link" value={query} onChange={(e) => setQuery(e.target.value)} /></Field>
        <Field label="Store"><Select aria-label="Search store" value={store} onChange={(e) => setStore(e.target.value)}><option value="google_play">Google Play</option><option value="ios">Apple App Store</option></Select></Field>
        <Field label="Search for"><Select value={kind} onChange={(e) => setKind(e.target.value)}><option value="auto">Apps or studio</option><option value="apps">Apps</option><option value="publisher">Developer portfolio</option></Select></Field>
        <Field label="Country"><Select value={country} onChange={(e) => setCountry(e.target.value)}>{["pk", "us", "in", "gb", "ae", "sa", "bd", "id", "tr", "ca", "au", "de", "fr", "jp", "kr", "br", "mx", "eg", "ng", "ph"].map((cc) => <option key={cc} value={cc}>{cc.toUpperCase()}</option>)}</Select></Field>
        <Button type="submit" variant="primary" disabled={!canWrite || search.isPending || query.trim().length < 2}>{search.isPending ? "Searching live store…" : "Search live"}</Button>
      </form>
      <p className="text-xs text-muted">Searches the store now, including apps not already in Eshvyn. Paste a developer profile link for the most precise portfolio match. First five results load full details; other apps can be refreshed individually.</p>
      {!canWrite && <Notice>A member or admin account is needed to import live store results.</Notice>}
      {search.error && <ErrorState error={search.error} />}
    </Card>
    {search.isPending && <Notice>Fetching public store results and app details. This can take 10–30 seconds.</Notice>}
    {search.isSuccess && <>
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
        <span>{results.length} live results · {search.data.meta.store === "google_play" ? "Google Play" : "App Store"} · {search.data.meta.country.toUpperCase()} · fetched {fmtDateTime(search.data.meta.fetched_at)}</span>
        <Link to="/my-apps" className="ml-auto text-brand-700 underline">My Applications</Link>
        <Link to="/competitors" className="text-brand-700 underline">Tracked competitors</Link>
      </div>
      {search.data.meta.warnings?.map((w: string) => <Notice key={w}>{w}</Notice>)}
      {search.data.publishers?.length > 0 && <Card className="flex flex-wrap gap-3 p-3 text-sm"><b>Publishers</b>{search.data.publishers.map((p: any) => <Link key={p.id} className="text-brand-700 underline" to={`/publishers/${p.id}`}>{p.name}</Link>)}</Card>}
      {!results.length ? <Card><EmptyState title="No live results">{search.data.meta.message}</EmptyState></Card> : <Card className="overflow-x-auto">
        <div className="flex flex-wrap gap-2 p-3">
          <Button size="sm" disabled={track.isPending} onClick={() => track.mutate({ ids: results.map((a) => a.id), kind: "own" })}>Add all results to My Applications</Button>
          <Button size="sm" disabled={track.isPending} onClick={() => track.mutate({ ids: results.map((a) => a.id), kind: "competitor" })}>Track all as competitors</Button>
        </div>
        <table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>App</th><th>Rating</th><th>Ratings</th><th>Lifetime installs / estimate</th><th>Actions</th></tr></thead>
          <tbody>{results.map((a) => <tr key={a.id}><td><AppCell a={a} /></td><td><Stars v={a.rating} /></td><td>{fmtInt(a.rating_count)}</td>
            <td>{a.store === "google_play" ? <PlayInstallsCell m={a.play_installs} /> : <DownloadsCell m={a.downloads_lifetime} />}</td>
            <td><div className="flex flex-wrap gap-1">
              {added[a.id] ? <span className="text-xs text-emerald-600">Added to {added[a.id] === "own" ? "My Applications" : "competitors"}</span> : <>
                <Button size="sm" disabled={track.isPending} onClick={() => track.mutate({ ids: [a.id], kind: "own" })}>My app</Button>
                <Button size="sm" disabled={track.isPending} onClick={() => track.mutate({ ids: [a.id], kind: "competitor" })}>Competitor</Button>
              </>}
              <Button size="sm" disabled={refresh.isPending} onClick={() => refresh.mutate(a.id)}>{refresh.isPending && refresh.variables === a.id ? "Refreshing…" : "Refresh details"}</Button>
            </div></td></tr>)}</tbody></table>
      </Card>}
    </>}
    {track.error && <ErrorState error={track.error} />}
    {refresh.error && <ErrorState error={refresh.error} />}
  </div>;
}
