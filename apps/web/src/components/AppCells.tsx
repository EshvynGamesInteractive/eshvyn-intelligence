import { Link } from "react-router-dom";
import { ArrowDown, ArrowUp, Sparkles } from "lucide-react";
import type { AppRow } from "@/lib/api";
import { AppIcon, Badge } from "@/components/ui";

export function AppCell({ a, size = 32 }: { a: AppRow; size?: number }) {
  return (
    <div className="flex min-w-0 items-center gap-2.5">
      <AppIcon src={a.icon_url} name={a.name} size={size} />
      <div className="min-w-0">
        <Link to={`/apps/${a.id}`} className="block max-w-[260px] truncate font-medium hover:text-brand-700 hover:underline">{a.name}</Link>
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

export function Stars({ v }: { v: number | null }) {
  if (v === null || v === undefined) return <span className="text-muted">—</span>;
  return <span className="tabular-nums"><span className="text-accent-500">★</span> {v.toFixed(2)}</span>;
}
