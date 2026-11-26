import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, del, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDateTime } from "@/lib/utils";
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, Input, Notice, PageHeader, Select, TableSkeleton } from "@/components/ui";

export function Alerts() {
  const qc = useQueryClient();
  const { isAdmin } = useAuth();
  const metrics = useQuery({ queryKey: ["alert-metrics"], queryFn: () => api<any[]>("/alerts/metrics") });
  const rules = useQuery({ queryKey: ["alert-rules"], queryFn: () => api<any[]>("/alerts/rules") });
  const notes = useQuery({ queryKey: ["notifications"], queryFn: () => api("/alerts/notifications") });
  const tracked = useQuery({ queryKey: ["tracked-all"], queryFn: async () => [
    ...(await api("/my-apps", { params: { kind: "own" } })).data, ...(await api("/my-apps", { params: { kind: "competitor" } })).data] });
  const settings = useQuery({ queryKey: ["alert-settings"], queryFn: () => api("/alerts/settings") });
  const [f, setF] = useState({ name: "", metric: "new_version", threshold: "5", app_id: "" });
  const [hook, setHook] = useState("");
  const inv = () => { qc.invalidateQueries({ queryKey: ["alert-rules"] }); qc.invalidateQueries({ queryKey: ["notifications"] }); };
  const create = useMutation({ mutationFn: () => post("/alerts/rules", { name: f.name || metrics.data?.find((m) => m.key === f.metric)?.label,
    metric: f.metric, threshold: Number(f.threshold || 0), app_id: f.app_id ? Number(f.app_id) : null }), onSuccess: inv });
  const remove = useMutation({ mutationFn: (id: number) => del(`/alerts/rules/${id}`), onSuccess: inv });
  const toggle = useMutation({ mutationFn: ({ id, active }: any) => api(`/alerts/rules/${id}`, { method: "PATCH", params: { active } }), onSuccess: inv });
  const evaluate = useMutation({ mutationFn: () => post("/alerts/evaluate"), onSuccess: inv });
  const readAll = useMutation({ mutationFn: () => post("/alerts/notifications/read"), onSuccess: inv });
  const saveHook = useMutation({ mutationFn: (url: string) => api("/alerts/settings", { method: "PUT", body: JSON.stringify({ webhook_url: url }) }),
    onSuccess: () => { setHook(""); qc.invalidateQueries({ queryKey: ["alert-settings"] }); } });
  const needsThreshold = ["rank_move", "rating_below", "ratings_growth", "keyword_move"].includes(f.metric);
  return (
    <div className="space-y-4">
      <PageHeader title="Alerts & Notifications" subtitle="Rules run automatically after every refresh, on observed data for your tracked apps and keywords"
        actions={<Button size="sm" onClick={() => evaluate.mutate()} disabled={evaluate.isPending}>{evaluate.isPending ? "Checking…" : "Check rules now"}</Button>} />
      {evaluate.data && <Notice>{evaluate.data.created} new notification(s).</Notice>}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Notifications" subtitle={`${notes.data?.meta.unread ?? 0} unread`} actions={<Button size="sm" variant="ghost" onClick={() => readAll.mutate()}>Mark all read</Button>} />
          {notes.isLoading ? <TableSkeleton rows={4} /> : !notes.data?.data.length ? <EmptyState title="No notifications yet">Create a rule, track apps, and refresh. Alerts fire when observed data changes.</EmptyState> : (
            <ul className="divide-y divide-[var(--border)]">{notes.data.data.map((n: any) => (
              <li key={n.id} className={`px-4 py-2.5 text-sm ${n.read ? "opacity-70" : ""}`}>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium">{!n.read && <span className="mr-1.5 inline-block h-2 w-2 rounded-full bg-brand-600" />}{n.app_id ? <Link className="hover:underline" to={`/apps/${n.app_id}`}>{n.title}</Link> : n.title}</span>
                  <span className="text-xs text-muted">{fmtDateTime(n.created_at)}</span>
                </div>
                <div className="text-xs text-muted">{n.body} <Badge>{n.kind.replace(/_/g, " ")}</Badge>{n.delivered?.slack !== undefined && <Badge tone={n.delivered.slack ? "green" : "red"}>Slack {n.delivered.slack ? "sent" : "failed"}</Badge>}</div>
              </li>))}</ul>)}
        </Card>
        <div className="space-y-4">
          <Card>
            <CardHeader title="New rule" />
            <form className="space-y-2 p-4" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
              <Field label="Condition"><Select value={f.metric} onChange={(e) => setF({ ...f, metric: e.target.value })}>{(metrics.data ?? []).map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}</Select></Field>
              {needsThreshold && <Field label={f.metric === "rating_below" ? "Rating (0–5)" : "N"}><Input type="number" step="any" value={f.threshold} onChange={(e) => setF({ ...f, threshold: e.target.value })} /></Field>}
              {f.metric !== "keyword_move" && <Field label="App"><Select value={f.app_id} onChange={(e) => setF({ ...f, app_id: e.target.value })}><option value="">All tracked apps</option>{(tracked.data ?? []).map((a: any) => <option key={a.id} value={a.id}>{a.name}</option>)}</Select></Field>}
              <Field label="Name (optional)"><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
              <Button variant="primary" disabled={create.isPending}>Create rule</Button>
              {create.error && <ErrorState error={create.error} />}
            </form>
          </Card>
          <Card>
            <CardHeader title="Rules" />
            {!rules.data?.length ? <p className="p-4 text-xs text-muted">No rules yet.</p> : <ul className="divide-y divide-[var(--border)] text-xs">{rules.data.map((r) => (
              <li key={r.id} className="flex items-center justify-between gap-2 px-4 py-2">
                <span><b>{r.name}</b><br /><span className="text-muted">{r.metric_label}{r.threshold ? ` · N=${r.threshold}` : ""} · {r.app_name ?? "all tracked"}</span></span>
                <span className="flex gap-1"><input type="checkbox" aria-label="Active" checked={r.active} onChange={(e) => toggle.mutate({ id: r.id, active: e.target.checked })} /><Button size="sm" variant="ghost" onClick={() => remove.mutate(r.id)}>Delete</Button></span>
              </li>))}</ul>}
          </Card>
          <Card>
            <CardHeader title="Slack delivery (optional)" subtitle={settings.data?.slack_configured ? `Configured: ${settings.data.slack_hint}` : "Not configured. In-app notifications always work."} />
            {isAdmin ? <form className="space-y-2 p-4" onSubmit={(e) => { e.preventDefault(); saveHook.mutate(hook); }}>
              <Field label="Slack incoming webhook URL"><Input value={hook} onChange={(e) => setHook(e.target.value)} placeholder="https://hooks.slack.com/services/…" /></Field>
              <div className="flex gap-2"><Button size="sm" variant="primary">Save</Button>{settings.data?.slack_configured && <Button size="sm" type="button" variant="ghost" onClick={() => saveHook.mutate("")}>Remove</Button>}</div>
              {saveHook.error && <ErrorState error={saveHook.error} />}
            </form> : <p className="p-4 text-xs text-muted">Admins can configure Slack.</p>}
          </Card>
        </div>
      </div>
      <Notice>Email delivery needs an SMTP server, which isn't configured. Alerts use observed public data only (versions, ranks, ratings, install brackets, keyword positions).</Notice>
    </div>
  );
}
