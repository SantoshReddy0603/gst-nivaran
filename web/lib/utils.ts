import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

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

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "-";
  const d = new Date(iso + "T00:00:00");
  if (isNaN(d.getTime())) return iso;
  return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`;
}

// "2025-07" -> "Jul 2025"
export function monthLabel(ym: string): string {
  const [y, m] = ym.split("-");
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
