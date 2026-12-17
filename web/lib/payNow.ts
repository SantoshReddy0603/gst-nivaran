import type { Reconciliation } from "./types";

type Pay = NonNullable<Reconciliation["pay_now"]>;
const HEADS = ["igst", "cgst", "sgst", "cess"] as const;
const paise = (x: number) => Math.round(x * 100);

export const payKey = (gstin: string, invoiceNo: string) => `${gstin}|${invoiceNo}`;

// share total paise over the heads in proportion, by largest remainder (same as the API)
function split(total: number, parts: number[]): number[] {
  const whole = parts.reduce((a, b) => a + b, 0);
  if (!whole) return parts.map(() => 0);
  const shares = parts.map((x) => Math.floor((total * x) / whole));
  const order = parts.map((_, i) => i).sort((a, b) => ((total * parts[b]) % whole) - ((total * parts[a]) % whole) || a - b);
  for (const i of order.slice(0, total - shares.reduce((a, b) => a + b, 0))) shares[i] += 1;
  return shares;
}

// Pay now figures for the flagged invoices the user still accepts. With nothing unticked this is the API's own figure.
export function payFor(r: Reconciliation, off: Set<string>): Pay | undefined {
  const p = r.pay_now;
  if (!p || !r.interest || off.size === 0) return p;
  const tax = [0, 0, 0, 0], intr = [0, 0, 0, 0];
  let kept = 0, all = 0;
  for (const l of r.interest.lines) {
    const row = r.rows.find((x) => x.supplier_gstin === l.supplier_gstin && x.invoice_no === l.invoice_no);
    if (!row) continue;
    const parts = HEADS.map((h) => paise(row.risk_heads?.[h] ?? 0));
    const sum = parts.reduce((a, b) => a + b, 0);
    all += sum;
    if (off.has(payKey(l.supplier_gstin, l.invoice_no))) continue;
    kept += sum;
    const i = split(paise(l.interest), parts);
    parts.forEach((v, k) => { tax[k] += v; intr[k] += i[k]; });
  }
  const sumT = tax.reduce((a, b) => a + b, 0), sumI = intr.reduce((a, b) => a + b, 0);
  return {
    ...p,
    heads: HEADS.map((h, k) => ({ head: h, tax: tax[k] / 100, interest: intr[k] / 100, total: (tax[k] + intr[k]) / 100 })),
    tax: sumT / 100, interest: sumI / 100, total: (sumT + sumI) / 100,
    wait_extra: all ? Math.round((p.wait_extra * kept) / all * 100) / 100 : 0,
  };
}
