import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, ExternalLink } from "lucide-react";
import { api } from "@/lib/api";
import { flag, fmtCompact, fmtDate, fmtDateTime, fmtInt } from "@/lib/utils";
import { Badge, Button, Card, CardHeader, ErrorState, Input, ProvenanceBadge, Select, Skeleton } from "@/components/ui";

const pct = (v?: number | null, digits = 1) => (v === null || v === undefined ? "—" : v > 0 && v < 0.001 ? "<0.1%" : `${(v * 100).toFixed(digits)}%`);
const daysAgo = (iso?: string | null) => {
  if (!iso) return "—";
  const d = Math.round((Date.now() - new Date(iso).getTime()) / 86400000);
  return d <= 0 ? "today" : d === 1 ? "1 day ago" : d < 60 ? `${d} days ago` : d < 730 ? `${Math.round(d / 30)} months ago` : `${Math.floor(d / 365)} years ago`;
};
const regionName = (cc: string) => { try { return new Intl.DisplayNames(["en"], { type: "region" }).of(cc) ?? cc; } catch { return cc; } };
const STOREFRONTS = ["us", "pk", "gb", "in", "de", "jp", "br", "id", "tr", "sa", "ae", "kr", "fr", "ru", "mx"];

function Row({ k, children }: { k: string; children: React.ReactNode }) {
  return <div className="contents"><dt className="text-muted">{k}</dt><dd className="min-w-0 break-words font-medium">{children || "—"}</dd></div>;
}
const Ext = ({ href, children }: { href: string; children: React.ReactNode }) =>
  href ? <a href={href} target="_blank" rel="noreferrer" className="text-brand-700 hover:underline">{children}</a> : <>—</>;

export function StoreDetailsPanel({ app }: { app: any }) {
  const play = app.store === "google_play";
  const [open, setOpen] = useState(true);
  const [cc, setCc] = useState<string>((app.metadata_country || "us").toLowerCase());
  const q = useQuery({ queryKey: ["store-details", app.id, cc], queryFn: () => api(`/apps/${app.id}/store-details`, { params: { country: cc } }), staleTime: 30 * 60_000, retry: 1 });
  const d = q.data;
  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-app pt-3">
        <button className="flex items-center gap-1 text-sm font-medium text-brand-700" onClick={() => setOpen(!open)}>
          {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}{open ? "Hide store details" : "Show store details"}
        </button>
        <div className="flex items-center gap-2 text-xs text-muted">
          Storefront
          <Select className="h-7 text-xs" value={cc} onChange={(e) => setCc(e.target.value)}>
            {[...new Set([cc, ...STOREFRONTS])].map((c) => <option key={c} value={c}>{flag(c)} {c.toUpperCase()}</option>)}
          </Select>
          {d?.fetched_at && <span>· fetched {fmtDateTime(d.fetched_at)}</span>}
          <ProvenanceBadge p="observed" />
        </div>
      </div>
      {open && (q.isLoading ? <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-64" />)}</div>
        : q.error ? <ErrorState error={q.error} onRetry={q.refetch} />
        : !d?.available ? <Card className="p-4 text-sm"><Badge tone="amber">Not listed</Badge> <span className="ml-2">{d?.reason}</span></Card>
        : <>
          {play && d.aso_card && <AsoQuickCard d={d} />}
          <SummaryRow d={d} play={play} />
          <div className="grid items-start gap-3 md:grid-cols-2 xl:grid-cols-4">
            <div className="space-y-3"><AvailabilityCard d={d} app={app} play={play} /></div>
            <div className="space-y-3"><RatingCard d={d} play={play} /><CompatCard d={d} play={play} /></div>
            <div className="space-y-3"><MonetizationCard d={d} play={play} /><ExternalTools app={app} play={play} /></div>
            <div className="space-y-3"><DeveloperCard d={d} play={play} /><PrivacyCard d={d} play={play} /></div>
          </div>
          <p className="text-[11px] text-muted">{d.source}. Computed live from public store data{d.filled_fields?.length ? ` · filled missing fields: ${d.filled_fields.join(", ")}` : ""}.</p>
        </>)}
    </section>
  );
}

