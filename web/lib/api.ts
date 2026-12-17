import type {
  Answer, Explanation, Lang, ModelInfo, NoticeExtraction, OutwardResult, ReaderCompare, Reconciliation, ReplyDraft, Sample, Taxpayer,
} from "./types";
import { daysLeft, fmtDate, inr, isoToday, localizeText } from "./utils";
import { makePdf } from "./mockpdf";
import { tNow, type TKey } from "./i18n";
import samplesMock from "../mocks/samples.json";
import explainMock from "../mocks/explain.json";
import askMock from "../mocks/ask.json";
import modelMock from "../mocks/model.json";
import readersMock from "../mocks/readers.json";
import reconMock from "../mocks/reconciliation-asmt10-itc.json";
import n1 from "../mocks/notice-asmt10-itc.json";
import n2 from "../mocks/notice-drc01a-itc.json";
import n3 from "../mocks/notice-reg17-nonfiling.json";
import outwardMock from "../mocks/outward.json";
import n4 from "../mocks/notice-drc01-scn.json";
import n5 from "../mocks/notice-drc01c-itc.json";
import n6 from "../mocks/notice-drc01b-outward.json";
import n7 from "../mocks/notice-fake-notice.json";

const BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
const FORCE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "1";

const TIMEOUT_MS = 28_000;

// "network" and "timeout" mean we never got an answer; "server" is a 5xx
export class ApiError extends Error {
  constructor(message: string, readonly kind: "network" | "timeout" | "server" | "client" = "client", readonly code = "") {
    super(message);
  }
}

