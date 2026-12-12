import type { Reconciliation } from "./types";
import { download } from "./utils";

const esc = (v: unknown) => {
  const s = v === null || v === undefined ? "" : String(v);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

export function reconCsv(r: Reconciliation): string {
  const head = [
    "status", "supplier_gstin", "supplier_name", "invoice_no", "invoice_date",
    "books_taxable", "books_igst", "books_cgst", "books_sgst",
    "gstr2b_taxable", "gstr2b_igst", "gstr2b_cgst", "gstr2b_sgst", "itc_at_risk", "note",
  ];
  const lines = [head.join(",")];
  for (const x of r.rows) {
    const b = x.books;
    const g = x.gstr2b;
    lines.push(
      [
        x.status, x.supplier_gstin, x.supplier_name, x.invoice_no, x.invoice_date,
        b?.taxable, b?.igst, b?.cgst, b?.sgst, g?.taxable, g?.igst, g?.cgst, g?.sgst,
        x.itc_at_risk, x.note,
      ].map(esc).join(","),
    );
  }
  return lines.join("\n");
}

export function downloadReconCsv(r: Reconciliation, name = "reconciliation.csv") {
  download(name, reconCsv(r), "text/csv");
}
