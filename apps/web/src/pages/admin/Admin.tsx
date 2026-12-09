import { useState } from "react";
import { NavLink, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { api, post } from "@/lib/api";
import { firebaseEnabled } from "@/lib/firebase";
import { fmtDateTime, fmtInt } from "@/lib/utils";
import { Button, Card, CardHeader, Dialog, ErrorState, Field, Input, Kpi, PageHeader, Select, StatusBadge, TableSkeleton } from "@/components/ui";

function AdminNav() {
  const tabs = [["/admin", "Overview"], ["/admin/providers", "Data providers"], ["/admin/jobs", "Jobs"], ["/admin/users", "Users"], ["/admin/flags", "Feature flags"], ["/admin/audit", "Audit log"], ["/admin/models", "Models"]];
  return (
    <div className="mb-4 flex gap-1 border-b border-app">
      {tabs.map(([to, l]) => <NavLink key={to} to={to} end className={({ isActive }) => `-mb-px border-b-2 px-3 py-2 text-sm ${isActive ? "border-brand-600 font-medium" : "border-transparent text-muted hover:text-current"}`}>{l}</NavLink>)}
    </div>
  );
}

export function AdminOverview() {
  const { data, isLoading, error } = useQuery({ queryKey: ["admin-stats"], queryFn: () => api("/admin/stats"), refetchInterval: 15000 });
  const health = useQuery({ queryKey: ["health"], queryFn: () => api("/health") });
  return (
    <div>
      <PageHeader title="Administration" subtitle={`API ${health.data?.status ?? "…"} · database: ${health.data?.database ?? "…"}`} />
      <AdminNav />
      {error && <ErrorState error={error} />}
      {isLoading ? <TableSkeleton /> : data && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
            {Object.entries(data.tables).map(([k, v]) => <Kpi key={k} label={k.replace(/_/g, " ")} value={fmtInt(v as number)} />)}
          </div>
          <div className="grid gap-4 md:grid-cols-3">
            <Card><CardHeader title="Data freshness" /><dl className="space-y-1 p-4 text-xs">{Object.entries(data.freshness).map(([k, v]) => <div key={k} className="flex justify-between"><dt className="text-muted">{k.replace(/_/g, " ")}</dt><dd>{fmtDateTime(v as string)}</dd></div>)}</dl></Card>
            <Card><CardHeader title="Data completeness" /><dl className="space-y-1 p-4 text-xs">{Object.entries(data.completeness).map(([k, v]) => <div key={k} className="flex justify-between"><dt className="text-muted">{k.replace(/_/g, " ")}</dt><dd>{String(v)}%</dd></div>)}</dl></Card>
            <Card><CardHeader title="System health" /><dl className="space-y-1 p-4 text-xs"><div className="flex justify-between"><dt className="text-muted">Failed jobs</dt><dd>{data.failed_jobs}</dd></div><div className="flex justify-between"><dt className="text-muted">Workers</dt><dd>In-process (native dev)</dd></div></dl></Card>
          </div>
          <SchedulerCard s={data.scheduler} />
        </div>
      )}
    </div>
  );
}

