import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, type AppRow } from "@/lib/api";
import { flag, fmtDateTime, fmtInt, fmtPrice } from "@/lib/utils";
import { Card, EmptyState, ErrorState, Field, Notice, PageHeader, ProvenanceBadge, Select, TableSkeleton } from "@/components/ui";
import { AppCell, DownloadsCell, RankDelta, Stars } from "@/components/AppCells";

export function useMeta() {
  const countries = useQuery({ queryKey: ["countries"], queryFn: () => api<any[]>("/meta/countries"), staleTime: Infinity });
  const categories = useQuery({ queryKey: ["categories"], queryFn: () => api<any[]>("/meta/categories"), staleTime: Infinity });
  return { countries: countries.data ?? [], categories: (categories.data ?? []).filter((c) => c.store === "ios") };
}

export function Charts() {
  const [sp, setSp] = useSearchParams();
  const country = sp.get("country") ?? "us";
  const category_id = sp.get("category_id") ?? "0";
  const chart = sp.get("chart") ?? "free";
  const date = sp.get("date") ?? "";
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); setSp(n, { replace: true }); };
  const { countries, categories } = useMeta();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["charts", country, category_id, chart, date],
    queryFn: () => api<{ data: (AppRow & { rank: number })[]; meta: any }>("/charts", { params: { country, category_id, chart, date } }),
  });
  return (
    <div className="space-y-4">
      <PageHeader title="Top Charts" subtitle="Apple App Store · iPhone · observed public charts (top 100 per list)" />
      <Card className="flex flex-wrap items-end gap-3 p-3">
        <Field label="Store"><Select value="ios" onChange={() => {}}><option value="ios">Apple App Store</option><option disabled>Google Play (awaiting provider)</option></Select></Field>
        <Field label="Chart">
          <div className="flex rounded-lg border border-app p-0.5">
            {["free", "paid", "grossing"].map((c) => (
              <button key={c} onClick={() => set("chart", c)} className={`rounded-md px-3 py-1.5 text-sm capitalize cursor-pointer ${chart === c ? "bg-brand-700 text-white" : "hover:bg-black/5 dark:hover:bg-white/5"}`}>{c}</button>
            ))}
          </div>
        </Field>
        <Field label="Country">
          <Select value={country} onChange={(e) => set("country", e.target.value)}>
            {countries.map((c) => <option key={c.code} value={c.code}>{flag(c.code)} {c.name}</option>)}
          </Select>
        </Field>
        <Field label="Category">
          <Select value={category_id} onChange={(e) => set("category_id", e.target.value)}>
            {categories.map((c) => <option key={c.id} value={c.id}>{c.parent ? "  └ " : ""}{c.name}</option>)}
          </Select>
        </Field>
        <Field label="Snapshot on or before"><input type="date" value={date} onChange={(e) => set("date", e.target.value)} className="h-9 rounded-lg border border-app bg-panel px-2 text-sm" /></Field>
        <div className="ml-auto text-xs text-muted">{data?.meta.captured_at && <>Captured {fmtDateTime(data.meta.captured_at)} <ProvenanceBadge p="observed" /></>}</div>
      </Card>
      {error && <ErrorState error={error} onRetry={refetch} />}
      <Card className="overflow-hidden">
        {isLoading ? <TableSkeleton /> : !data?.data.length ? (
          <EmptyState title="No snapshot for this chart yet">{data?.meta.message} Collection currently covers the countries and genres configured in Admin → Jobs.</EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table w-full text-sm">
              <thead><tr className="text-left text-xs text-muted"><th className="w-12">#</th><th className="w-14">Δ</th><th>App</th><th>Category</th><th>Price</th><th>Rating</th><th className="text-right">Ratings</th><th>Est. downloads (lifetime)</th><th>Est. 30d</th></tr></thead>
              <tbody>
                {data.data.map((a) => (
                  <tr key={a.id}>
                    <td className="font-semibold">{a.rank}</td>
                    <td><RankDelta change={a.rank_change} isNew={a.is_new} /></td>
                    <td><AppCell a={a} /></td>
                    <td className="text-xs">{a.primary_genre}</td>
                    <td className="text-xs">{fmtPrice(a.price, a.currency)}</td>
                    <td className="text-xs"><Stars v={a.rating} /></td>
                    <td className="text-right text-xs tabular-nums">{fmtInt(a.rating_count)}</td>
                    <td><DownloadsCell m={a.downloads_lifetime} /></td><td><DownloadsCell m={a.downloads_30d} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <Notice>Rank changes compare against the previous snapshot at least 20 hours older. Downloads marked EST come from Eshvyn's ratings-ratio model v0 (real Apple rating counts for this country's store, divided by a typical 1–5% rating rate). Hover a value for its range and confidence. It is uncalibrated until checked against App Store Connect data. 30-day estimates appear after 7 days of daily collection.</Notice>
    </div>
  );
}
