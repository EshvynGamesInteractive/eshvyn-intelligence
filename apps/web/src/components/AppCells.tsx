import { Link } from "react-router-dom";
import { ArrowDown, ArrowUp, Sparkles } from "lucide-react";
import type { AppRow, Metric } from "@/lib/api";
import { fmtCompact, fmtInt } from "@/lib/utils";
import { AppIcon, Badge, SourceTag, Tip } from "@/components/ui";

export function AppCell({ a, size = 32 }: { a: AppRow; size?: number }) {
  return (
    <div className="flex min-w-0 items-center gap-2.5">
      <AppIcon src={a.icon_url} name={a.name} size={size} />
      <div className="min-w-0">
        <Link to={`/apps/${a.id}`} className="block max-w-[260px] truncate font-medium hover:text-brand-700 hover:underline">{a.name}</Link>
        <span className="text-[10px] text-muted">{a.store === "google_play" ? "Google Play" : "App Store"}</span>
        {a.publisher ? (
          <Link to={`/publishers/${a.publisher.id}`} className="block max-w-[260px] truncate text-xs text-muted hover:underline">{a.publisher.name}</Link>
        ) : <span className="text-xs text-muted">—</span>}
      </div>
    </div>
  );
}

export function RankDelta({ change, isNew }: { change?: number | null; isNew?: boolean }) {
  if (isNew) return <Badge tone="violet"><Sparkles size={10} />New</Badge>;
  if (change === null || change === undefined) return <span className="text-xs text-muted">—</span>;
  if (change === 0) return <span className="text-xs text-muted">=</span>;
  return change > 0
    ? <span className="inline-flex items-center text-xs font-medium text-emerald-600"><ArrowUp size={12} />{change}</span>
    : <span className="inline-flex items-center text-xs font-medium text-red-600"><ArrowDown size={12} />{-change}</span>;
}

/** Store rating. `tag` adds the per-number Observed source tag (used in tracked-app tables). */
export function Stars({ v, tag = false }: { v: number | null; tag?: boolean }) {
  if (v === null || v === undefined || v <= 0) return <span className="text-muted" title="No public rating yet">—{tag && <SourceTag p="unavailable" />}</span>;
  return <span className="whitespace-nowrap tabular-nums"><span className="text-accent-500">★</span> {v.toFixed(2)}{tag && <SourceTag p="observed" />}</span>;
}

/** Observed integer (ratings count etc.) with source tag; null stays visibly unknown, never 0. */
export function ObservedInt({ v, reason = "Not collected yet" }: { v: number | null | undefined; reason?: string }) {
  if (v === null || v === undefined) return <span className="text-muted" title={reason}>—<SourceTag p="unavailable" /></span>;
  return <span className="whitespace-nowrap tabular-nums">{fmtInt(v)}<SourceTag p="observed" /></span>;
}

/** Estimated downloads: "~1.2M" with an Est. badge; tooltip shows range, confidence, model, basis. */
export function DownloadsCell({ m, compact = true }: { m?: Metric; compact?: boolean }) {
  if (!m || m.value === null || m.value === undefined)
    return (
      <Tip content={m?.reason ?? "Insufficient data"}>
        <span className="text-xs italic text-muted">{m?.reason?.includes("Google Play") ? "Not public" : m?.reason?.includes("7+") ? "Collecting history" : "No estimate"}<SourceTag p="unavailable" /></span>
      </Tip>
    );
  const f = compact ? fmtCompact : fmtInt;
  return (
    <Tip content={<div className="space-y-0.5">
      <div><b>Estimated</b> · range {fmtCompact(m.lower)} – {fmtCompact(m.upper)}</div>
      <div>Confidence {Math.round((m.confidence ?? 0) * 100)}% · {m.country?.toUpperCase()} App Store · {m.validation_status}</div>
      <div className="opacity-80">Model {m.model_version}: based on real Apple rating counts ÷ typical 1–5% rating rate</div>
    </div>}>
      <span className="inline-flex items-center gap-1 whitespace-nowrap text-xs tabular-nums">
        ~{f(m.value)}<span className="rounded bg-sky-100 px-1 text-[9px] font-semibold text-sky-800 dark:bg-sky-500/15 dark:text-sky-300">EST</span>
      </span>
    </Tip>
  );
}


export function PlayInstallsCell({ m }: { m?: Metric }) {
  return <Tip content="Observed Google Play worldwide lifetime install lower bound. Not exact or country downloads.">
    <span className="whitespace-nowrap text-xs tabular-nums">{m?.value != null ? <>{m.display || `${fmtInt(m.value)}+`}<SourceTag p="observed" /></> : <span className="italic text-muted">Refresh details<SourceTag p="unavailable" /></span>}</span>
  </Tip>;
}
