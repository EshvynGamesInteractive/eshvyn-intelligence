import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, Star, Swords, X } from "lucide-react";
import { del, post } from "@/lib/api";
import { Button } from "@/components/ui";

/** Add an app to My Applications or Tracked Competitors (org-scoped), or untrack it. */
export function TrackButtons({ appId, kind, size = "sm" }: { appId: number; kind: string | null | undefined; size?: "sm" | "md" }) {
  const qc = useQueryClient();
  const done = () => {
    qc.invalidateQueries({ queryKey: ["app", String(appId)] });
    qc.invalidateQueries({ queryKey: ["my-apps"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  };
  const track = useMutation({ mutationFn: (k: string) => post(`/my-apps/${appId}`, { kind: k }), onSuccess: done });
  const untrack = useMutation({ mutationFn: () => del(`/my-apps/${appId}`), onSuccess: done });
  const busy = track.isPending || untrack.isPending;
  return (
    <div className="flex flex-wrap items-center gap-1">
      <Button size={size} variant={kind === "own" ? "primary" : "secondary"} disabled={busy || kind === "own"} onClick={() => track.mutate("own")}>
        {kind === "own" ? <Check size={14} /> : <Star size={14} />}{kind === "own" ? "My app" : "Add as my app"}
      </Button>
      <Button size={size} variant={kind === "competitor" ? "primary" : "secondary"} disabled={busy || kind === "competitor"} onClick={() => track.mutate("competitor")}>
        {kind === "competitor" ? <Check size={14} /> : <Swords size={14} />}{kind === "competitor" ? "Competitor" : "Track competitor"}
      </Button>
      {kind && <Button size={size} variant="ghost" disabled={busy} onClick={() => untrack.mutate()}><X size={14} />Untrack</Button>}
      {(track.error || untrack.error) && <span className="text-xs text-red-600">{String((track.error || untrack.error as any)?.message)}</span>}
    </div>
  );
}