function SchedulerCard({ s }: { s: any }) {
  const qc = useQueryClient();
  const run = useMutation({ mutationFn: () => post("/admin/scheduler/run-now"), onSuccess: () => setTimeout(() => qc.invalidateQueries({ queryKey: ["admin-stats"] }), 1000) });
  return (
    <Card>
      <CardHeader title="Daily collection schedule" subtitle="Runs inside the API server while it is running; catches up on start if today's run was missed"
        actions={<Button size="sm" onClick={() => run.mutate()} disabled={s.running || run.isPending}><Play size={14} />{s.running ? "Running…" : "Run now"}</Button>} />
      <dl className="grid grid-cols-2 gap-x-6 gap-y-1 p-4 text-xs md:grid-cols-3">
        <div className="flex justify-between"><dt className="text-muted">Status</dt><dd><StatusBadge s={!s.enabled ? "disabled" : s.running ? "running" : "active"} /></dd></div>
        <div className="flex justify-between"><dt className="text-muted">Daily at</dt><dd>{s.time} (local)</dd></div>
        <div className="flex justify-between"><dt className="text-muted">Countries</dt><dd>{s.countries.join(", ").toUpperCase()}</dd></div>
        <div className="flex justify-between"><dt className="text-muted">Next run</dt><dd>{s.next_run.replace("T", " ")}</dd></div>
        <div className="flex justify-between"><dt className="text-muted">Last started</dt><dd>{s.last_run_started?.replace("T", " ") ?? "—"}</dd></div>
        <div className="flex justify-between"><dt className="text-muted">Last finished</dt><dd>{s.last_run_finished?.replace("T", " ") ?? "—"}</dd></div>
        {s.last_error && <div className="col-span-full text-red-600">Last error: {s.last_error}</div>}
      </dl>
    </Card>
  );
}

export function AdminProviders() {
  const { data, isLoading } = useQuery({ queryKey: ["sources"], queryFn: () => api<any[]>("/admin/sources") });
  return (
    <div>
      <PageHeader title="Data providers" subtitle="Every metric is attributed to one of these sources" />
      <AdminNav />
      <Card className="overflow-hidden">{isLoading ? <TableSkeleton /> : (
        <table className="data-table w-full text-sm">
          <thead><tr className="text-left text-xs text-muted"><th>Provider</th><th>Kind</th><th>Status</th><th>Last success</th><th>Notes</th></tr></thead>
          <tbody>{data!.map((s) => (
            <tr key={s.key}><td><div className="font-medium">{s.name}</div><div className="font-mono text-[11px] text-muted">{s.key}</div></td><td className="text-xs">{s.kind}</td><td><StatusBadge s={s.status} /></td>
              <td className="text-xs">{fmtDateTime(s.last_success_at)}</td><td className="max-w-md whitespace-normal text-xs text-muted">{s.notes}{s.terms_url && <> · <a href={s.terms_url} target="_blank" rel="noreferrer" className="text-brand-700 underline">terms</a></>}{s.last_error && <div className="text-red-600">{s.last_error.slice(0, 200)}</div>}</td></tr>
          ))}</tbody>
        </table>)}
      </Card>
    </div>
  );
}