const AGE_TONE: Record<string, { edge: string; wash: string; ink: string }> = {
  NEW: { edge: "#0A6B49", wash: "rgba(14,122,86,.10)", ink: "#0E7A56" },
  MID: { edge: "#8A5A00", wash: "rgba(184,134,11,.10)", ink: "#B8860B" },
  OLD: { edge: "#C9405F", wash: "rgba(201,64,95,.10)", ink: "#B02A26" },
};

/** Compact "dev card" reproducing the Play Store ASO Tweak extension: age, installs, P.day Est, monetization, account. */
function AsoQuickCard({ d }: { d: any }) {
  const c = d.aso_card;
  const tone = AGE_TONE[c.age_tag] ?? { edge: "#9c8bb0", wash: "transparent", ink: "inherit" };
  const yn = (v: any) => (v === true ? "Yes" : v === false ? "No" : "N/A");
  const Pair = ({ k, v, color, title }: { k?: string; v: React.ReactNode; color?: string; title?: string }) =>
    <span className="whitespace-nowrap" title={title}>{k && <span className="text-muted">{k} : </span>}<b className="font-semibold" style={color ? { color } : undefined}>{v}</b></span>;
  const Sep = () => <span className="text-muted">|</span>;
  const updDays = d.updated ? Math.floor((Date.now() - new Date(d.updated).getTime()) / 86400000) : null;
  return (
    <Card className="relative overflow-hidden p-4 text-sm" style={{ borderLeft: `4px solid ${tone.edge}`, background: tone.wash }}>
      {c.age_tag && <span className="absolute right-0 top-0 rounded-bl-md px-2 py-0.5 text-[11px] font-bold" style={{ background: tone.edge, color: "#fff" }}>{c.age_tag}</span>}
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <Pair k="Release" v={d.released ? daysAgo(d.released) : "N/A"} color={tone.ink} title={d.released ? `First published ${d.released}` : "Release date not available"} /><Sep />
        <Pair k="Update" v={daysAgo(d.updated)} color={updDays != null && updDays <= 30 ? "#0E7A56" : updDays != null && updDays <= 365 ? "#B8860B" : "#B02A26"} title={d.updated ?? ""} />
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
        <Pair k="Installs" v={d.installs?.exact != null ? fmtCompact(d.installs.exact) : "N/A"} title={d.installs?.exact != null ? fmtInt(d.installs.exact) : ""} /><Sep />
        <Pair k="P.day Est" v={c.per_day_text} title={c.per_day_est != null ? `${fmtInt(Math.round(c.per_day_est))} installs/day estimated · ${c.formula} (rough heuristic, not observed)` : c.per_day_reason} />
        {c.age_days != null && <span className="text-[11px] text-muted">({c.age_days} days live)</span>}
      </div>
      <div className="my-2 border-t border-app" />
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <Pair v={[d.category?.primary_id?.startsWith("GAME_") ? "Game" : "App", d.category?.primary].filter(Boolean).join(" / ")} /><Sep />
        <Pair k="Ads" v={yn(d.monetization?.contains_ads)} /><Sep />
        <Pair k="IAP" v={yn(d.monetization?.has_iap)} title={d.monetization?.iap_range || ""} /><Sep />
        <Pair k="Perms" v={c.permission_count ?? "N/A"} title={c.permission_count != null ? `${c.permission_count} permissions in ${d.privacy?.permission_groups?.length ?? 0} groups` : ""} />
      </div>
      <div className="my-2 border-t border-app" />
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <Pair k="Account" v={c.account_type} title={d.developer?.phone ? `DSA trader phone ${d.developer.phone}` : ""} /><Sep />
        <Pair k="Country" v={d.developer?.country ? <>{flag(d.developer.country)} {regionName(d.developer.country)}</> : "N/A"} />
      </div>
    </Card>
  );
}

