import { LiveSearch } from "@/components/LiveSearch";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient, keepPreviousData } from "@tanstack/react-query";
import { flexRender, getCoreRowModel, useReactTable, type ColumnDef, type VisibilityState } from "@tanstack/react-table";
import { ArrowDownUp, Columns3, Download, GitCompare, ListPlus, Save, X } from "lucide-react";
import { api, downloadFile, post, type AppRow, type Paged } from "@/lib/api";
import { flag, fmtDate, fmtInt, fmtPrice } from "@/lib/utils";
import { useUi } from "@/lib/store";
import { Badge, Button, Card, Dialog, EmptyState, ErrorState, Field, Input, MetricValue, PageHeader, Select, TableSkeleton } from "@/components/ui";
import { AppCell, DownloadsCell, PlayInstallsCell, Stars } from "@/components/AppCells";
import { useMeta } from "./Charts";
import { useAuth } from "@/lib/auth";

const FILTER_KEYS = ["store", "min_installs", "q", "is_game", "genre_id", "exclude_genre_id", "price", "min_rating", "max_rating", "min_reviews",
  "max_reviews", "released_after", "released_before", "updated_after", "ranked_in", "match", "publisher_id", "min_downloads", "max_downloads"] as const;

const SORTABLE: Record<string, string> = { play_installs: "play_installs", downloads_lifetime: "downloads", name: "name", rating: "rating", rating_count: "rating_count", release_date: "release_date", current_version_date: "updated", price: "price" };