export function AdminJobs() {
  const qc = useQueryClient();
  const [sp, setSp] = useSearchParams();
  const status = sp.get("status") ?? "";
  const { data, isLoading } = useQuery({ queryKey: ["jobs", status], queryFn: () => api<any[]>("/admin/jobs", { params: { status } }), refetchInterval: 5000 });
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ job_type: "charts", countries: "us pk", genres: "" });
  const run = useMutation({
    mutationFn: () => post("/admin/jobs", { job_type: form.job_type, countries: form.countries.split(/[\s,]+/).filter(Boolean), genres: form.genres.split(/[\s,]+/).filter(Boolean) }),
    onSuccess: () => { setOpen(false); setTimeout(() => qc.invalidateQueries({ queryKey: ["jobs"] }), 800); },
  });
  return (
    <div>
      <PageHeader title="Data collection jobs" actions={<Button variant="primary" size="sm" onClick={() => setOpen(true)}><Play size={14} />Run job</Button>} />
      <AdminNav />
      <div className="mb-3 flex gap-2"><Select value={status} onChange={(e) => setSp(e.target.value ? { status: e.target.value } : {})}><option value="">All statuses</option>{["running", "succeeded", "partial", "failed"].map((s) => <option key={s}>{s}</option>)}</Select></div>
      <Card className="overflow-hidden">{isLoading ? <TableSkeleton /> : (
        <table className="data-table w-full text-sm">
          <thead><tr className="text-left text-xs text-muted"><th>#</th><th>Source</th><th>Type</th><th>Status</th><th className="text-right">Requests</th><th className="text-right">Records</th><th>Started</th><th>Finished</th><th>Error</th></tr></thead>
          <tbody>{data!.map((j) => (
            <tr key={j.id}><td>{j.id}</td><td className="text-xs">{j.source}</td><td className="text-xs">{j.type}</td><td><StatusBadge s={j.status} /></td><td className="text-right text-xs">{j.requests}</td>
              <td className="text-right text-xs">{fmtInt(j.records)}</td><td className="text-xs">{fmtDateTime(j.started_at)}</td><td className="text-xs">{fmtDateTime(j.finished_at)}</td><td className="max-w-xs truncate text-xs text-red-600">{j.error}</td></tr>
          ))}</tbody>
        </table>)}
      </Card>
      <Dialog open={open} onOpenChange={setOpen} title="Run a collection job">
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); run.mutate(); }}>
          <Field label="Job"><Select value={form.job_type} onChange={(e) => setForm({ ...form, job_type: e.target.value })}><option value="charts">Apple top charts (+ metadata enrichment)</option><option value="enrich">Metadata enrichment only</option></Select></Field>
          {form.job_type === "charts" && <>
            <Field label="Countries (ISO codes)"><Input value={form.countries} onChange={(e) => setForm({ ...form, countries: e.target.value })} /></Field>
            <Field label="Genre IDs (blank = Overall + Games + all game sub-genres)"><Input value={form.genres} onChange={(e) => setForm({ ...form, genres: e.target.value })} placeholder="e.g. 0 6014 7015" /></Field>
            <p className="text-xs text-muted">≈ {form.countries.split(/[\s,]+/).filter(Boolean).length * (form.genres.split(/[\s,]+/).filter(Boolean).length || 18) * 3} requests at 1 request/second (Apple rate courtesy).</p>
          </>}
          <Button variant="primary" disabled={run.isPending}>Start</Button>
        </form>
      </Dialog>
    </div>
  );
}

