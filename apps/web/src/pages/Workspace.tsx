import { useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, Plus, Trash2 } from "lucide-react";
import { ALL_FEATURES, findFeature } from "@eshvyn/shared";
import { api, del, post } from "@/lib/api";
import { fmtDateTime, fmtInt } from "@/lib/utils";
import { Button, Card, CardHeader, EmptyState, Field, Input, PageHeader, StatusBadge, TableSkeleton } from "@/components/ui";
import { AppCell, ObservedInt, Stars } from "@/components/AppCells";
import { useAuth } from "@/lib/auth";

const READ_ONLY = "Your role is viewer (read-only). Ask an admin for member access to change this.";

export function Watchlists() {
  const qc = useQueryClient();
  const { canWrite } = useAuth();
  const { data, isLoading } = useQuery({ queryKey: ["watchlists"], queryFn: () => api<any[]>("/watchlists") });
  const [name, setName] = useState("");
  const [active, setActive] = useState<number | null>(null);
  const create = useMutation({ mutationFn: () => post("/watchlists", { name }), onSuccess: (w) => { setName(""); setActive(w.id); qc.invalidateQueries({ queryKey: ["watchlists"] }); } });
  const remove = useMutation({ mutationFn: (id: number) => del(`/watchlists/${id}`), onSuccess: () => { setActive(null); qc.invalidateQueries({ queryKey: ["watchlists"] }); } });
  const sel = active ?? data?.[0]?.id ?? null;
  const detail = useQuery({ queryKey: ["watchlist", sel], queryFn: () => api(`/watchlists/${sel}`), enabled: !!sel });
  const removeApp = useMutation({ mutationFn: (appId: number) => del(`/watchlists/${sel}/apps/${appId}`), onSuccess: () => { qc.invalidateQueries({ queryKey: ["watchlist", sel] }); qc.invalidateQueries({ queryKey: ["watchlists"] }); } });
  return (
    <div className="space-y-4">
      <PageHeader title="Watchlists" subtitle="Track competitors and reference titles. Add apps from the explorer or any app page." />
      <div className="grid gap-4 lg:grid-cols-4">
        <Card className="p-3">
          {canWrite ? (
            <form className="mb-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); name && create.mutate(); }}>
              <Input placeholder="New watchlist" value={name} onChange={(e) => setName(e.target.value)} /><Button variant="primary" size="icon" aria-label="Create watchlist"><Plus size={16} /></Button>
            </form>
          ) : <p className="mb-3 text-xs text-muted" data-testid="read-only-note">{READ_ONLY}</p>}
          {isLoading ? <TableSkeleton rows={3} /> : (
            <ul className="space-y-1 text-sm">
              {data?.map((w) => (
                <li key={w.id}><button onClick={() => setActive(w.id)} className={`flex w-full items-center justify-between rounded-md px-2 py-1.5 cursor-pointer ${sel === w.id ? "bg-brand-50 font-medium dark:bg-brand-500/10" : "hover:bg-black/5 dark:hover:bg-white/5"}`}>{w.name}<span className="text-xs text-muted">{w.count}</span></button></li>
              ))}
              {data?.length === 0 && <li className="text-xs text-muted">No watchlists yet.</li>}
            </ul>
          )}
        </Card>
        <Card className="lg:col-span-3 overflow-hidden">
          {!sel ? <EmptyState title={canWrite ? "Create your first watchlist" : "No watchlists yet"} /> : (
            <>
              <CardHeader title={detail.data?.name ?? "…"} subtitle={`${detail.data?.apps.length ?? 0} apps`} actions={canWrite ? <Button size="sm" variant="ghost" onClick={() => confirm("Delete this watchlist?") && remove.mutate(sel)}><Trash2 size={14} />Delete</Button> : undefined} />
              {detail.data?.apps.length ? (
                <table className="data-table w-full text-sm">
                  <thead><tr className="text-left text-xs text-muted"><th>App</th><th>Category</th><th>Rating</th><th className="text-right">Ratings</th><th></th></tr></thead>
                  <tbody>{detail.data.apps.map((a: any) => (
                    <tr key={a.id}><td><AppCell a={a} /></td><td className="text-xs">{a.primary_genre}</td><td className="text-xs"><Stars v={a.rating} tag /></td><td className="text-right text-xs"><ObservedInt v={a.rating_count} /></td>
                      <td className="text-right">{canWrite && <Button size="sm" variant="ghost" onClick={() => removeApp.mutate(a.id)}>Remove</Button>}</td></tr>
                  ))}</tbody>
                </table>
              ) : <EmptyState title="Empty watchlist">{canWrite ? <>Add apps from the <Link to="/apps" className="text-brand-700 underline">App Explorer</Link>.</> : "No apps in this watchlist."}</EmptyState>}
            </>
          )}
        </Card>
      </div>
    </div>
  );
}

