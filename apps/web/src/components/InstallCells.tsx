import { fmtCompact } from "@/lib/utils";
import { SourceTag, Tip } from "@/components/ui";

/** "day / 7d / 30d" installs from the Google Play public counter; partial windows marked with "…". */
export function InstallWindows({ m, store }: { m: any; store: string }) {
  if (store !== "google_play") return <span className="text-xs text-muted">n/a (App Store hides installs)<SourceTag p="unavailable" /></span>;
  if (!m) return <span className="text-xs text-muted">Refresh to start<SourceTag p="unavailable" /></span>;
  const w = (x: any) => x && x.value !== null && x.value !== undefined ? `${fmtCompact(x.value)}${x.complete === false ? "…" : ""}` : "—";
  return <Tip content={<>Observed Google Play install counter (worldwide). Day = last change; 7d/30d use the closest snapshots. “…” = window not fully covered yet. {m.last_7d?.reason ?? ""}</>}>
    <span className="whitespace-nowrap text-xs tabular-nums">{w(m.last_day)} / {w(m.last_7d)} / {w(m.last_30d)}<SourceTag p={[m.last_day, m.last_7d, m.last_30d].some((x: any) => x && x.value !== null && x.value !== undefined) ? "observed" : "unavailable"} /></span></Tip>;
}