export function AdminUsers() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["admin-users"], queryFn: () => api<any[]>("/admin/users") });
  const [f, setF] = useState({ email: "", name: "", role: "member", temporary_password: "" });
  const [err, setErr] = useState("");
  const invite = useMutation({ mutationFn: () => firebaseEnabled ? post("/admin/users", { email: f.email, name: f.name, role: f.role }) : post("/auth/team", f), onSuccess: () => { setF({ email: "", name: "", role: "member", temporary_password: "" }); setErr(""); qc.invalidateQueries({ queryKey: ["admin-users"] }); }, onError: (e: any) => setErr(e.message) });
  const patch = useMutation({ mutationFn: ({ id, body }: any) => api(`/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(body) }), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-users"] }) });
  return (
    <div>
      <PageHeader title="User management" />
      <AdminNav />
      <Card className="mb-4 p-3">
        <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); invite.mutate(); }}>
          <Field label="Email"><Input type="email" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
          <Field label="Name"><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <Field label="Role"><Select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>{["viewer", "member", "analyst", "admin"].map((r) => <option key={r}>{r}</option>)}</Select></Field>
          {!firebaseEnabled && <Field label="Temporary password"><Input type="password" minLength={10} required value={f.temporary_password} onChange={(e) => setF({ ...f, temporary_password: e.target.value })} /></Field>}
          <Button variant="primary">{firebaseEnabled ? "Approve email" : "Add user"}</Button>
          {err && <span className="text-xs text-red-600">{err}</span>}
        </form>
        {firebaseEnabled && <p className="mt-2 text-xs text-muted">The person then signs in with Google or Firebase email + password using exactly this address. Unticking Active blocks them.</p>}
      </Card>
      <Card className="overflow-hidden">
        <table className="data-table w-full text-sm">
          <thead><tr className="text-left text-xs text-muted"><th>User</th><th>Role</th><th>Active</th><th>Last login</th></tr></thead>
          <tbody>{(data ?? []).map((u) => (
            <tr key={u.id}><td>{u.name || "—"} <span className="text-xs text-muted">{u.email}</span></td>
              <td>{u.role === "owner" ? <StatusBadge s="owner" /> : <Select className="h-7 text-xs" value={u.role} onChange={(e) => patch.mutate({ id: u.id, body: { role: e.target.value } })}>{["viewer", "member", "analyst", "admin"].map((r) => <option key={r}>{r}</option>)}</Select>}</td>
              <td>{u.role !== "owner" ? <input type="checkbox" checked={u.active} onChange={(e) => patch.mutate({ id: u.id, body: { is_active: e.target.checked } })} /> : "✓"}</td>
              <td className="text-xs">{fmtDateTime(u.last_login_at)}</td></tr>
          ))}</tbody>
        </table>
      </Card>
    </div>
  );
}

export function AdminFlags() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["flags"], queryFn: () => api<any[]>("/admin/flags") });
  const set = useMutation({ mutationFn: ({ key, enabled }: any) => api(`/admin/flags/${key}`, { method: "PUT", params: { enabled } }), onSuccess: () => qc.invalidateQueries({ queryKey: ["flags"] }) });
  return (
    <div>
      <PageHeader title="Feature flags" /><AdminNav />
      <Card className="divide-y divide-[var(--border)]">{(data ?? []).map((f) => (
        <label key={f.key} className="flex items-center justify-between gap-4 px-4 py-3 text-sm"><span><span className="font-mono text-xs">{f.key}</span><span className="block text-xs text-muted">{f.description}</span></span>
          <input type="checkbox" checked={f.enabled} onChange={(e) => set.mutate({ key: f.key, enabled: e.target.checked })} /></label>
      ))}</Card>
    </div>
  );
}

export function AdminAudit() {
  const { data, isLoading } = useQuery({ queryKey: ["audit"], queryFn: () => api<any[]>("/admin/audit") });
  return (
    <div>
      <PageHeader title="Audit log" /><AdminNav />
      <Card className="overflow-hidden">{isLoading ? <TableSkeleton /> : (
        <table className="data-table w-full text-sm">
          <thead><tr className="text-left text-xs text-muted"><th>When</th><th>User</th><th>Action</th><th>Target</th></tr></thead>
          <tbody>{data!.map((a) => <tr key={a.id}><td className="text-xs">{fmtDateTime(a.at)}</td><td className="text-xs">{a.user_id ?? "—"}</td><td className="text-xs font-mono">{a.action}</td><td className="text-xs">{a.target}</td></tr>)}</tbody>
        </table>)}
      </Card>
    </div>
  );
}


export function AdminModels() {
  const q = useQuery({ queryKey: ["admin-models"], queryFn: () => api("/admin/models") });
  return <div><PageHeader title="Estimation model monitoring" /><AdminNav />
    <Card className="overflow-x-auto">{!q.data ? <TableSkeleton /> : !q.data.data.length ? <p className="p-4 text-sm text-muted">No model versions yet. They appear after the first estimates run.</p> :
      <table className="data-table w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th>Model</th><th>Status</th><th>Estimates</th><th>By store country</th><th>Avg confidence</th><th>Validation</th><th>Last computed</th></tr></thead>
        <tbody>{q.data.data.map((m: any) => <tr key={m.model + m.version}><td className="font-mono text-xs">{m.model}:{m.version}</td><td><StatusBadge s={m.status} /></td><td>{fmtInt(m.estimates)}</td>
          <td className="text-xs">{Object.entries(m.by_country).map(([c, n]: any) => `${c.toUpperCase()} ${fmtInt(n)}`).join(" · ")}</td><td>{m.avg_confidence}</td>
          <td className="text-xs">{Object.entries(m.validation).map(([s, n]: any) => `${s}: ${fmtInt(n)}`).join(", ")}</td><td className="text-xs">{fmtDateTime(m.last_computed)}</td></tr>)}</tbody></table>}</Card>
    <p className="mt-2 text-xs text-muted">{q.data?.meta.note}</p></div>;
}
