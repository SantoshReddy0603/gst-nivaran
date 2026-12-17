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
  pages_read?: number | null; // scanned PDFs: pages read out of pages_total
  pages_total?: number | null;
  model_pending?: boolean; // rules answered first; the model upgrade may follow
  time_limit?: TimeLimit | null;
  authenticity?: Authenticity | null;
  ladder?: Ladder | null;
  raw_text: string | null;
}

export interface TimeLimit {
  status: "ok" | "barred" | "ask_ca";
  section?: string | null;
  fy?: string | null;
  order_deadline?: string | null;
  notice_deadline?: string | null;
  order_extendable_to?: string | null;
  extended?: boolean;
  reason?: string | null;
  ground?: string | null;
  citation?: Citation | null;
}

export interface AuthCheck {
  id: "gstin_valid" | "gstin_mine" | "form_content" | "din_rfn" | "payment" | "threats";
  level: "green" | "amber" | "red";
  evidence: { word: string; context: string }[];
}

export interface Authenticity {
  level: "green" | "amber" | "red";
  checks: AuthCheck[];
  portal_path: string;
  verify_rfn_url?: string | null;
  citations?: Citation[];
}

export interface Ladder {
  appeal_by: string | null;
  appeal_condonable_to: string | null;
  rectify_by: string | null;
  pre_deposit: number | null;
  cap_note: string | null;
}

export interface Explanation {
  lang: Lang;
  headline: string;
  what_it_means: string;
  if_ignored: string;
  steps: string[];
  documents_needed: string[];
  deadline: { date: string | null; days_left: number | null; rule: string | null; estimated?: boolean; from_issue?: boolean };
  citations: Citation[];
  speech_lang: string;
  model?: string; // who wrote the text; "rules" for the built-in templates
  recorded?: boolean; // the text is a stored sample answer, not a live model call
  offline?: boolean; // set in the browser when the recording stood in for an unreachable API
}

export type InvoiceStatus =
  | "matched"
  | "missing_in_2b"
  | "missing_in_books"
  | "amount_mismatch"
  | "gstin_mismatch"
  | "period_mismatch"
  | "late_claim";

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
  risk_heads?: Record<"igst" | "cgst" | "sgst" | "cess", number>;
  note: string;
  note_code?: string;
  note_args?: Record<string, string | number>;
  late_claim?: { claimed_in: string; last_period: string };
  claim_period?: string;
  doc_type?: "cn" | "dn";
  ims?: { action: "accept" | "pending" | "reject_or_pending" | "none"; reason: string };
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
  gstins?: string[];
  messages?: Record<"en" | "hi", Record<"polite" | "firm", string>>;
}

export interface InterestLine {
  supplier_gstin: string;
  invoice_no: string;
  invoice_date: string;
  itc_at_risk: number;
  due_date: string;
  days: number;
  basis: "claim_period" | "invoice_month";
  interest: number;
}

export interface InterestInfo {
  as_of: string;
  rate: number;
  basis: "claim_period" | "invoice_month" | "mixed";
  lines: InterestLine[];
  totals: { itc_at_risk: number; interest: number };
  pay_later: { days: number; extra: number };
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
  pay_now?: {
    heads: { head: "igst" | "cgst" | "sgst" | "cess"; tax: number; interest: number; total: number }[];
    tax: number; interest: number; total: number; wait_days: number; wait_extra: number; form: string; as_of: string;
  };
  not_checked?: { section: "isd" | "impg"; gstin: string; doc_no: string; doc_date: string | null; tax: number }[];
  ims?: { counts: Record<"accept" | "pending" | "reject_or_pending" | "none", number>; line: string; note: string; citation: Citation };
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
  offline?: boolean;
}

export interface Answer {
  answer: string;
  citations: Citation[];
  model: string;
  trace?: { tool: string; args: Record<string, unknown>; line: string }[]; // tool calls behind the answer
  offline?: boolean;
  lang?: string; // "en" when the built-in rules answered, whatever language was asked
}

export interface ModelInfo {
  model: string;
  base_model: string;
  train_rows?: number; // 0 for the live model; the fine-tune carries its own count
  eval: { name: string; form_acc: number; field_acc: number; latency_ms: number }[];
  adaption: { dataset_id: string; win_rate?: number; stack?: { id: string; model_id: string; base: string; tools: string[]; agentic_memory: boolean; self_improvement: boolean } };
  // optional additions, absent on older servers
  served?: string;
  eval_set?: { n: number; file: string; latency: string; field_acc_note: string };
  datasets?: { id: string; role: string; rows: number }[];
  finetune?: {
    tool: string; run_id: string; base: string; method: string; dataset_id: string;
    best_win_rate_vs_base: number; served_live: boolean; note: string; train_rows?: number;
    local_eval?: { name: string; form_acc: number | null; field_acc: number; latency_ms: number }[]; local_eval_note?: string;
  };
  app_eval?: { n: number; mode: string; form_acc: number; field_acc: number; model_used_rate: number; latency_ms: number; note: string; field_acc_before_shots?: number };
  pipeline?: string[];
  languages?: {
    dataset_id: string; source_dataset_id: string; rows: number; languages: string[]; credits: number;
    judge: {
      rubric: string; scale: number;
      all: { custom_eval_id: string; dataset_id: string; score_original_rows: number; score_translated_rows: number; scored_rows: number };
      per_language: { lang: string; custom_eval_id: string; dataset_id: string; score: number; scored_rows: number }[];
    };
  };
  ask_eval?: {
    questions: number; before_pass: number; after_pass: number; before_ref: string; script: string;
    judge: { before: { dataset_id: string; adapted_id: string }; after: { dataset_id: string; adapted_id: string } };
  };
  runs?: { kind: string; id: string; dataset_id: string; note: string }[];
  features?: { key: string; artifacts: string[] }[];
}

export interface ReaderCompare {
  n_eval: number;
  fields: string[];
  notices: { id: string; form: string; reference: Record<string, string | number | null> }[];
  readers: {
    key: string; label: string; field_acc_60: number;
    items: { id: string; values: Record<string, string | number | null>; ok: Record<string, boolean>; right: number; of: number }[];
  }[];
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
  // result of the background model check on an uploaded notice
  ai?: { state: "done" | "failed"; added: number };
  taxpayer?: Taxpayer;
  filed?: boolean;
  // supplier GSTIN -> when the message went out and when to chase again (ISO date)
  followups?: Record<string, { sentOn: string; followUp: string }>;
}