function SummaryRow({ d, play }: { d: any; play: boolean }) {
  return (
    <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
      <Card className="p-4">
        <div className="text-xs text-muted">Category & chart</div>
        <div className="mt-1 text-lg font-semibold">{d.category?.primary || "—"}</div>
        <div className="mt-1 flex flex-wrap gap-1">{(d.category?.tags ?? []).slice(0, 5).map((t: string) => <Badge key={t}>{t}</Badge>)}
          {(d.category?.tags?.length ?? 0) > 5 && <Badge tone="blue">+{d.category.tags.length - 5}</Badge>}</div>
        <div className="mt-2 text-xs">{d.chart ? <><b>{d.chart.rank}</b> <span className="capitalize">{d.chart.label}</span> · {flag(d.country)}</> : <span className="text-muted">Not on a store chart badge · {flag(d.country)} {d.country.toUpperCase()}</span>}</div>
      </Card>
      <Card className="p-4">
        <div className="text-xs text-muted">{play ? "Installs (exact public counter)" : "Ratings in this storefront"}</div>
        <div className="mt-1 text-lg font-semibold">{play ? fmtCompact(d.installs?.exact) : fmtCompact(d.rating?.ratings_in_country)}</div>
        <div className="text-xs text-muted tabular-nums">{play ? `${fmtInt(d.installs?.exact)} · bracket ${d.installs?.text || "—"}` : fmtInt(d.rating?.ratings_in_country)}</div>
      </Card>
      <Card className="p-4">
        <div className="text-xs text-muted">Listed in the {d.country.toUpperCase()} store for</div>
        {d.released ? <><div className="mt-1 text-lg font-semibold">{daysAgo(d.released).replace(" ago", "")}</div>
          <div className="text-xs text-muted">{fmtDate(d.released)}</div></>
          : <div className="mt-1 text-xs text-muted">The store doesn't publish a release date for this app.</div>}
      </Card>
      <Card className="p-4">
        <div className="text-xs text-muted">Last update</div>
        <div className="mt-1 text-lg font-semibold">{daysAgo(d.updated)}</div>
        <div className="text-xs text-muted">{fmtDate(d.updated)}{(d.compat?.version) ? ` · v${d.compat.version}` : d.versions?.[0]?.version ? ` · v${d.versions[0].version}` : ""}</div>
      </Card>
    </div>
  );
}

function AvailabilityCard({ d, app, play }: { d: any; app: any; play: boolean }) {
  const [filter, setFilter] = useState("");
  const [showUnlisted, setShowUnlisted] = useState(false);
  const [openRegion, setOpenRegion] = useState<string | null>(null);
  const ios = useQuery({ queryKey: ["ios-availability", app.id], queryFn: () => api(`/apps/${app.id}/store-details/availability`), enabled: false, staleTime: Infinity });
  const av = play ? d.availability : ios.data;
  const names: Record<string, string> = av?.names ?? {};
  const nameOf = (c: string) => names[c] || regionName(c);
  const f = filter.trim().toLowerCase();
  const match = (c: string) => !f || c.toLowerCase() === f || nameOf(c).toLowerCase().includes(f);
  const unlistedTotal = useMemo(() => (av?.regions ?? []).reduce((s: number, r: any) => s + r.unlisted.length, 0), [av]);
  return (
    <Card>
      <CardHeader title="Availability" />
      <div className="space-y-3 p-4 text-xs">
        <div className="flex flex-wrap items-center gap-2">Storefront: {flag(d.country)} <Badge tone="green">✓ Listed in the {d.country.toUpperCase()} store</Badge></div>
        {!play && (d.languages?.length > 0) && <div className="flex flex-wrap gap-1"><span className="text-muted">Languages ({d.languages.length}):</span>{d.languages.slice(0, 12).map((l: string) => <Badge key={l}>{l}</Badge>)}</div>}
        {!av ? (
          play ? <p className="text-muted">Google Play did not return a country list.</p>
            : <Button size="sm" onClick={() => ios.refetch()} disabled={ios.isFetching}>{ios.isFetching ? "Checking ~175 storefronts…" : "Check availability in all storefronts"}</Button>
        ) : <>
          <div><span className="text-2xl font-semibold">{av.listed_count}</span>{av.total ? <span className="text-muted"> / {av.total} countries and regions</span> : " countries and regions"}</div>
          <Input className="h-8 text-xs" placeholder="Filter by name or code" value={filter} onChange={(e) => setFilter(e.target.value)} />
          <ul className="space-y-1">
            {av.regions.map((r: any) => {
              const all = r.listed.length + r.unlisted.length;
              const listed = r.listed.filter(match);
              const unlisted = showUnlisted ? r.unlisted.filter(match) : [];
              if (f && !listed.length && !unlisted.length) return null;
              const expanded = openRegion === r.region || !!f;
              return <li key={r.region}>
                <button className="flex w-full items-center gap-2" onClick={() => setOpenRegion(openRegion === r.region ? null : r.region)}>
                  {expanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}<span className="w-28 text-left">{r.region}</span>
                  <span className="h-1.5 flex-1 rounded bg-gray-200 dark:bg-white/10"><span className="block h-1.5 rounded bg-brand-600" style={{ width: `${all ? (r.listed.length / all) * 100 : 0}%` }} /></span>
                  <span className="w-12 text-right tabular-nums">{r.listed.length}/{all}</span>
                </button>
                {expanded && <div className="ml-5 mt-1 flex flex-wrap gap-1">
                  {listed.map((c: string) => <Badge key={c} tone="green" title={nameOf(c)}>{flag(c)} {nameOf(c)}</Badge>)}
                  {unlisted.map((c: string) => <Badge key={c} tone="red" title={nameOf(c)}>{flag(c)} {nameOf(c)}</Badge>)}
                </div>}
              </li>;
            })}
          </ul>
          {unlistedTotal > 0 && <label className="flex items-center gap-2"><input type="checkbox" checked={showUnlisted} onChange={(e) => setShowUnlisted(e.target.checked)} />Show unlisted ({unlistedTotal})</label>}
          {av.failed?.length > 0 && <p className="text-amber-600">{av.failed.length} storefronts could not be checked.</p>}
        </>}
      </div>
    </Card>
  );
}

function RatingCard({ d, play }: { d: any; play: boolean }) {
  const r = d.rating ?? {};
  const share = r.histogram_share ?? {};
  return (
    <Card>
      <CardHeader title="Rating details" />
      <div className="space-y-3 p-4 text-xs">
        <div>Average <b className="text-sm">{r.average ? r.average.toFixed(2) : "—"}</b> · {flag(d.country)} {d.country.toUpperCase()}</div>
        <div className="space-y-1">{[5, 4, 3, 2, 1].map((s) => (
          <div key={s} className="flex items-center gap-2"><span className="w-6">{s}★</span>
            <span className="h-1.5 flex-1 rounded bg-gray-200 dark:bg-white/10"><span className="block h-1.5 rounded bg-brand-600" style={{ width: `${(share[s] ?? 0) * 100}%` }} /></span>
            <span className="w-24 text-right tabular-nums">{pct(share[s])} <span className="text-muted">{r.histogram?.[s] !== undefined ? fmtCompact(r.histogram[s]) : ""}</span></span></div>))}
        </div>
        {play ? <div>Ratings worldwide: <b>{fmtInt(r.ratings_worldwide)}</b> · Reviews in the {d.country.toUpperCase()} store: <b>{fmtInt(r.reviews_in_country)}</b></div>
          : <div>Ratings in the {d.country.toUpperCase()} store: <b>{fmtInt(r.ratings_in_country)}</b></div>}
        {r.by_device?.length > 0 && <>
          <div className="font-medium">Ratings by device</div>
          <table className="w-full"><thead><tr className="text-left text-muted"><th>Device</th><th className="text-right">Average</th><th className="text-right">Ratings</th><th className="text-right">Share</th></tr></thead>
            <tbody>{r.by_device.map((x: any) => <tr key={x.device}><td>{x.device}</td><td className="text-right">{x.average?.toFixed(2) ?? "—"}</td><td className="text-right">{fmtCompact(x.ratings)}</td><td className="text-right">{pct(x.share)}</td></tr>)}</tbody></table>
        </>}
      </div>
    </Card>
  );
}

function CompatCard({ d, play }: { d: any; play: boolean }) {
  const c = d.compat ?? {};
  const [notes, setNotes] = useState(false);
  return (
    <Card>
      <CardHeader title="Version & compatibility" />
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 p-4 text-xs">
        {play ? <>
          <Row k="Version">{c.version}</Row>
          <Row k="Requires">{c.min_android ? `Android ${c.min_android}+${c.min_sdk ? ` · API ${c.min_sdk}` : ""}` : ""}</Row>
          <Row k="Target API level">{c.target_sdk}</Row>
          <Row k="Google Play Games on PC">{c.pc_games ? <Badge tone="green">✓ Supported</Badge> : "No"}</Row>
          {c.pc_games?.requirements?.map((x: any) => <Row key={x.label} k={x.label}>{x.value}</Row>)}
        </> : <>
          <Row k="Requires">{c.min_ios ? `iOS ${c.min_ios}+` : ""}</Row>
          <Row k="Size">{c.size_bytes ? `${(c.size_bytes / 1e9).toFixed(2)} GB` : ""}</Row>
          <Row k="Devices">{(c.devices ?? []).join(", ")}</Row>
          <Row k="Mac (Apple silicon)">{c.mac_compatible ? `macOS ${c.mac_compatible}+` : "No"}</Row>
          <Row k="Game Center">{c.game_center === null || c.game_center === undefined ? "" : c.game_center ? "Yes" : "No"}</Row>
          <Row k="Controller support">{c.game_controller ? "Yes" : "No"}</Row>
        </>}
      </dl>
      {d.whats_new && <div className="border-t border-app px-4 py-2 text-xs">
        <button className="flex items-center gap-1 text-brand-700" onClick={() => setNotes(!notes)}>{notes ? <ChevronDown size={12} /> : <ChevronRight size={12} />}What’s new</button>
        {notes && <p className="mt-2 max-h-48 overflow-y-auto whitespace-pre-line">{d.whats_new}</p>}
      </div>}
    </Card>
  );
}

const AA_STATE: Record<string, string> = {
  no_website: "No developer website listed", unlocatable: "Website is on a shared host (no own domain)", not_found: "No app-ads.txt found",
  forbidden: "app-ads.txt refused (401/403)", not_text: "app-ads.txt isn't served as text/plain", invalid: "app-ads.txt has no valid records",
  error: "Could not read app-ads.txt",
};

function MonetizationCard({ d, play }: { d: any; play: boolean }) {
  const m = d.monetization ?? {};
  const aa = d.app_ads ?? {};
  const [invalidOpen, setInvalidOpen] = useState(false);
  const sdks = (aa.networks ?? []).filter((n: any) => n.kind === "sdk");
  return (
    <Card>
      <CardHeader title="Monetization" />
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 p-4 text-xs">
        {play && <Row k="Ads">{m.contains_ads ? "Contains ads" : "No ads declared"}</Row>}
        <Row k="In-app purchases">{play ? (m.iap_range || (m.has_iap ? "Yes" : "None")) : (m.has_iap ? "Yes" : "No")}</Row>
        <Row k="Price">{m.price_text}</Row>
      </dl>
      {!play && m.top_iaps?.length > 0 && <div className="border-t border-app px-4 py-2 text-xs">
        <div className="mb-1 font-medium">Top in-app purchases</div>
        <ul className="space-y-0.5">{m.top_iaps.map((x: any, i: number) => <li key={i} className="flex justify-between gap-2"><span className="truncate">{x.name}{x.subscription && <Badge tone="violet" className="ml-1">sub</Badge>}</span><b>{x.price}</b></li>)}</ul>
      </div>}
      <div className="space-y-2 border-t border-app px-4 py-3 text-xs">
        <div className="font-medium">Ad networks ({aa.file_url ? <Ext href={aa.file_url}>app-ads.txt</Ext> : "app-ads.txt"})</div>
        {aa.state === "ok" ? <>
          <div className="font-medium">Integrated ad networks (with a direct account): {sdks.length} · ad platforms listed in the file: {fmtInt(aa.platforms)}</div>
          <div className="flex flex-wrap gap-1">{sdks.map((n: any) => <Badge key={n.key} className="border border-app bg-transparent" title={n.direct_ids?.join(", ")}>{n.name} <span className="text-muted">{n.direct_count}</span></Badge>)}</div>
          {aa.admob_publisher_ids?.length > 0 && <div className="text-muted">AdMob publisher: <span className="font-mono">{aa.admob_publisher_ids.join(", ")}</span></div>}
          {aa.delegated_to && <div className="text-muted">Redirected to {aa.delegated_to}</div>}
          {aa.invalid_lines > 0 && <div>
            <button className="flex items-center gap-1 text-brand-700" onClick={() => setInvalidOpen(!invalidOpen)}>{invalidOpen ? <ChevronDown size={12} /> : <ChevronRight size={12} />}Invalid lines: {aa.invalid_lines} (ad platforms ignore them when verifying)</button>
            {invalidOpen && <ul className="mt-1 space-y-1">{aa.invalid_samples.map((s: any) => <li key={s.line}><span className="font-mono">Line {s.line} {s.text}</span><div className="text-muted">{s.reason}</div></li>)}</ul>}
          </div>}
        </> : <div className="text-muted">{AA_STATE[aa.state] ?? aa.state ?? "—"}</div>}
      </div>
    </Card>
  );
}

function DeveloperCard({ d, play }: { d: any; play: boolean }) {
  const v = d.developer ?? {};
  const [addr, setAddr] = useState(false);
  return (
    <Card>
      <CardHeader title="Developer" />
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 p-4 text-xs">
        <Row k="Name"><Ext href={v.page_url}>{v.name}</Ext></Row>
        {v.country && <Row k="Country">{flag(v.country)} {regionName(v.country)} <span className="font-normal text-muted">({v.country_source})</span></Row>}
        <Row k="Website"><Ext href={v.website}>{v.website?.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "")}</Ext></Row>
        {play ? <>
          <Row k="Email">{v.email ? <a className="text-brand-700 hover:underline" href={`mailto:${v.email}`}>{v.email}</a> : ""}</Row>
          <Row k="Phone">{v.phone}</Row>
          <Row k="Legal name (DSA)">{v.legal_name}</Row>
          <Row k="Developer ID"><span className="font-mono">{v.id}</span></Row>
        </> : <>
          <Row k="Seller">{v.seller}</Row>
          <Row k="Copyright">{v.copyright}</Row>
          <Row k="Support"><Ext href={v.support_url}>{v.support_url?.replace(/^https?:\/\//, "")}</Ext></Row>
          <Row k="Developer ID"><span className="font-mono">{v.id}</span></Row>
        </>}
      </dl>
      {v.address_lines?.length > 0 && <div className="border-t border-app px-4 py-2 text-xs">
        <button className="flex items-center gap-1 text-brand-700" onClick={() => setAddr(!addr)}>{addr ? <ChevronDown size={12} /> : <ChevronRight size={12} />}Address</button>
        {addr && <p className="mt-1 whitespace-pre-line">{v.address_lines.join("\n")}</p>}
      </div>}
    </Card>
  );
}

function PrivacyCard({ d, play }: { d: any; play: boolean }) {
  const p = d.privacy ?? {};
  const ds = p.data_safety;
  const [openKey, setOpenKey] = useState<string | null>(null);
  const toggle = (k: string) => setOpenKey(openKey === k ? null : k);
  const count = (cats: any[]) => `categories: ${cats.length} · data types: ${cats.reduce((s, c) => s + c.items.length, 0)}`;
  const Section = ({ k, title, cats, note }: { k: string; title: string; cats: any[]; note?: string }) => (
    <div>
      <button className="flex items-center gap-1 text-left text-brand-700" onClick={() => toggle(k)}>{openKey === k ? <ChevronDown size={12} /> : <ChevronRight size={12} />}{title} ({cats.length ? count(cats) : "none"})</button>
      {openKey === k && <div className="ml-4 mt-1 space-y-1">{cats.length ? cats.map((c) => <div key={c.category}><b>{c.category}</b>
        <ul className="ml-2">{c.items.map((i: any) => <li key={i.name}>{i.name}{i.optional && <span className="text-muted"> (optional)</span>} <span className="text-muted">— {i.purposes}</span></li>)}</ul></div>) : <span className="text-muted">{note || "None declared"}</span>}</div>}
    </div>
  );
  return (
    <Card>
      <CardHeader title="Privacy & compliance" />
      <div className="space-y-2 p-4 text-xs">
        {play ? <>
          {ds ? <><Section k="shared" title="Data shared with third parties" cats={ds.shared} note={ds.shared_note} />
            <Section k="collected" title="Data collected" cats={ds.collected} note={ds.collected_note} />
            {ds.security_practices?.length > 0 && <div><div className="font-medium">Security practices</div>{ds.security_practices.map((s: string) => <div key={s}>{s}</div>)}</div>}</>
            : <div className="text-muted">No data-safety detail published.</div>}
          {p.permission_groups && <div>
            <button className="flex items-center gap-1 text-brand-700" onClick={() => toggle("perms")}>{openKey === "perms" ? <ChevronDown size={12} /> : <ChevronRight size={12} />}Permissions · Items: {p.permission_groups.reduce((s: number, g: any) => s + g.items.length, 0)} · Groups: {p.permission_groups.length}</button>
            {openKey === "perms" && <ul className="ml-4 mt-1 space-y-1">{p.permission_groups.map((g: any) => <li key={g.group}><b>{g.group}</b><div className="text-muted">{g.items.join(", ")}</div></li>)}</ul>}
          </div>}
        </> : <>
          {(p.labels ?? []).map((l: any) => <div key={l.type}><div className="font-medium">{l.type}</div><div className="text-muted">{l.categories.join(", ")}</div></div>)}
          {!p.labels?.length && <div className="text-muted">No privacy labels published.</div>}
        </>}
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 border-t border-app pt-2">
          <Row k="Content rating"><>{d.content_rating?.label}{[...(d.content_rating?.descriptors ?? []), ...(d.content_rating?.interactive ?? [])].map((x: string) => <div key={x} className="font-normal text-muted">{x}</div>)}</></Row>
          <Row k="Privacy policy"><Ext href={p.policy_url}>{p.policy_url?.replace(/^https?:\/\/(www\.)?/, "")}</Ext></Row>
        </dl>
      </div>
    </Card>
  );
}

function ExternalTools({ app, play }: { app: any; play: boolean }) {
  const id = encodeURIComponent(app.external_id);
  const name = encodeURIComponent(app.name);
  const groups: [string, [string, string][]][] = [
    ["Market & ASO data", [
      ["Sensor Tower", `https://app.sensortower.com/overview/${id}?country=US`],
      ["AppMagic", `https://appmagic.rocks/search?query=${name}`],
      ["AppTweak", `https://www.apptweak.com/en/free-tools/aso-report?app=${id}&store=${play ? "android" : "ios"}`],
    ]],
    ["Ad creative intelligence", [
      ["Meta Ad Library", `https://www.facebook.com/ads/library/?active_status=all&ad_type=all&country=ALL&q=${name}&search_type=keyword_unordered`],
      ["Google Ads Transparency", `https://adstransparency.google.com/?region=anywhere&query=${name}`],
      ["TikTok Ad Library", `https://library.tiktok.com/ads?region=all&adv_name=${name}`],
    ]],
    ["Cross-store", [
      [play ? "Search on App Store" : "Search on Google Play", play ? `https://apps.apple.com/us/iphone/search?term=${name}` : `https://play.google.com/store/search?q=${name}&c=apps`],
    ]],
  ];
  return (
    <Card>
      <CardHeader title="External tools" />
      <div className="space-y-2 p-4 text-xs">{groups.map(([g, links]) => <div key={g}>
        <div className="mb-1 font-medium">{g}</div>
        <div className="flex flex-wrap gap-1">{links.map(([label, href]) => <a key={label} href={href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 rounded-md border border-app px-2 py-0.5 hover:bg-gray-50 dark:hover:bg-white/5">{label}<ExternalLink size={10} /></a>)}</div>
      </div>)}</div>
    </Card>
  );
}
