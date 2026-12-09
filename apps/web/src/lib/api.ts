import { idToken } from "./firebase";

/** Where the API lives: same origin in dev (Vite proxy), the hosted API URL on the live site. */
export const API_BASE = ((import.meta.env.VITE_API_URL as string | undefined) || "").replace(/\/$/, "") + "/api";

export class ApiError extends Error {
  constructor(public status: number, message: string, public code?: string) {
    super(message);
  }
}

type Params = Record<string, string | number | boolean | null | undefined | (string | number)[]>;

export function qs(params: Params = {}): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    if (Array.isArray(v)) v.forEach((x) => sp.append(k, String(x)));
    else sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

/** Authorization header carrying the Firebase ID token, when signed in with Firebase. */
export async function authHeaders(): Promise<Record<string, string>> {
  const t = await idToken();
  return t ? { Authorization: `Bearer ${t}` } : {};
}

export async function toError(res: Response): Promise<ApiError> {
  let msg = res.statusText;
  let code: string | undefined;
  try {
    const body = await res.json();
    const d = body.detail;
    if (typeof d === "string") msg = d;
    else if (d && typeof d.message === "string") { msg = d.message; code = d.code; }
    else msg = JSON.stringify(d ?? body);
  } catch {}
  return new ApiError(res.status, msg, code);
}

export async function api<T = any>(path: string, opts: RequestInit & { params?: Params } = {}): Promise<T> {
  const { params, ...init } = opts;
  const res = await fetch(`${API_BASE}${path}${qs(params)}`, {
    ...init,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(await authHeaders()), ...(init.headers || {}) },
  });
  if (!res.ok) throw await toError(res);
  const ct = res.headers.get("content-type") || "";
  return (ct.includes("application/json") ? res.json() : (res.text() as any)) as T;
}

export const post = <T = any>(path: string, body?: unknown) =>
  api<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
export const del = <T = any>(path: string) => api<T>(path, { method: "DELETE" });

/** Download an export with the user's credentials (a plain link can't carry the Firebase token). */
export async function downloadFile(path: string, params: Params) {
  const res = await fetch(`${API_BASE}${path}${qs(params)}`, { credentials: "same-origin", headers: await authHeaders() });
  if (!res.ok) throw await toError(res);
  const name = /filename="?([^";]+)"?/.exec(res.headers.get("content-disposition") || "")?.[1] || path.split("/").pop() || "export";
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export type Provenance = "observed" | "estimated" | "first_party" | "licensed" | "synthetic_demo" | "unavailable";
export interface Metric<T = number> {
  value: T | null; provenance: Provenance; reason?: string; source?: string;
  lower?: number; upper?: number; confidence?: number; model_version?: string; country?: string;
  display?: string; scope?: string; kind?: string; observed_at?: string; validation_status?: string; computed_at?: string; input_sources?: string[];
}

export interface AppRow {
  id: number; store: string; external_id: string; name: string; icon_url: string;
  publisher: { id: number; name: string; external_id: string; country: string | null } | null;
  primary_genre: string; primary_genre_id: string | null; is_game: boolean; price: number | null; currency: string;
  rating: number | null; rating_count: number | null; release_date: string | null; current_version_date: string | null;
  play_installs?: Metric; enriched: boolean; downloads_lifetime: Metric; downloads_30d: Metric; revenue_30d: Metric;
  rank?: number; rank_change?: number | null; is_new?: boolean;
}
export interface Paged<T> { data: T[]; meta: { total: number; page: number; page_size: number; [k: string]: any } }
