import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export const fmtInt = (n: number | null | undefined) =>
  n === null || n === undefined ? "—" : new Intl.NumberFormat("en").format(n);
export const fmtCompact = (n: number | null | undefined) =>
  n === null || n === undefined ? "—" : new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(n);
export const fmtPrice = (p: number | null | undefined, cur = "USD") =>
  p === null || p === undefined ? "—" : p === 0 ? "Free" : new Intl.NumberFormat("en", { style: "currency", currency: cur || "USD" }).format(p);
export const fmtDate = (d: string | null | undefined) => (d ? new Date(d).toLocaleDateString("en-GB", { year: "numeric", month: "short", day: "numeric" }) : "—");
export const fmtDateTime = (d: string | null | undefined) =>
  d ? new Date(d.endsWith("Z") || d.includes("+") ? d : d + "Z").toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : "—";
export const flag = (cc: string) =>
  cc && cc.length === 2 ? String.fromCodePoint(...[...cc.toUpperCase()].map((c) => 127397 + c.charCodeAt(0))) : "🌐";