const noticeMocks: Record<string, NoticeExtraction> = {
  "asmt10-itc": n1 as unknown as NoticeExtraction,
  "drc01a-itc": n2 as unknown as NoticeExtraction,
  "reg17-nonfiling": n3 as unknown as NoticeExtraction,
  "drc01-scn": n4 as unknown as NoticeExtraction,
  "drc01c-itc": n5 as unknown as NoticeExtraction,
  "drc01b-outward": n6 as unknown as NoticeExtraction,
  "fake-notice": n7 as unknown as NoticeExtraction,
};
const explainAll = explainMock as unknown as Record<string, Record<string, Explanation>>;

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  try {
    let res: Response;
    try {
      res = await fetch(BASE + path, { ...init, signal: ctl.signal });
    } catch {
      throw ctl.signal.aborted
        ? new ApiError(tNow("errTimeout"), "timeout")
        : new ApiError(tNow("errNetwork"), "network");
    }
    if (!res.ok) {
      let msg = res.status === 413
        ? tNow("errTooLarge")
        : res.status === 504
          ? tNow("errTimeout")
          : tNow("errRequest").replace("{n}", String(res.status));
      let code = "";
      try {
        const j = await res.json();
        code = j?.error?.code ?? "";
        if (j?.error?.message) msg = j.error.message;
        const friendly: Record<string, TKey> = {
          empty_file: "errEmptyFile",
          missing_file: "errMissingFile",
          bad_register: "errBadRegister",
          empty_register: "errEmptyRegister",
          ocr_unavailable: "errOcr",
          unsupported_script: "errScript",
        };
        if (friendly[j?.error?.code]) msg = tNow(friendly[j.error.code]);
      } catch {}
      throw new ApiError(msg, res.status >= 500 ? "server" : "client", code);
    }
    return (await res.json()) as T;
  } catch (e) {
    if (ctl.signal.aborted && !(e instanceof ApiError)) {
      throw new ApiError(tNow("errTimeout"), "timeout");
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

// Real call first; the mock answers when mocks are forced or the API is unreachable. For a sample
// (recorded results exist) a timeout or a 5xx falls back to the recording as well. With mark set, a
// result that came from the fallback (not from forced mocks) carries offline: true so the page can say so.
async function withFallback<T>(real: () => Promise<T>, mock: () => T | Promise<T>, allowMock = true, sample = false, mark = false): Promise<T> {
  if (FORCE_MOCKS) return mock();
  try {
    return await real();
  } catch (e) {
    if (allowMock && e instanceof ApiError && (e.kind === "network" || (sample && (e.kind === "timeout" || e.kind === "server")))) {
      const m = await mock();
      return mark ? ({ ...(m as object), offline: true } as T) : m;
    }
    throw e;
  }
}

const CAPTURED = "2026-12-11";
const wait = (ms = 350) => new Promise((r) => setTimeout(r, ms));

function mockNotice(id: string): NoticeExtraction {
  const base = noticeMocks[id] ?? noticeMocks["asmt10-itc"];
  // mocks were captured on CAPTURED; keep their distance to the deadline relative to today
  const shift = (iso: string | null) => {
    if (!iso) return iso;
    const d = new Date(iso + "T00:00:00Z").getTime() - new Date(CAPTURED + "T00:00:00Z").getTime();
    return isoToday(Math.round(d / 86400000));
  };
  return { ...base, issue_date: shift(base.issue_date), reply_due_date: shift(base.reply_due_date) };
}

export function getSamples(): Promise<Sample[]> {
  return withFallback(() => call<Sample[]>("/api/samples"), () => samplesMock as Sample[]);
}

export function extractSample(sampleId: string): Promise<NoticeExtraction> {
  return withFallback(
    () => call<NoticeExtraction>("/api/notice/extract", json({ sample_id: sampleId })),
    async () => {
      await wait();
      return mockNotice(sampleId);
    },
    true,
    true,
  );
}

export function extractFile(file: File, myGstin = ""): Promise<NoticeExtraction> {
  const fd = new FormData();
  fd.append("file", file);
  if (myGstin) fd.append("my_gstin", myGstin);
  return withFallback(
    () => call<NoticeExtraction>("/api/notice/extract", { method: "POST", body: fd }),
    async () => {
      await wait(900);
      // like the live API: the rules answer first (one detail still missing), the model fills it in
      return { ...mockNotice("asmt10-itc"), legal_name: null, extracted_by: "rules", model_pending: true };
    },
    false,
  );
}

// The model upgrade of an uploaded notice; null when it is unavailable, so the rules result stays.
export async function extractFileModel(file: File, myGstin = ""): Promise<NoticeExtraction | null> {
  const fd = new FormData();
  fd.append("file", file);
  if (myGstin) fd.append("my_gstin", myGstin);
  try {
    if (FORCE_MOCKS) {
      await wait(1200);
      return { ...mockNotice("asmt10-itc"), extracted_by: (modelMock as ModelInfo).model };
    }
    return await call<NoticeExtraction>("/api/notice/extract/model", { method: "POST", body: fd });
  } catch {
    return null;
  }
}

// The next pages of a scanned PDF, from page `start`; null when they could not be read.
export async function extractPages(file: File, start: number): Promise<{ text: string; pages_read: number } | null> {
  const fd = new FormData();
  fd.append("file", file);
  fd.append("start", String(start));
  try {
    return await call("/api/notice/extract/pages", { method: "POST", body: fd });
  } catch {
    return null;
  }
}

export async function extractTextModel(text: string, myGstin = ""): Promise<NoticeExtraction | null> {
  try {
    return await call<NoticeExtraction>("/api/notice/extract/model", json({ text, my_gstin: myGstin || undefined }));
  } catch {
    return null;
  }
}

export function explain(notice: NoticeExtraction, lang: Lang, sampleId?: string, live = false): Promise<Explanation> {
  // a live run never falls back to the recording: the point is to see the model answer
  if (live && !FORCE_MOCKS) return call<Explanation>("/api/notice/explain", json({ notice, lang, live: true }));
  return withFallback(
    () => call<Explanation>("/api/notice/explain", json({ notice, lang })),
    async () => {
      await wait(live ? 1200 : 350);
      const key = sampleId && explainAll[sampleId] ? sampleId : "asmt10-itc";
      const set = explainAll[key];
      const e = set[lang] ?? { ...set.en, lang, speech_lang: lang === "en" ? "en-IN" : `${lang}-IN` };
      // canned text carries the captured dates and plain amounts; show the notice's own date in "3 Jan 2027" style
      const map = e.deadline.date && notice.reply_due_date ? { [e.deadline.date]: notice.reply_due_date } : {};
      const was = e.deadline.date && notice.reply_due_date && e.deadline.date !== notice.reply_due_date ? fmtDate(e.deadline.date) : null;
      const fix = (s: string) => {
        const out = localizeText(s, map);
        return was ? out.split(was).join(fmtDate(notice.reply_due_date)) : out;
      };
      return {
        ...e,
        recorded: !!sampleId && !live,
        model: live ? "gemma-4-31b-it" : e.model,
        headline: fix(e.headline),
        what_it_means: fix(e.what_it_means),
        if_ignored: fix(e.if_ignored),
        steps: e.steps.map(fix),
        documents_needed: e.documents_needed.map(fix),
        deadline: { ...e.deadline, date: notice.reply_due_date, days_left: daysLeft(notice.reply_due_date), rule: e.deadline.rule && fix(e.deadline.rule) },
      };
    },
    !!sampleId,
    !!sampleId,
    true,
  );
}

const askAll = askMock as unknown as Record<string, Record<string, { answer: string; model: string }>>;

export function askNotice(notice: NoticeExtraction, question: string, lang: Lang, sampleId?: string, reconciliation?: Reconciliation): Promise<Answer> {
  return withFallback(
    () => call<Answer>("/api/notice/ask", json({ notice, question, lang, reconciliation })),
    async () => {
      await wait(700);
      const key = sampleId && askAll[sampleId] ? sampleId : "asmt10-itc";
      const set = explainAll[key].en;
      const hit = askAll[key][question.trim().toLowerCase()];
      const text = hit?.answer ?? "That is not stated in this notice. Please check with your CA.";
      const was = set.deadline.date && notice.reply_due_date ? fmtDate(set.deadline.date) : null;
      return { answer: was ? text.split(was).join(fmtDate(notice.reply_due_date)) : text, citations: set.citations, model: hit?.model ?? "rules", lang: "en" };
    },
    !!sampleId,
    !!sampleId,
    true,
  );
}

// beforeNotice: the check is made before any notice, so the supplier messages do not mention one
export function sampleReconcile(sampleId: string, beforeNotice = false): Promise<Reconciliation> {
  return withFallback(
    () => call<Reconciliation>("/api/reconcile", json({ sample_id: sampleId, ...(beforeNotice ? { before_notice: true } : {}) })),
    async () => {
      await wait(500);
      return reconMock as unknown as Reconciliation;
    },
    true,
    true,
  );
}

export function reconcileFiles(gstr2b: File[], register: File, noticeAmount?: number | null, beforeNotice = false): Promise<Reconciliation> {
  const fd = new FormData();
  gstr2b.forEach((f) => fd.append("gstr2b", f));
  fd.append("register", register);
  if (noticeAmount) fd.append("notice_amount", String(noticeAmount));
  if (beforeNotice) fd.append("before_notice", "1");
  return withFallback(
    () => call<Reconciliation>("/api/reconcile", { method: "POST", body: fd }),
    async () => {
      await wait(800);
      return reconMock as unknown as Reconciliation;
    },
    false,
  );
}

function mockDraft(notice: NoticeExtraction, recon: Reconciliation | null, t: Taxpayer, confirmations: string[]): ReplyDraft {
  const form = notice.reply_form ?? "Reply";
  const risk = recon?.rows.filter((r) => r.itc_at_risk > 0) ?? [];
  const lines = [
    `To,\nThe Proper Officer,\nGST Department`,
    `Subject: Reply to ${notice.form ?? "notice"} Ref. ${notice.reference_no ?? "-"} dated ${fmtDate(notice.issue_date)}`,
    `Respectfully, ${t.signatory ? `I, ${t.signatory}, on behalf of ` : "on behalf of "}${t.name || "the taxpayer"}${t.gstin ? ` (GSTIN ${t.gstin})` : ""}, ${t.address ? "of " + t.address + ", " : ""}we submit this reply to the above notice for ${notice.tax_period?.label ?? "the stated period"}.`,
  ];
  if (recon) {
    lines.push(
      `The notice alleges a discrepancy of ${inr(notice.amounts?.total)}. We reconciled our purchase register with GSTR-2B invoice by invoice (Annexure A). The reconciliation explains ${inr(recon.summary.explained_amount)} through ${risk.length} invoices: ${recon.summary.counts.missing_in_2b ?? 0} not yet reported by suppliers in GSTR-1, ${recon.summary.counts.amount_mismatch ?? 0} with a tax amount difference, ${recon.summary.counts.gstin_mismatch ?? 0} with a supplier GSTIN difference and ${recon.summary.counts.period_mismatch ?? 0} reported in a later period.`,
      [
        confirmations.includes("goods_received") ? "The goods were received and the invoices are genuine." : "We are verifying receipt of the goods and the invoices and will furnish proof.",
        confirmations.includes("suppliers_written") ? "We have written to each supplier asking them to file or amend their return." : "We are verifying this with each supplier and will furnish proof.",
        "We will reverse any ITC that remains unsupported, with interest, under the applicable provisions.",
      ].join(" "),
    );
  } else {
    lines.push(`We have examined the notice and submit our response with supporting documents.`);
  }
  lines.push(`We request that the proceedings be dropped on the basis of the above submission. We also request a personal hearing under section 75(4) of the CGST Act, 2017, before any adverse decision is taken.`, `Yours faithfully,\n${t.signatory || t.name || "Authorised signatory"}`);
  return {
    form,
    subject: `Reply to ${notice.form ?? "notice"} ${notice.reference_no ?? ""}`.trim(),
    body: lines.join("\n\n"),
    annexures: recon ? ["Annexure A: invoice-wise reconciliation"] : [],
    citations: [{ label: "Section 61, CGST Act", url: "https://www.indiacode.nic.in/" }],
    disclaimer: "Draft for review with your CA before filing.",
  };
}

export function draftReply(
  notice: NoticeExtraction, reconciliation: Reconciliation | null, taxpayer: Taxpayer, lang: Lang, confirmations: string[] = [], sampleId?: string,
): Promise<ReplyDraft> {
  return withFallback(
    () => call<ReplyDraft>("/api/reply/draft", json({ notice, reconciliation, taxpayer, lang, confirmations })),
    async () => {
      await wait(500);
      return mockDraft(notice, reconciliation, taxpayer, confirmations);
    },
    !!sampleId,
    !!sampleId,
    true,
  );
}

export async function replyPdf(draft: ReplyDraft, reconciliation: Reconciliation | null, sampleId?: string): Promise<Blob> {
  const mock = async () => {
    const rows = (reconciliation?.rows ?? []).filter((r) => r.status !== "matched");
    const annex = rows.length
      ? "\n\nAnnexure A\n" + rows.map((r) => `${r.invoice_no} | ${r.supplier_name} | ${r.status} | ${inr(r.itc_at_risk)}`).join("\n")
      : "";
    return makePdf(`${draft.subject}\n\n${draft.body}${annex}\n\n${draft.disclaimer}`);
  };
  if (FORCE_MOCKS) return mock();
  try {
    const res = await fetch(BASE + "/api/reply/pdf", json({ ...draft, reconciliation }));
    if (!res.ok) {
      const j = await res.json().catch(() => null);
      throw new ApiError(tNow(j?.error?.code === "unsupported_script" ? "errScript" : "errPdf"), res.status >= 500 ? "server" : "client", j?.error?.code ?? "");
    }
    return await res.blob();
  } catch (e) {
    if (e instanceof ApiError) throw e;
    // a sample can still print from the recording; an own notice needs the real service
    if (sampleId) return mock();
    throw new ApiError(tNow("errNetwork"), "network");
  }
}

export function outwardSample(id = "outward-short"): Promise<OutwardResult> {
  return withFallback(
    () => call<OutwardResult>("/api/reconcile/outward", json({ sample_id: id })),
    async () => {
      await wait(500);
      return outwardMock as unknown as OutwardResult;
    },
    true,
    true,
  );
}

export function outwardFiles(gstr1: File, gstr3b: File): Promise<OutwardResult> {
  const fd = new FormData();
  fd.append("gstr1", gstr1);
  fd.append("gstr3b", gstr3b);
  return withFallback(
    () => call<OutwardResult>("/api/reconcile/outward", { method: "POST", body: fd }),
    async () => {
      await wait(800);
      return outwardMock as unknown as OutwardResult;
    },
    false,
  );
}

const TEMPLATE = "Period,Taxable value,IGST,CGST,SGST,Cess\n2025-04,500000,0,45000,45000,0\n2025-05,520000,36000,28800,28800,0\n";

export async function outwardTemplate(): Promise<string> {
  if (FORCE_MOCKS) return TEMPLATE;
  try {
    const res = await fetch(BASE + "/api/reconcile/outward/template");
    if (!res.ok) throw new Error();
    return await res.text();
  } catch {
    return TEMPLATE;
  }
}

export function getModel(): Promise<ModelInfo> {
  return withFallback(() => call<ModelInfo>("/api/model"), () => modelMock as ModelInfo);
}

export function getReaders(): Promise<ReaderCompare> {
  return withFallback(() => call<ReaderCompare>("/api/readers"), () => readersMock as ReaderCompare);
}
