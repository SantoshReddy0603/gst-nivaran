import type { TKey } from "./i18n";
import type { ReconRow } from "./types";

const WHY: Record<string, TKey> = {
  matched: "imsWhyMatched",
  amount_mismatch: "imsWhyAmount",
  gstin_mismatch: "imsWhyGstin",
  period_mismatch: "imsWhyPeriod",
  missing_in_books: "imsWhyMissingBooks",
  missing_in_2b: "imsWhyMissing2b",
  late_claim: "imsWhyLate",
};

const NOTE: Record<string, TKey> = {
  not_reported: "noteNotReported",
  itc_na: "noteItcNa",
  itc_na_none: "noteItcNaNone",
  amount: "noteAmount",
  period: "notePeriod",
  inv_no: "noteInvNo",
  gstin: "noteGstin",
  cn_not_in_books: "noteCn",
  dn_not_in_books: "noteDn",
  not_in_books: "noteNotInBooks",
  late_claim: "noteLate",
};

// The API writes row notes and IMS reasons in English; show them in the chosen language.
export function imsReason(t: (k: TKey) => string, x: ReconRow): string {
  if (!x.ims) return "";
  const k = WHY[x.status];
  if (!k) return x.ims.reason;
  const cn = x.doc_type === "cn" && x.ims.action.includes("pending") ? ` ${t("imsCnNote")}` : "";
  return t(k) + cn;
}

export function rowNote(t: (k: TKey) => string, x: ReconRow): string {
  const k = x.note_code ? NOTE[x.note_code] : undefined;
  if (!k) return x.note;
  let s = t(k);
  for (const [a, v] of Object.entries(x.note_args ?? {})) s = s.replace(`{${a}}`, String(v));
  return s;
}
