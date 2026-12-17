import type { InvoiceStatus, Reconciliation, StoredNotice } from "./types";

// What one match says about the suppliers: only the invoices that put ITC at risk, so it stays small in the browser.
export interface RiskRow { gstin: string; name: string; invoice: string; date: string; itc: number; status: InvoiceStatus }
export interface SavedCheck { id: string; at: number; rows: RiskRow[] }

const KEY = "gstn.checks.v1";
const MAX_CHECKS = 12;

// a late claim is not the supplier's to fix
export const riskRows = (r: Reconciliation): RiskRow[] =>
  r.rows.filter((x) => x.itc_at_risk > 0 && x.status !== "late_claim" && x.status !== "matched").map((x) => ({
    gstin: x.supplier_gstin, name: x.supplier_name, invoice: x.invoice_no, date: x.invoice_date, itc: x.itc_at_risk, status: x.status,
  }));

export function readChecks(): SavedCheck[] {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) || "[]");
    return Array.isArray(v) ? v : [];
  } catch {
    return [];
  }
}

// A new check of the same period takes the place of the old one.
export function saveCheck(r: Reconciliation) {
  const p = r.summary.period;
  const id = `${p?.from ?? ""}/${p?.to ?? ""}`;
  const next = [{ id, at: Date.now(), rows: riskRows(r) }, ...readChecks().filter((c) => c.id !== id)].slice(0, MAX_CHECKS);
  try { localStorage.setItem(KEY, JSON.stringify(next)); } catch {}
}

export interface SupplierRisk {
  key: string; gstin: string; name: string; itc: number; invoices: number; months: number; clients: number; reason: InvoiceStatus; share: number;
}

// One line per supplier over every match saved in this browser. The same invoice seen in two matches counts once.
export function supplierRisk(notices: StoredNotice[], checks: SavedCheck[]): SupplierRisk[] {
  const seen = new Map<string, RiskRow & { owner: string }>();
  const add = (owner: string, rows: RiskRow[]) =>
    rows.forEach((x) => {
      const k = `${x.gstin}|${x.invoice}`;
      if (!seen.has(k)) seen.set(k, { ...x, owner });
    });
  notices.forEach((n) => n.reconciliation && add(n.notice.gstin ?? n.id, riskRows(n.reconciliation)));
  checks.forEach((c) => add("", c.rows));

  const bySupplier = new Map<string, (RiskRow & { owner: string })[]>();
  seen.forEach((x) => {
    const pan = x.gstin.slice(2, 12) || x.gstin; // one business can have a GSTIN in each state
    bySupplier.set(pan, [...(bySupplier.get(pan) ?? []), x]);
  });
  const total = [...seen.values()].reduce((a, x) => a + x.itc, 0);
  return [...bySupplier].map(([key, rows]) => {
    const itc = rows.reduce((a, x) => a + x.itc, 0);
    const byReason = new Map<InvoiceStatus, number>();
    rows.forEach((x) => byReason.set(x.status, (byReason.get(x.status) ?? 0) + x.itc));
    return {
      key, gstin: rows[0].gstin, name: rows.find((x) => x.name)?.name ?? "", itc, invoices: rows.length,
      months: new Set(rows.map((x) => (x.date ?? "").slice(0, 7)).filter(Boolean)).size,
      clients: new Set(rows.map((x) => x.owner).filter(Boolean)).size,
      reason: [...byReason].sort((a, b) => b[1] - a[1])[0][0],
      share: total ? Math.round((itc / total) * 100) : 0,
    };
  }).sort((a, b) => b.itc - a.itc);
}
