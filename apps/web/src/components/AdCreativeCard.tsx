import { useState } from "react";
import { Badge, Card } from "@/components/ui";

export type AdCreative = {
  id: number; title: string; advertiser: string; network: string; format: string; source_url: string; media_url: string;
  country: string; first_seen: string; last_seen: string; messaging: string; cta: string; publisher?: string; campaign?: string;
  placement?: string; variation_group?: string; provenance?: string; bookmarked: boolean;
  video_id?: string; video_url?: string; reach?: number | string; reach_label?: string; thumbnail?: string; promoted_app?: string; store_url?: string; days_shown?: number; preview_at?: string;
};

/** Days the ad has been shown: Google's own count when available, else the observed first→last span. */
export function daysRunning(c: AdCreative): number | null {
  if (c.days_shown) return c.days_shown;
  const span = Math.round((Date.parse(c.last_seen) - Date.parse(c.first_seen)) / 86400000) + 1;
  return Number.isFinite(span) && span > 0 ? span : null;
}

const isImage = (u?: string) => !!u && /^https:\/\/(tpc\.googlesyndication\.com|encrypted-tbn\d\.gstatic\.com|i\.ytimg\.com)\//.test(u);

export function AdMedia({ c, className = "" }: { c: AdCreative; className?: string }) {
  const [playing, setPlaying] = useState(false);
  const [broken, setBroken] = useState(false);
  const thumb = c.thumbnail || (isImage(c.media_url) ? c.media_url : "");
  const box = `relative aspect-video w-full overflow-hidden rounded-lg bg-gray-100 dark:bg-white/5 ${className}`;
  // TikTok library videos: signed mp4 links that expire, so a broken link falls back to the placeholder.
  if (c.video_url && !c.video_id && !broken)
    return <div className={box}><video className="absolute inset-0 h-full w-full bg-black object-contain" src={c.video_url} poster={c.thumbnail || undefined}
      controls preload="none" playsInline onError={() => setBroken(true)} aria-label={`${c.advertiser} ad video`} /></div>;
  if (c.video_id && playing)
    return <div className={box}><iframe className="absolute inset-0 h-full w-full" src={`https://www.youtube-nocookie.com/embed/${c.video_id}?autoplay=1&rel=0`}
      title={`${c.promoted_app || c.advertiser} ad video`} allow="autoplay; encrypted-media; picture-in-picture" allowFullScreen /></div>;
  if (thumb && !broken)
    return <div className={box}>
      <img src={thumb} alt={`${c.promoted_app || c.advertiser} ${c.format} ad`} loading="lazy" referrerPolicy="no-referrer"
        className={`h-full w-full ${c.video_id ? "object-cover" : "object-contain"}`} onError={() => setBroken(true)} />
      {c.video_id && <button type="button" onClick={() => setPlaying(true)} aria-label="Play ad video"
        className="absolute inset-0 flex items-center justify-center bg-black/10 transition hover:bg-black/25">
        <span className="flex h-12 w-12 items-center justify-center rounded-full bg-black/70 text-xl text-white shadow">▶</span>
      </button>}
    </div>;
  return <div className={`${box} flex flex-col items-center justify-center gap-1 text-muted`}>
    <span className="text-2xl">{c.format === "video" ? "🎬" : c.format === "image" ? "🖼️" : c.format === "text" ? "📝" : "📣"}</span>
    <span className="text-xs">{c.preview_at || c.provenance !== "observed" ? "No preview available" : "Preview loads with the next daily run"}</span>
  </div>;
}

export function AdCreativeCard({ c, children, compact = false }: { c: AdCreative; children?: React.ReactNode; compact?: boolean }) {
  const days = daysRunning(c);
  const name = c.promoted_app || c.title;
  return <Card className="flex flex-col overflow-hidden">
    <div className="p-3 pb-0"><AdMedia c={c} /></div>
    <div className="flex flex-1 flex-col gap-2 p-4">
      <div>
        <h3 className="font-semibold leading-tight line-clamp-1" title={name}>{name}</h3>
        <p className="text-sm text-muted line-clamp-1">{c.advertiser}{c.network ? ` · ${c.network}` : ""}</p>
      </div>
      <div className="flex flex-wrap gap-1.5">
        <Badge tone="blue">{c.format}</Badge>
        {c.country && <Badge>{c.country}</Badge>}
        {days != null && <Badge tone={days >= 90 ? "green" : days <= 7 ? "violet" : "gray"}
          title={c.days_shown ? "Days Google has shown this ad" : "Observed first → last seen span"}>{days >= 90 ? "🔥 " : ""}{days.toLocaleString()} days running</Badge>}
        {c.cta && <Badge tone="amber">{c.cta}</Badge>}
        {c.bookmarked && <Badge tone="teal">★ Saved</Badge>}
      </div>
      {!compact && c.messaging && <p className="text-sm whitespace-pre-wrap break-words line-clamp-3">{c.messaging}</p>}
      <p className="text-xs text-muted">First seen {c.first_seen} · Last seen {c.last_seen}</p>
      <div className="flex flex-wrap gap-3 text-sm">
        <a className="text-blue-700 underline dark:text-sky-300" target="_blank" rel="noopener noreferrer" href={c.source_url}>View ad source ↗</a>
        {c.store_url && <a className="text-blue-700 underline dark:text-sky-300" target="_blank" rel="noopener noreferrer" href={c.store_url}>Store page ↗</a>}
      </div>
      {children && <div className="mt-auto pt-1">{children}</div>}
    </div>
  </Card>;
}

/** Simple horizontal bar list: name, count, share bar. */
export function BarList({ rows, onPick, empty = "No data yet" }: { rows: { name: string; value: number }[]; onPick?: (name: string) => void; empty?: string }) {
  const max = Math.max(1, ...rows.map(r => r.value));
  if (!rows.length) return <p className="text-sm text-muted">{empty}</p>;
  return <ul className="space-y-2">{rows.map(r => <li key={r.name}>
    <button type="button" disabled={!onPick} onClick={() => onPick?.(r.name)} className="w-full text-left disabled:cursor-default">
      <div className="flex justify-between gap-2 text-sm"><span className="truncate">{r.name}</span><span className="tabular-nums text-muted">{r.value.toLocaleString()}</span></div>
      <div className="mt-1 h-2 rounded bg-gray-100 dark:bg-white/10"><div className="h-2 rounded bg-brand-500" style={{ width: `${(r.value / max) * 100}%` }} /></div>
    </button>
  </li>)}</ul>;
}
