import { useQuery } from "@tanstack/react-query";
import { Printer } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtInt } from "@/lib/utils";
import { Button, InfoTip, PageHeader, Skeleton } from "@/components/ui";
import { helpFor } from "@/lib/help";

/** Printable competitor report (browser "Print → Save as PDF"). Observed data + imported actuals, sources labelled. */
export function Report() {
  const { user } = useAuth();
  const dash = useQuery({ queryKey: ["dashboard"], queryFn: () => api("/dashboard") });
  const market = useQuery({ queryKey: ["market", "google_play", "pk", "free"], queryFn: () => api("/market/overview", { params: { store: "google_play", country: "pk", chart: "free" } }) });
  const launches = useQuery({ queryKey: ["competitor-launches"], queryFn: () => api("/competitor-launches", { params: { days: 365 } }) });
  const kws = useQuery({ queryKey: ["tracked-keywords"], queryFn: () => api("/aso/keywords") });
  if (!dash.data) return <Skeleton className="h-64" />;
  const m = market.data?.data;
  return (
    <div className="print-report mx-auto max-w-4xl space-y-5 bg-white p-6 text-[13px] text-gray-900 print:max-w-none print:p-0 print:shadow-none">
      <div className="print:hidden"><PageHeader title="Competitor report" subtitle="Use Print to save as PDF" actions={<Button variant="primary" onClick={() => window.print()}><Printer size={14} />Print / Save PDF</Button>} /></div>
      <header className="border-b pb-3">
        <h1 className="text-2xl font-semibold">{user?.org_name} · Market & competitor report</h1>
        <p className="text-gray-600">Generated {fmtDate(new Date().toISOString())} by Eshvyn Intelligence. Sources: public store listings and charts (observed), your imported downloads (first-party). No values are estimated in this report except where marked EST. Column tags: OBS = observed public store data, 1P = your imported first-party data; “—” = not available (never zero).</p>
      </header>
      <section>
        <h2 className="mb-2 flex items-center gap-1.5 text-lg font-semibold">Tracked apps<InfoTip className="print:hidden" text={helpFor("Tracked apps")} /></h2>
        <table className="w-full border-collapse text-xs"><thead><tr className="border-b text-left"><th className="py-1">App</th><th>Tracked as</th><th>Store</th><th>Rating (OBS)</th><th>Ratings (OBS)</th><th>+7d (OBS)</th><th>Installs, Play floor (OBS)</th><th>Best chart rank (OBS)</th><th>Actual downloads 30d (1P)</th></tr></thead>
          <tbody>{dash.data.apps.map((a: any) => { const act = a.actual_downloads_30d?.find((x: any) => x.value !== null); return (
            <tr key={a.id} className="border-b"><td className="py-1 font-medium">{a.name}</td><td>{a.tracked_kind === "own" ? "My app" : "Competitor"}</td><td>{a.store === "ios" ? "App Store" : "Google Play"}</td>
              <td>{a.rating?.toFixed(2) ?? "—"}</td><td className="num">{a.rating_count === null || a.rating_count === undefined ? "—" : fmtInt(a.rating_count)}</td><td>{a.observed.ratings_delta_7d === null ? "—" : `+${fmtInt(a.observed.ratings_delta_7d)}`}</td>
              <td className="num">{a.observed.install_bracket || "—"}</td><td>{a.observed.best_rank ? `#${a.observed.best_rank.rank} ${a.observed.best_rank.country.toUpperCase()}` : "—"}</td>
              <td>{act ? `${fmtInt(act.value)} (imported)` : "—"}</td></tr>); })}</tbody></table>
      </section>
      {m && <section>
        <h2 className="mb-1 flex items-center gap-1.5 text-lg font-semibold">Pakistan Google Play Top Free games<InfoTip className="print:hidden" text={helpFor("Pakistan Google Play Top Free games")} /></h2>
        <p>Top-5 publisher concentration {Math.round(m.concentration_top5_publishers * 100)}% · {m.released_last_12_months} of {m.chart_size} games released in the last 12 months.</p>
        <p className="mt-1">Genre share of positions: {m.genre_share.slice(0, 8).map((g: any) => `${g.name} ${Math.round(g.share * 100)}%`).join(", ")}.</p>
      </section>}
      <section>
        <h2 className="mb-1 flex items-center gap-1.5 text-lg font-semibold">Tracked keywords<InfoTip className="print:hidden" text={helpFor("Tracked keywords")} /></h2>
        {kws.data?.data.length ? <ul className="list-disc pl-5">{kws.data.data.map((k: any) => <li key={k.id}>“{k.term}” ({k.store === "google_play" ? "Play" : "iOS"} {k.country.toUpperCase()}): my best {k.my_best_position ? `#${k.my_best_position}` : "not in top results"}{k.competitor_best_position ? `; best competitor #${k.competitor_best_position} (${k.competitor_best_app})` : ""}</li>)}</ul> : <p className="text-gray-600">No tracked keywords.</p>}
      </section>
      <section>
        <h2 className="mb-1 flex items-center gap-1.5 text-lg font-semibold">Competitor launches (12 months)<InfoTip className="print:hidden" text={helpFor("Competitor launches (12 months)")} /></h2>
        {launches.data?.data.length ? <ul className="list-disc pl-5">{launches.data.data.slice(0, 20).map((a: any) => <li key={a.id}>{fmtDate(a.release_date)}: {a.name} ({a.publisher?.name}, {a.primary_genre})</li>)}</ul> : <p className="text-gray-600">None observed.</p>}
      </section>
      <section>
        <h2 className="mb-1 flex items-center gap-1.5 text-lg font-semibold">Recent changes<InfoTip className="print:hidden" text={helpFor("Recent changes")} /></h2>
        {dash.data.changes.length ? <ul className="list-disc pl-5">{dash.data.changes.slice(0, 20).map((c: any, i: number) => <li key={i}>{fmtDate(c.date)}: {c.app} {c.text}</li>)}</ul> : <p className="text-gray-600">No changes observed yet.</p>}
      </section>
      <footer className="border-t pt-2 text-[11px] text-gray-500">Competitor downloads, revenue and usage are not public and are not included. Install brackets are Google Play's public worldwide lifetime lower bounds.</footer>
    </div>
  );
}
