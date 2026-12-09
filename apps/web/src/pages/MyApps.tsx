import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useUi } from "@/lib/store";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, del, downloadFile, post } from "@/lib/api";
import { LiveSearch } from "@/components/LiveSearch";
import { AppCell, DownloadsCell, PlayInstallsCell, Stars } from "@/components/AppCells";
import { Button, Card, Dialog, EmptyState, ErrorState, Field, Input, Notice, PageHeader, Select, SourceTag, TableSkeleton } from "@/components/ui";
import { fmtInt } from "@/lib/utils";
import { InstallWindows } from "@/components/InstallCells";
import { RevenueCell } from "@/pages/RevenueModel";

export function MyApps({ kind = "own" }: { kind?: string }) {
  const qc = useQueryClient();
  const [showSearch, setShowSearch] = useState(true);
  const [importApp, setImportApp] = useState<any>(null);
  const { data, isLoading, error } = useQuery({ queryKey: ["my-apps", kind], queryFn: () => api("/my-apps", { params: { kind } }) });
  const remove = useMutation({ mutationFn: (id: number) => del(`/my-apps/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["my-apps"] }) });
  const refresh = useMutation({ mutationFn: async (id: number) => {
    const r = await post(`/apps/${id}/refresh`);
    const failure = r.jobs?.find((j: any) => j.error);
    if (failure) throw new Error(failure.error);
  }, onSuccess: () => qc.invalidateQueries({ queryKey: ["my-apps"] }) });
  const own = kind === "own";
  const nav = useNavigate();
  const setCompare = useUi((s) => s.setCompare);
  const [sel, setSel] = useState<number[]>([]);
  const status = useQuery({ queryKey: ["tracked-refresh"], queryFn: () => api("/my-apps/refresh/status"),
    refetchInterval: (q) => (q.state.data?.running ? 2500 : false) });
  const [wasRunning, setWasRunning] = useState(false);
  useEffect(() => {
    if (status.data?.running) setWasRunning(true);
    else if (wasRunning) { setWasRunning(false); qc.invalidateQueries({ queryKey: ["my-apps"] }); }
  }, [status.data?.running]);
  const refreshAll = useMutation({ mutationFn: () => post("/my-apps/refresh", undefined), onSuccess: () => qc.invalidateQueries({ queryKey: ["tracked-refresh"] }) });
  const st = status.data;
  return <div className="space-y-4">
    <PageHeader title={own ? "My Applications" : "Tracked Competitors"} subtitle="Find apps on the live store and add them yourself. No console connection needed for public data."
      actions={<>
        <Button size="sm" disabled={st?.running || refreshAll.isPending || !data?.data.length} onClick={() => refreshAll.mutate()}>{st?.running ? "Refreshing all…" : "Refresh all tracked"}</Button>
        <Button size="sm" disabled={sel.length < 2} onClick={() => { setCompare(sel); nav("/compare"); }}>Compare ({sel.length})</Button>
        <Button size="sm" onClick={() => downloadFile("/my-apps/export", { kind, format: "csv" }).catch((e) => alert(e.message))}>Export CSV</Button>
        <Button size="sm" onClick={() => downloadFile("/my-apps/export", { kind, format: "xlsx" }).catch((e) => alert(e.message))}>Excel</Button>
        <Button variant="primary" size="sm" onClick={() => setShowSearch(!showSearch)}>{showSearch ? "Hide search" : "Search & add apps"}</Button>
      </>} />
    {refreshAll.error && <ErrorState error={refreshAll.error} />}
    {st && !st.running && st.finished_at && <Notice>Last bulk refresh: {st.refreshed}/{st.requested} apps updated{st.failed?.length ? ` · ${st.failed.length} issue(s): ${st.failed.slice(0, 3).join("; ")}` : ""}.</Notice>}
    {(showSearch || (!isLoading && !data?.data.length)) && <LiveSearch />}
    {error && <ErrorState error={error} />}
    {remove.error && <ErrorState error={remove.error} />}
    {refresh.error && <ErrorState error={refresh.error} />}
    <Card className="overflow-x-auto">
      {isLoading ? <TableSkeleton /> : !data?.data.length ? <EmptyState title={own ? "Add your first app" : "Track your first competitor"}>Use live search above, then choose “My app” or “Competitor”.</EmptyState> :
        <table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th></th><th>App</th><th>Rating</th><th>Lifetime installs / estimate</th><th>Installs day / 7d / 30d</th>{!own && <th>Est. revenue (period shown)</th>}<th>{own ? "Actual downloads · last 30 complete days" : "30-day downloads"}</th><th>Actions</th></tr></thead>
          <tbody>{data.data.map((a: any) => <tr key={a.id}><td><input type="checkbox" aria-label={`Select ${a.name}`} checked={sel.includes(a.id)} onChange={(e) => setSel(e.target.checked ? [...sel, a.id].slice(0, 6) : sel.filter((x) => x !== a.id))} /></td><td><AppCell a={a} /></td><td><Stars v={a.rating} tag /></td><td>{a.store === "google_play" ? <PlayInstallsCell m={a.play_installs} /> : <DownloadsCell m={a.downloads_lifetime} />}</td><td><InstallWindows m={a.play_install_counter} store={a.store} /></td>{!own && <td><RevenueCell r={a.revenue_estimate} ag={a.appgazers_estimate} /></td>}
            <td className="text-xs">{own ? a.actual_downloads_30d.length ? a.actual_downloads_30d.map((m: any) => <div key={m.country}>{m.country.toUpperCase()}: {m.value !== null ? <><b>{fmtInt(m.value)} · imported actuals<SourceTag p="first_party" /></b>{m.revenue_30d !== null && m.revenue_30d !== undefined ? <> · revenue {m.revenue_30d.toLocaleString()} {m.revenue_currency}<SourceTag p="first_party" /></> : null}</> : <>{fmtInt(m.observed_total)} across {m.days_covered}/30 imported days (incomplete)<SourceTag p="first_party" /></>}</div>) : "Import your console daily downloads to see actuals" : <DownloadsCell m={a.downloads_30d} />}</td>
            <td><div className="flex flex-wrap gap-1"><Button size="sm" disabled={refresh.isPending} onClick={() => refresh.mutate(a.id)}>{refresh.isPending && refresh.variables === a.id ? "Refreshing…" : "Refresh"}</Button>
              {own && <Button size="sm" onClick={() => setImportApp(a)}>Import downloads</Button>}
              <Button size="sm" variant="ghost" disabled={remove.isPending} onClick={() => remove.mutate(a.id)}>Untrack</Button></div></td></tr>)}</tbody>
        </table>}
    </Card>
    <Notice>{own ? "My Applications is your organization's saved app list, not proof of account ownership. Public install brackets are worldwide. Actual daily downloads can be imported from your console exports; private data stays within your organization." : "Competitor monthly downloads and revenue are not exposed by public Play listings. A lifetime install bracket cannot be turned into an accurate 30-day figure."}</Notice>
    {importApp && <DownloadImport app={importApp} close={() => setImportApp(null)} />}
  </div>;
}

function DownloadImport({ app, close }: { app: any; close: () => void }) {
  const qc = useQueryClient();
  const [csv, setCsv] = useState("date,country,downloads\n");
  const [source, setSource] = useState(app.store === "google_play" ? "Google Play Console export" : "App Store Connect export");
  const [fileError, setFileError] = useState("");
  const preview = useMutation({ mutationFn: () => post(`/my-apps/${app.id}/downloads/import`, { csv, source, preview: true }) });
  const save = useMutation({ mutationFn: () => post(`/my-apps/${app.id}/downloads/import`, { csv, source, preview: false }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["my-apps"] }); close(); } });
  return <Dialog open onOpenChange={(open) => !open && close()} title={`Import daily downloads · ${app.name}`}>
    <div className="space-y-3 text-sm">
      <p>Use your own daily report, normalized to <code>date,country,downloads</code> with optional <code>revenue,currency</code> columns (e.g. <code>2026-10-01,ww,1520,12.40,USD</code>). One row per completed date/country; past months are fine. Use <code>ww</code> for worldwide. Include zero days; missing dates stay missing. Re-importing a day replaces it.</p>
      <Field label="Source"><Input value={source} onChange={(e) => { setSource(e.target.value); preview.reset(); }} /></Field>
      <input type="file" accept=".csv,text/csv" aria-label="Download CSV file" onChange={async (e) => {
        const f = e.target.files?.[0]; if (!f) return;
        if (f.size > 1000000) { setFileError("Maximum file size is 1 MB."); return; }
        setFileError(""); setCsv(await f.text()); preview.reset();
      }} />
      <textarea aria-label="Daily downloads CSV" value={csv} onChange={(e) => { setCsv(e.target.value); preview.reset(); }} className="h-44 w-full rounded-lg border border-app bg-panel p-3 font-mono text-xs" />
      {fileError && <Notice>{fileError}</Notice>}
      {preview.error && <ErrorState error={preview.error} />}{save.error && <ErrorState error={save.error} />}
      <Button disabled={preview.isPending || !source.trim()} onClick={() => preview.mutate()}>Validate & preview</Button>
      {preview.data && <Card className="space-y-2 p-3"><p>{preview.data.rows} rows · {preview.data.from} to {preview.data.to} · countries: {preview.data.countries.join(", ")}</p>
        <p>Existing rows with the same app/date/country will be updated. The 30-day total appears only when all 30 daily rows are present for that country.</p>
        <Button variant="primary" disabled={save.isPending} onClick={() => save.mutate()}>{save.isPending ? "Importing…" : "Import these rows"}</Button></Card>}
    </div>
  </Dialog>;
}
