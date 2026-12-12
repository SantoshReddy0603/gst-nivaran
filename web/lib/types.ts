// Mirrors docs/API.md. Keep in sync with the contract.

export type Lang = "en" | "hi" | "kn" | "ta" | "te" | "mr" | "gu" | "bn";

export type Severity =
  | "scrutiny"
  | "pre_demand"
  | "demand"
  | "cancellation"
  | "compliance";

export interface Sample {
  id: string;
  title: string;
  form: string;
  has_reconciliation: boolean;
  has_outward?: boolean;
}

export interface HeadAmounts {
  igst: number;
  cgst: number;
  sgst: number;
  cess: number;
}

export interface NoticeAmounts {
  tax: number | null;
  interest: number | null;
  penalty: number | null;
  total: number | null;
  by_head: HeadAmounts | null;
}

export interface Citation {
  label: string;
  url: string;
}

export interface NoticeExtraction {
  form: string | null;
  form_title: string | null;
  severity: Severity | null;
  gstin: string | null;
  legal_name: string | null;
  reference_no: string | null;
  issue_date: string | null;
  reply_due_date: string | null;
  tax_period: { from: string | null; to: string | null; label: string | null } | null;
  sections: string[];
  amounts: NoticeAmounts | null;
  discrepancies: { description: string; amount: number | null }[];
  reply_form: string | null;
  confidence: number | null;
  extracted_by: string | null;
  raw_text: string | null;
}

export interface Explanation {
  lang: Lang;
  headline: string;
  what_it_means: string;
  if_ignored: string;
  steps: string[];
  documents_needed: string[];
  deadline: { date: string | null; days_left: number | null; rule: string | null };
  citations: Citation[];
  speech_lang: string;
}

export type InvoiceStatus =
  | "matched"
  | "missing_in_2b"
  | "missing_in_books"
  | "amount_mismatch"
  | "gstin_mismatch"
  | "period_mismatch";

export interface TaxLine {
  taxable: number;
  igst: number;
  cgst: number;
  sgst: number;
  cess: number;
}

export interface ItcTotals extends HeadAmounts {
  total: number;
}

export interface ReconRow {
  status: InvoiceStatus;
  supplier_gstin: string;
  supplier_name: string;
  invoice_no: string;
  invoice_date: string;
  books: TaxLine | null;
  gstr2b: TaxLine | null;
  gstr2b_gstin?: string | null;
  itc_at_risk: number;
  note: string;
  late_claim?: { claimed_in: string; last_period: string };
}

export interface SupplierSummary {
  gstin: string;
  name: string;
  invoices: number;
  itc_at_risk: number;
  message: string;
  invoices_total?: number;
  risk_share?: number;
  risk?: "high" | "medium" | "low";
}

export interface InterestLine {
  supplier_gstin: string;
  invoice_no: string;
  invoice_date: string;
  itc_at_risk: number;
  due_date: string;
  days: number;
  interest_18: number;
  interest_24: number;
}

export interface InterestInfo {
  as_of: string;
  rates: { low: number; high: number };
  lines: InterestLine[];
  totals: { itc_at_risk: number; interest_18: number; interest_24: number };
  pay_later: { days: number; extra_18: number; extra_24: number };
  note: string;
  citation: Citation;
}

export interface Reconciliation {
  summary: {
    books_count: number;
    gstr2b_count: number;
    counts: Partial<Record<InvoiceStatus, number>>;
    itc_books: ItcTotals;
    itc_2b: ItcTotals;
    excess_itc: number;
    excess_by_head?: HeadAmounts;
    period?: { from: string | null; to: string | null };
    notice_amount: number | null;
    explained_amount: number | null;
    late_claims?: { count: number; itc: number };
  };
  rows: ReconRow[];
  suppliers: SupplierSummary[];
  interest?: InterestInfo;
}

export interface Taxpayer {
  name: string;
  gstin: string;
  address: string;
  signatory: string;
}

export interface ReplyDraft {
  form: string;
  subject: string;
  body: string;
  annexures: string[];
  citations: Citation[];
  disclaimer: string;
}

export interface Answer {
  answer: string;
  citations: Citation[];
  model: string;
}

export interface ModelInfo {
  model: string;
  base_model: string;
  train_rows?: number; // 0 for the live model; the fine-tune carries its own count
  eval: { name: string; form_acc: number; field_acc: number; latency_ms: number }[];
  adaption: { dataset_id: string; win_rate?: number };
  // optional additions, absent on older servers
  served?: string;
  eval_set?: { n: number; file: string; latency: string; field_acc_note: string };
  datasets?: { id: string; role: string; rows: number }[];
  finetune?: {
    tool: string; run_id: string; base: string; method: string; dataset_id: string;
    best_win_rate_vs_base: number; served_live: boolean; note: string; train_rows?: number;
    local_eval?: { name: string; form_acc: number | null; field_acc: number; latency_ms: number }[]; local_eval_note?: string;
  };
  app_eval?: { n: number; mode: string; form_acc: number; field_acc: number; model_used_rate: number; latency_ms: number; note: string };
  pipeline?: string[];
}

export type OutwardStatus = "short_paid" | "excess_paid" | "matched";

export interface OutwardTax extends HeadAmounts {
  taxable?: number;
  total: number;
}

export interface OutwardResult {
  summary: {
    months: number;
    short_paid_months: number;
    short_paid_total: number;
    short_paid_by_head: HeadAmounts;
    excess_paid_total: number;
    gstr1_total: number;
    gstr3b_total: number;
  };
  rows: { period: string; gstr1: OutwardTax; gstr3b: OutwardTax; difference: OutwardTax; status: OutwardStatus; note: string }[];
  next_steps: string[];
  citations: Citation[];
}

export type NoticeStatus = "new" | "reconciled" | "drafted" | "filed";

// Browser-only record kept in localStorage.
export interface StoredNotice {
  id: string;
  createdAt: number;
  sampleId?: string;
  hasRecon?: boolean;
  hasOutward?: boolean;
  notice: NoticeExtraction;
  explanations: Partial<Record<Lang, Explanation>>;
  reconciliation?: Reconciliation;
  reply?: ReplyDraft;
  taxpayer?: Taxpayer;
  filed?: boolean;
  // supplier GSTIN -> when the message went out and when to chase again (ISO date)
  followups?: Record<string, { sentOn: string; followUp: string }>;
}
