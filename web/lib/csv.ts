import type { Reconciliation } from "./types";
import { download } from "./utils";
import { tNow } from "./i18n";
import { imsReason, rowNote } from "./reconText";

const esc = (v: unknown) => {
  let s = v === null || v === undefined ? "" : String(v);
  // a text cell that starts like a formula would run in a spreadsheet
  if (typeof v === "string" && /^[=+\-@\t\r]/.test(s) && !/^-\d+(\.\d+)?$/.test(s)) s = "'" + s;
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

export const toCsv = (rows: unknown[][]): string => rows.map((r) => r.map(esc).join(",")).join("\n");

export function reconCsv(r: Reconciliation): string {
  const head = [
    "status", "supplier_gstin", "supplier_name", "invoice_no", "invoice_date",
    "books_taxable", "books_igst", "books_cgst", "books_sgst",
    "gstr2b_taxable", "gstr2b_igst", "gstr2b_cgst", "gstr2b_sgst", "itc_at_risk", "note", "ims_action",
  ];
  const lines = [head.join(",")];
  for (const x of r.rows) {
    const b = x.books;
    const g = x.gstr2b;
    lines.push(
      [
        x.status, x.supplier_gstin, x.supplier_name, x.invoice_no, x.invoice_date,
        b?.taxable, b?.igst, b?.cgst, b?.sgst, g?.taxable, g?.igst, g?.cgst, g?.sgst,
        x.itc_at_risk, rowNote(tNow, x), x.ims?.action,
      ].map(esc).join(","),
    );
  }
  return lines.join("\n");
}

// What to do in IMS for each GSTR-2B line, one row per line.
export function imsCsv(r: Reconciliation): string {
  const lines = ["supplier_gstin,supplier_name,invoice_no,invoice_date,document,status,tax,ims_action,reason"];
  for (const x of r.rows) {
    const g = x.gstr2b ?? x.books;
    if (!x.gstr2b || !x.ims) continue;
    const tax = Math.round((g!.igst + g!.cgst + g!.sgst + g!.cess) * 100) / 100;
    lines.push([x.supplier_gstin, x.supplier_name, x.invoice_no, x.invoice_date, x.doc_type ?? "invoice", x.status, tax, x.ims.action, imsReason(tNow, x)].map(esc).join(","));
  }
  return lines.join("\n");
}

export function downloadImsCsv(r: Reconciliation, name = "ims-actions.csv") {
  download(name, imsCsv(r), "text/csv");
}

export function downloadReconCsv(r: Reconciliation, name = "reconciliation.csv") {
  download(name, reconCsv(r), "text/csv");
}
