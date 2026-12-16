import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import type { Lang } from "./types";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function inr(n: number | null | undefined): string {
  if (n === null || n === undefined) return "-";
  const frac = Math.abs(n % 1) > 0.004;
  return (n < 0 ? "-Rs " : "Rs ") + Math.abs(n).toLocaleString("en-IN", { minimumFractionDigits: frac ? 2 : 0, maximumFractionDigits: frac ? 2 : 0 });
}

// Rewrites "Rs 118,000" style amounts and ISO dates inside canned text.
export function localizeText(s: string, dates: Record<string, string> = {}): string {
  return s
    .replace(/Rs\.? ?([\d,]+(?:\.\d+)?)/g, (_, v: string) => inr(Number(v.replace(/,/g, ""))))
    .replace(/\b(\d{4}-\d{2}-\d{2})\b/g, (m) => fmtDate(dates[m] ?? m));
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function fmtDate(iso: string | null | undefined, lang: Lang = "en"): string {
  if (!iso) return "-";
  const d = new Date(iso + "T00:00:00");
  if (isNaN(d.getTime())) return iso;
  if (lang !== "en") {
    // Latin digits, like the amounts, with the month name in the chosen language
    return new Intl.DateTimeFormat(`${lang}-IN-u-nu-latn`, { day: "numeric", month: "short", year: "numeric" }).format(d);
  }
  return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`;
}

// Turns "3 Jan 2027" inside API text into the chosen language's month name.
export function localizeDates(s: string, lang: Lang): string {
  if (lang === "en") return s;
  return s.replace(/\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{4})\b/g, (_, d: string, m: string, y: string) =>
    fmtDate(`${y}-${String(MONTHS.indexOf(m) + 1).padStart(2, "0")}-${d.padStart(2, "0")}`, lang),
  );
}

// "2025-07" -> "Jul 2025"
export function monthLabel(ym: string, lang: Lang = "en"): string {
  const [y, m] = ym.split("-");
  if (lang !== "en" && /^\d{4}-\d{2}$/.test(ym)) {
    return new Intl.DateTimeFormat(`${lang}-IN-u-nu-latn`, { month: "short", year: "numeric" }).format(new Date(`${ym}-01T00:00:00`));
  }
  const name = MONTHS[Number(m) - 1];
  return name ? `${name} ${y}` : ym;
}

export function isoToday(offsetDays = 0): string {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export function daysLeft(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const due = new Date(iso + "T00:00:00").getTime();
  if (isNaN(due)) return null;
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  return Math.round((due - today) / 86400000);
}

export function download(name: string, data: Blob | string, type = "text/plain") {
  const blob = typeof data === "string" ? new Blob([data], { type }) : data;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// a stack id like "stack/gst-nivaran" is shown with the model behind it
export function modelLabel(m: string): string {
  return m.startsWith("stack/") ? `gemma-4-31b-it (Adaption stack ${m.slice(6)})` : m;
}

// Supplier names come in capitals from the portal; show them as words. Short forms such as LLP, PVT and LTD stay capital.
export function titleCase(name: string): string {
  if (name !== name.toUpperCase()) return name;
  return name
    .toLowerCase()
    .replace(/(^|[\s(&./-])([a-z])/g, (_, a: string, b: string) => a + b.toUpperCase())
    .replace(/\b(Llp|Pvt|Ltd|Co|Huf|Opc|Ii|Iii)\b/g, (w) => (w === "Co" ? "Co" : w.toUpperCase()));
}