export function Explorer() {
  const [sp, setSp] = useSearchParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const { canWrite } = useAuth();
  const store = sp.get("store") ?? "";
  const { countries, categories } = useMeta(store);
  const { setCompare } = useUi();
  const page = Number(sp.get("page") ?? 1);
  const page_size = Number(sp.get("page_size") ?? 25);
  const sort = sp.get("sort") ?? "rating_count";
  const order = sp.get("order") ?? "desc";
  const filters = Object.fromEntries(FILTER_KEYS.map((k) => [k, sp.get(k) ?? ""]));
  const params = { ...filters, sort, order, page, page_size };
  const set = (patch: Record<string, string | number>) => {
    const n = new URLSearchParams(sp);
    Object.entries(patch).forEach(([k, v]) => (v === "" || v === undefined ? n.delete(k) : n.set(k, String(v))));
    if (!("page" in patch)) n.set("page", "1");
    setSp(n, { replace: true });
  };

  const { data, isLoading, isFetching, error, refetch } = useQuery({
    queryKey: ["apps", params],
    queryFn: () => api<Paged<AppRow>>("/apps", { params }),
    placeholderData: keepPreviousData,
  });

  const [selected, setSelected] = useState<Record<number, AppRow>>({});
  const [visibility, setVisibility] = useState<VisibilityState>({ release_date: sort === "release_date", price: true });
  useEffect(() => { if (sort === "release_date") setVisibility((v) => ({ ...v, release_date: true })); }, [sort]);
  const [showCols, setShowCols] = useState(false);
  const [wlOpen, setWlOpen] = useState(false);
  const [saveOpen, setSaveOpen] = useState(false);

  const columns = useMemo<ColumnDef<AppRow>[]>(() => [
    { id: "select", header: () => null, size: 32, cell: ({ row }) => (
      <input type="checkbox" aria-label={`Select ${row.original.name}`} checked={!!selected[row.original.id]}
        onChange={(e) => setSelected((s) => { const n = { ...s }; e.target.checked ? (n[row.original.id] = row.original) : delete n[row.original.id]; return n; })} />
    ) },
    { id: "name", header: "App", cell: ({ row }) => <AppCell a={row.original} /> },
    { id: "primary_genre", header: "Category", cell: ({ row }) => <span className="text-xs">{row.original.primary_genre || "—"}{row.original.is_game && <Badge tone="violet" className="ml-1">Game</Badge>}</span> },
    { id: "rating", header: "Rating", cell: ({ row }) => <span className="text-xs"><Stars v={row.original.rating} /></span> },
    { id: "rating_count", header: "Ratings", cell: ({ row }) => <span className="text-xs tabular-nums">{fmtInt(row.original.rating_count)}</span> },
    { id: "price", header: "Price", cell: ({ row }) => <span className="text-xs">{fmtPrice(row.original.price, row.original.currency)}</span> },
    { id: "release_date", header: "Released", cell: ({ row }) => <span className="text-xs">{fmtDate(row.original.release_date)}</span> },
    { id: "current_version_date", header: "Last update", cell: ({ row }) => <span className="text-xs">{fmtDate(row.original.current_version_date)}</span> },
    { id: "play_installs", header: "Play installs (worldwide, ≥)", cell: ({ row }) => row.original.store === "google_play" ? <PlayInstallsCell m={row.original.play_installs} /> : <span className="text-muted">—</span> },
    { id: "downloads_lifetime", header: "Est. downloads (lifetime, US)", cell: ({ row }) => <DownloadsCell m={row.original.downloads_lifetime} /> },
    { id: "downloads_30d", header: "Est. downloads 30d", cell: ({ row }) => <DownloadsCell m={row.original.downloads_30d} /> },
    { id: "revenue_30d", header: "Revenue 30d", cell: ({ row }) => {
      const m: any = row.original.revenue_30d;
      if (m?.provenance === "estimated" && m?.display) return <span className="whitespace-nowrap text-xs tabular-nums" title={`AppGazers 80% band (${m.period || "30d"})`}>{m.display} <span className="rounded bg-sky-100 px-1 text-[9px] font-semibold text-sky-800 dark:bg-sky-500/15 dark:text-sky-300">EST</span></span>;
      return <MetricValue m={m} />;
    } },
  ], [selected]);

  const table = useReactTable({ data: data?.data ?? [], columns, getCoreRowModel: getCoreRowModel(), manualPagination: true,
    manualSorting: true, state: { columnVisibility: visibility }, onColumnVisibilityChange: setVisibility });

  const watchlists = useQuery({ queryKey: ["watchlists"], queryFn: () => api<any[]>("/watchlists"), enabled: wlOpen });
  const addToWl = useMutation({
    mutationFn: async (wlId: number) => { for (const id of Object.keys(selected)) await post(`/watchlists/${wlId}/apps/${id}`); },
    onSuccess: () => { setWlOpen(false); setSelected({}); qc.invalidateQueries({ queryKey: ["watchlists"] }); },
  });
  const [saveName, setSaveName] = useState("");
  const saveSearch = useMutation({
    mutationFn: () => post("/saved-searches", { name: saveName, route: "/apps", query: Object.fromEntries(sp.entries()) }),
    onSuccess: () => { setSaveOpen(false); setSaveName(""); qc.invalidateQueries({ queryKey: ["saved-searches"] }); },
  });

  const total = data?.meta.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / page_size));
  const nSel = Object.keys(selected).length;
  const activeChips = FILTER_KEYS.filter((k) => filters[k] && k !== "match");
  const exportParams = { ...filters };

  return (
    <div className="space-y-4">
      <PageHeader title="App Explorer" subtitle={`${fmtInt(total)} apps match · Apple App Store + Google Play`}
        actions={<>
          {canWrite && <Button size="sm" onClick={() => setSaveOpen(true)}><Save size={14} />Save search</Button>}
          <Button size="sm" onClick={() => downloadFile("/apps/export", { ...exportParams, format: "csv" }).catch((e) => alert(e.message))}><Download size={14} />CSV</Button>
          <Button size="sm" onClick={() => downloadFile("/apps/export", { ...exportParams, format: "xlsx" }).catch((e) => alert(e.message))}><Download size={14} />Excel</Button>
        </>} />

      <LiveSearch initialStore={store || "google_play"} />
      <Card className="space-y-3 p-3">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
          <Field label="Store"><Select value={store} onChange={(e) => set({ store: e.target.value, genre_id: "", exclude_genre_id: "", min_downloads: "", max_downloads: "", min_installs: "" })}><option value="">All stores</option><option value="ios">Apple App Store</option><option value="google_play">Google Play</option></Select></Field>
          <Field label="Filter collected apps" className="col-span-2"><Input placeholder="Filter local results" key={filters.q} defaultValue={filters.q} onKeyDown={(e) => e.key === "Enter" && set({ q: (e.target as HTMLInputElement).value })} onBlur={(e) => e.target.value !== filters.q && set({ q: e.target.value })} /></Field>
          <Field label="Type"><Select value={filters.is_game} onChange={(e) => set({ is_game: e.target.value })}><option value="">All apps</option><option value="true">Games only</option><option value="false">Non-games</option></Select></Field>
          <Field label="Category"><Select value={filters.genre_id} onChange={(e) => set({ genre_id: e.target.value })}><option value="">Any</option>{categories.filter((c) => c.id !== "0").map((c) => <option key={c.store + c.id} value={c.id}>{c.parent ? "└ " : ""}{c.name}</option>)}</Select></Field>
          <Field label="Exclude category"><Select value={filters.exclude_genre_id} onChange={(e) => set({ exclude_genre_id: e.target.value })}><option value="">None</option>{categories.filter((c) => c.id !== "0").map((c) => <option key={c.store + c.id} value={c.id}>{c.name}</option>)}</Select></Field>
          <Field label="Charting in"><Select value={filters.ranked_in} onChange={(e) => set({ ranked_in: e.target.value })}><option value="">Any country</option>{countries.map((c) => <option key={c.code} value={c.code}>{flag(c.code)} {c.name}</option>)}</Select></Field>
          <Field label="Price"><Select value={filters.price} onChange={(e) => set({ price: e.target.value })}><option value="">Any</option><option value="free">Free</option><option value="paid">Paid</option></Select></Field>
          <Field label="Min rating"><Input type="number" step="0.1" min="0" max="5" defaultValue={filters.min_rating} onBlur={(e) => set({ min_rating: e.target.value })} /></Field>
          <Field label="Min ratings count"><Input type="number" min="0" defaultValue={filters.min_reviews} onBlur={(e) => set({ min_reviews: e.target.value })} /></Field>
          <Field label="Max ratings count"><Input type="number" min="0" defaultValue={filters.max_reviews} onBlur={(e) => set({ max_reviews: e.target.value })} /></Field>
          <Field label="Released after"><Input type="date" value={filters.released_after} onChange={(e) => set({ released_after: e.target.value })} /></Field>
          <Field label="Updated after"><Input type="date" value={filters.updated_after} onChange={(e) => set({ updated_after: e.target.value })} /></Field>
          {store !== "ios" && <Field label="Min Play installs (worldwide)"><Input type="number" min="0" defaultValue={filters.min_installs} onBlur={(e) => set({ min_installs: e.target.value })} /></Field>}
          <Field label="Min est. downloads (iOS)"><Input type="number" min="0" placeholder="e.g. 1000000" defaultValue={filters.min_downloads} onBlur={(e) => set({ min_downloads: e.target.value })} /></Field>
          <Field label="Max est. downloads (iOS)"><Input type="number" min="0" defaultValue={filters.max_downloads} onBlur={(e) => set({ max_downloads: e.target.value })} /></Field>
          <Field label="Combine metric filters"><Select value={filters.match || "all"} onChange={(e) => set({ match: e.target.value })}><option value="all">AND (all match)</option><option value="any">OR (any match)</option></Select></Field>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {activeChips.map((k) => (
            <button key={k} onClick={() => set({ [k]: "" })} className="inline-flex items-center gap-1 rounded-full border border-app px-2 py-0.5 hover:border-red-400 cursor-pointer">
              {k.replace(/_/g, " ")}: <b>{filters[k]}</b><X size={11} />
            </button>
          ))}
          {activeChips.length > 0 && <button onClick={() => setSp(new URLSearchParams(), { replace: true })} className="text-brand-700 hover:underline cursor-pointer">Clear all</button>}
          <span className="ml-auto text-muted">Play installs are observed worldwide lower bounds. iOS downloads are estimates (EST) from Apple rating counts. Revenue, ad networks and game engine need more data sources; see the feature matrix.</span>
        </div>
      </Card>

      {nSel > 0 && (
        <Card className="flex items-center gap-2 px-3 py-2 text-sm">
          <b>{nSel}</b> selected
          {canWrite && <Button size="sm" onClick={() => setWlOpen(true)}><ListPlus size={14} />Add to watchlist</Button>}
          <Button size="sm" disabled={nSel < 2} onClick={() => { setCompare(Object.keys(selected).map(Number)); nav("/compare"); }}><GitCompare size={14} />Compare</Button>
          <Button size="sm" variant="ghost" onClick={() => setSelected({})}>Clear</Button>
        </Card>
      )}

      {error && <ErrorState error={error} onRetry={refetch} />}
      <Card className="overflow-hidden">
        <div className="flex items-center justify-between border-b border-app px-3 py-2 text-xs">
          <div className="flex items-center gap-2">
            <ArrowDownUp size={13} className="text-muted" />Sort
            <Select className="h-7 text-xs" value={sort} onChange={(e) => set({ sort: e.target.value })}>
              <option value="play_installs">Play installs (worldwide)</option><option value="downloads">Est. downloads (iOS)</option><option value="rating_count">Ratings count</option><option value="rating">Rating</option><option value="release_date">Release date</option><option value="updated">Last update</option><option value="price">Price</option><option value="first_seen">First seen in Eshvyn</option><option value="name">Name</option>
              <option value="release_date">Release date</option><option value="updated">Last update</option><option value="price">Price</option>
            </Select>
            <Select className="h-7 text-xs" value={order} onChange={(e) => set({ order: e.target.value })}><option value="desc">Desc</option><option value="asc">Asc</option></Select>
            {isFetching && <span className="text-muted">Updating…</span>}
          </div>
          <div className="relative">
            <Button size="sm" variant="ghost" onClick={() => setShowCols(!showCols)}><Columns3 size={14} />Columns</Button>
            {showCols && (
              <div className="panel absolute right-0 top-9 z-20 w-48 p-2 shadow-lg">
                {table.getAllLeafColumns().filter((c) => c.id !== "select" && c.id !== "name").map((c) => (
                  <label key={c.id} className="flex items-center gap-2 px-1 py-1 text-xs"><input type="checkbox" checked={c.getIsVisible()} onChange={c.getToggleVisibilityHandler()} />{String(c.columnDef.header)}</label>
                ))}
              </div>
            )}
          </div>
        </div>
        {isLoading ? <TableSkeleton /> : !data?.data.length ? <EmptyState title="No apps match these filters">Try removing a filter, or search Apple live from the command palette.</EmptyState> : (
          <div className="max-h-[62vh] overflow-auto">
            <table className="data-table w-full text-sm">
              <thead>
                {table.getHeaderGroups().map((hg) => (
                  <tr key={hg.id} className="text-left text-xs text-muted">
                    {hg.headers.map((h) => {
                      const key = SORTABLE[h.column.id];
                      return (
                        <th key={h.id} onClick={() => key && set({ sort: key, order: sort === key && order === "desc" ? "asc" : "desc" })} className={key ? "cursor-pointer select-none hover:text-current" : ""}>
                          {flexRender(h.column.columnDef.header, h.getContext())}{key && sort === key && (order === "desc" ? " ↓" : " ↑")}
                        </th>
                      );
                    })}
                  </tr>
                ))}
              </thead>
              <tbody>
                {table.getRowModel().rows.map((r) => (
                  <tr key={r.id}>{r.getVisibleCells().map((c) => <td key={c.id}>{flexRender(c.column.columnDef.cell, c.getContext())}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="flex items-center justify-between border-t border-app px-3 py-2 text-xs">
          <span>Page {page} of {fmtInt(pages)}</span>
          <div className="flex items-center gap-2">
            <Select className="h-7 text-xs" value={page_size} onChange={(e) => set({ page_size: e.target.value })}>{[25, 50, 100, 200].map((n) => <option key={n} value={n}>{n} rows</option>)}</Select>
            <Button size="sm" disabled={page <= 1} onClick={() => set({ page: page - 1 })}>Previous</Button>
            <Button size="sm" disabled={page >= pages} onClick={() => set({ page: page + 1 })}>Next</Button>
          </div>
        </div>
      </Card>

      <Dialog open={wlOpen} onOpenChange={setWlOpen} title={`Add ${nSel} apps to a watchlist`}>
        <div className="space-y-2">
          {(watchlists.data ?? []).map((w) => <Button key={w.id} className="w-full justify-between" onClick={() => addToWl.mutate(w.id)}>{w.name}<span className="text-xs text-muted">{w.count} apps</span></Button>)}
          {watchlists.data?.length === 0 && <p className="text-sm text-muted">No watchlists yet — create one on the Watchlists page.</p>}
        </div>
      </Dialog>
      <Dialog open={saveOpen} onOpenChange={setSaveOpen} title="Save this search">
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); saveSearch.mutate(); }}>
          <Field label="Name"><Input required value={saveName} onChange={(e) => setSaveName(e.target.value)} placeholder="e.g. PK charting non-puzzle games" /></Field>
          <Button variant="primary" disabled={saveSearch.isPending}>Save</Button>
        </form>
      </Dialog>
    </div>
  );
}
