import type { InvoiceStatus } from "./types";

export const STATUS: Record<InvoiceStatus, { label: string; cls: string }> = {
  matched: { label: "Matched", cls: "bg-emerald-100 text-emerald-900" },
  missing_in_2b: { label: "In books, not in 2B", cls: "bg-rose-100 text-rose-900" },
  missing_in_books: { label: "In 2B, not in books", cls: "bg-sky-100 text-sky-900" },
  amount_mismatch: { label: "Amount mismatch", cls: "bg-amber-100 text-amber-900" },
  gstin_mismatch: { label: "Wrong GSTIN", cls: "bg-orange-100 text-orange-900" },
  period_mismatch: { label: "Period mismatch", cls: "bg-violet-100 text-violet-900" },
  late_claim: { label: "Late claim", cls: "bg-red-100 text-red-900" },
};

export const STATUS_ORDER: InvoiceStatus[] = [
  "missing_in_2b", "amount_mismatch", "gstin_mismatch", "period_mismatch", "late_claim", "missing_in_books", "matched",
];
