import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, DownloadCloud, Loader2 } from "lucide-react";
import { api, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Tip } from "@/components/ui";

/**
 * "Fetch data": runs the full refresh on the server
 * (Google Play + Apple charts -> app details & rating counts for US + PK -> download estimates) and shows live progress.
 */
export function FetchDataButton() {
  const qc = useQueryClient();
  const { user } = useAuth();
  const [justFinished, setJustFinished] = useState(false);
  const [error, setError] = useState("");
  const wasRunning = useRef(false);
  const { data: st } = useQuery({
    queryKey: ["collect-status"],
    queryFn: () => api("/collect/status"),
    refetchInterval: (q) => (q.state.data?.running ? 2500 : 30000),
  });
  const running = !!st?.running;

  useEffect(() => {
    if (wasRunning.current && !running) {
      qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "collect-status" && q.queryKey[0] !== "me" });
      setJustFinished(!st?.last_error);
      if (st?.last_error) setError(st.last_error);
      wasRunning.current = false;
      const t = setTimeout(() => setJustFinished(false), 6000);
      return () => clearTimeout(t);
    }
    wasRunning.current = running;
  }, [running, qc]);

  if (!user || user.role === "viewer") return null;

  const start = async () => {
    setError("");
    try {
      await post("/collect/refresh");
      wasRunning.current = true;
      qc.invalidateQueries({ queryKey: ["collect-status"] });
    } catch (e: any) {
      setError(e.message);
    }
  };

  const label = running ? (st?.step || "Fetching…") : justFinished ? "Data updated" : "Fetch data";
  return (
    <Tip content={running ? "Collecting live data from Google Play and Apple. You can keep working." :
      <div>Fetch Google Play charts and listings, Apple charts, app details and ratings (US + PK) and recompute download estimates.<br />
        Last run: {st?.last_run_finished?.replace("T", " ") ?? "never"}{st?.last_error ? ` · error: ${st.last_error}` : ""}<br />
        Takes several minutes; requests are rate-limited.</div>}>
      <button onClick={running ? undefined : start} disabled={running}
        className={`flex h-9 items-center gap-1.5 rounded-lg px-3 text-sm font-medium transition-colors cursor-pointer disabled:cursor-progress
          ${running ? "bg-brand-50 text-brand-900 dark:bg-brand-500/15 dark:text-brand-100" :
            justFinished ? "bg-emerald-600 text-white" : "bg-brand-700 text-white hover:bg-brand-600"}`}
        aria-live="polite">
        {running ? <Loader2 size={15} className="animate-spin" /> : justFinished ? <CheckCircle2 size={15} /> : <DownloadCloud size={15} />}
        <span className="max-w-[260px] truncate">{error || label}</span>
      </button>
    </Tip>
  );
}