export function SavedSearches() {
  const qc = useQueryClient();
  const { canWrite } = useAuth();
  const { data, isLoading } = useQuery({ queryKey: ["saved-searches"], queryFn: () => api<any[]>("/saved-searches") });
  const remove = useMutation({ mutationFn: (id: number) => del(`/saved-searches/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["saved-searches"] }) });
  return (
    <div className="space-y-4">
      <PageHeader title="Saved Searches" subtitle="Saved App Explorer filter sets for your organization" />
      {!canWrite && <p className="text-xs text-muted" data-testid="read-only-note">{READ_ONLY}</p>}
      <Card className="overflow-hidden">
        {isLoading ? <TableSkeleton rows={4} /> : !data?.length ? <EmptyState title="No saved searches">{canWrite ? "Use “Save search” in the App Explorer." : "Members can save App Explorer filters here."}</EmptyState> : (
          <table className="data-table w-full text-sm">
            <thead><tr className="text-left text-xs text-muted"><th>Name</th><th>Filters</th><th>Created</th><th></th></tr></thead>
            <tbody>{data.map((s) => (
              <tr key={s.id}><td><Link className="font-medium hover:underline" to={`${s.route}?${new URLSearchParams(s.query)}`}>{s.name}</Link></td>
                <td className="max-w-md truncate text-xs text-muted">{Object.entries(s.query).filter(([k]) => !["page", "page_size"].includes(k)).map(([k, v]) => `${k}=${v}`).join(" · ") || "—"}</td>
                <td className="text-xs">{fmtDateTime(s.created_at)}</td><td className="text-right">{canWrite && <Button size="sm" variant="ghost" onClick={() => remove.mutate(s.id)}>Delete</Button>}</td></tr>
            ))}</tbody>
          </table>
        )}
      </Card>
    </div>
  );
}

export function Activity() {
  const { data, isLoading } = useQuery({ queryKey: ["overview"], queryFn: () => api("/overview") });
  return (
    <div className="space-y-4">
      <PageHeader title="Notifications & Activity" />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card><CardHeader title="Collection jobs" />
          {isLoading ? <TableSkeleton rows={5} /> : <ul className="divide-y divide-[var(--border)] text-sm">{data.recent_jobs.map((j: any) => (
            <li key={j.id} className="flex items-center justify-between px-4 py-2"><span>#{j.id} {j.source} · {j.type} · {fmtInt(j.records)} records</span><StatusBadge s={j.status} /></li>))}</ul>}
        </Card>
        <Card><CardHeader title="Organization activity" />
          {isLoading ? <TableSkeleton rows={5} /> : <ul className="divide-y divide-[var(--border)] text-sm">{data.activity.map((a: any, i: number) => (
            <li key={i} className="flex items-center justify-between px-4 py-2"><span>{a.action} <span className="text-muted">{a.target}</span></span><span className="text-xs text-muted">{fmtDateTime(a.at)}</span></li>))}
            {data.activity.length === 0 && <li className="p-4 text-xs text-muted">No activity yet.</li>}</ul>}
        </Card>
      </div>
    </div>
  );
}

export function FeatureStatus() {
  const { id = "" } = useParams();
  const f = findFeature(id);
  if (!f) return <EmptyState title="Unknown feature" />;
  if (f.implemented && !f.route.startsWith("/feature/")) return <Navigate to={f.route} replace />;
  const siblings = ALL_FEATURES.filter((x) => x.group === f.group);
  const live = siblings.filter((x) => x.implemented);
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <PageHeader title={f.name} subtitle={f.group} actions={<StatusBadge s={f.status} />} />
      <Card className="space-y-3 p-5 text-sm">
        <p>
          {f.status === "Awaiting Data Provider" && <>This module still needs a data integration. Public app and publisher search is available now; private account metrics need your own report data or a supported connection. This is an implementation status, not a search error.</>}
          {f.status === "Not Started" && <>This feature is planned and is not implemented yet.</>}
          {f.status === "Blocked" && <>This feature is <b>blocked</b>: the required attribute is not exposed by any source we currently use.</>}
        </p>
        <dl className="grid grid-cols-[160px_1fr] gap-y-2 text-[13px]">
          <dt className="text-muted">Required data</dt><dd>{f.data_provider || "—"}</dd>
          <dt className="text-muted">Notes</dt><dd>{f.note || "—"}</dd>
          <dt className="text-muted">Feature ID</dt><dd className="font-mono text-xs">{f.id}</dd>
        </dl>
        <p className="text-xs text-muted">Tracked in FEATURE_MATRIX.json and TASKS.md. See research/DATA_SOURCE_RESEARCH.md for sourcing options.</p>
      </Card>
      <Card className="flex gap-3 p-4 text-sm"><Link to="/search" className="text-brand-700 underline">Search apps & publishers live</Link><Link to="/my-apps" className="text-brand-700 underline">My Applications & download imports</Link></Card>
      {live.length > 0 && (
        <Card className="p-4"><div className="mb-2 text-xs font-semibold text-muted">Available now in {f.group}</div>
          <div className="flex flex-wrap gap-2">{live.map((x) => <Link key={x.id} to={x.route} className="rounded-md border border-app px-2 py-1 text-xs hover:border-brand-500">{x.name}</Link>)}</div></Card>
      )}
    </div>
  );
}

export function Settings() {
  const qc = useQueryClient();
  const keys = useQuery({ queryKey: ["api-keys"], queryFn: () => api<any[]>("/auth/api-keys") });
  const team = useQuery({ queryKey: ["team"], queryFn: () => api<any[]>("/auth/team") });
  const [name, setName] = useState("");
  const [created, setCreated] = useState<string | null>(null);
  const create = useMutation({ mutationFn: () => post("/auth/api-keys", { name }), onSuccess: (r) => { setCreated(r.key); setName(""); qc.invalidateQueries({ queryKey: ["api-keys"] }); } });
  const revoke = useMutation({ mutationFn: (id: number) => del(`/auth/api-keys/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["api-keys"] }) });
  return (
    <div className="space-y-4">
      <PageHeader title="Settings" actions={<Button size="sm" asChild><a href="http://localhost:8000/docs" target="_blank" rel="noreferrer"><ExternalLink size={14} />API docs</a></Button>} />
      <Card>
        <CardHeader title="API keys" subtitle="Use as `Authorization: Bearer <key>` against the Eshvyn API" />
        <div className="space-y-3 p-4">
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); name && create.mutate(); }}>
            <Field label="Key name" className="w-64"><Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. analytics notebook" /></Field>
            <Button variant="primary" className="self-end">Create key</Button>
          </form>
          {created && <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs dark:bg-amber-500/10">Copy this key now — it will not be shown again:<code className="mt-1 block break-all font-mono">{created}</code></div>}
          <table className="data-table w-full text-sm">
            <thead><tr className="text-left text-xs text-muted"><th>Name</th><th>Prefix</th><th>Created</th><th>Last used</th><th></th></tr></thead>
            <tbody>{(keys.data ?? []).map((k) => (
              <tr key={k.id}><td>{k.name}</td><td className="font-mono text-xs">{k.prefix}…</td><td className="text-xs">{fmtDateTime(k.created_at)}</td><td className="text-xs">{fmtDateTime(k.last_used_at)}</td>
                <td className="text-right">{k.revoked ? <StatusBadge s="disabled" /> : <Button size="sm" variant="ghost" onClick={() => revoke.mutate(k.id)}>Revoke</Button>}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </Card>
      <Card>
        <CardHeader title="Team" subtitle="Admins can add members in Admin → Users" />
        <ul className="divide-y divide-[var(--border)] text-sm">{(team.data ?? []).map((u) => <li key={u.id} className="flex justify-between px-4 py-2"><span>{u.name || u.email} <span className="text-muted">{u.email}</span></span><StatusBadge s={u.role} /></li>)}</ul>
      </Card>
    </div>
  );
}
