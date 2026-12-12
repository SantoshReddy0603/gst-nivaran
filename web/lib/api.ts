import type {
  Answer, Explanation, Lang, ModelInfo, NoticeExtraction, OutwardResult, Reconciliation, ReplyDraft, Sample, Taxpayer,
} from "./types";
import { daysLeft, fmtDate, inr, isoToday, localizeText } from "./utils";
import { makePdf } from "./mockpdf";
import samplesMock from "../mocks/samples.json";
import explainMock from "../mocks/explain.json";
import askMock from "../mocks/ask.json";
import modelMock from "../mocks/model.json";
import reconMock from "../mocks/reconciliation-asmt10-itc.json";
import n1 from "../mocks/notice-asmt10-itc.json";
import n2 from "../mocks/notice-drc01a-itc.json";
import n3 from "../mocks/notice-reg17-nonfiling.json";
import outwardMock from "../mocks/outward.json";
import n4 from "../mocks/notice-drc01-scn.json";
import n5 from "../mocks/notice-drc01c-itc.json";
import n6 from "../mocks/notice-drc01b-outward.json";

const BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
const FORCE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "1";

export class ApiError extends Error {}

const noticeMocks: Record<string, NoticeExtraction> = {
  "asmt10-itc": n1 as unknown as NoticeExtraction,
  "drc01a-itc": n2 as unknown as NoticeExtraction,
  "reg17-nonfiling": n3 as unknown as NoticeExtraction,
  "drc01-scn": n4 as unknown as NoticeExtraction,
  "drc01c-itc": n5 as unknown as NoticeExtraction,
  "drc01b-outward": n6 as unknown as NoticeExtraction,
};
const explainAll = explainMock as unknown as Record<string, Record<string, Explanation>>;

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, init);
  } catch {
    throw new ApiError("Could not reach the server. Check your connection and try again.");
  }
  if (!res.ok) {
    let msg = res.status === 413
      ? "The upload is too large. Keep the files under 4 MB in total and try again."
      : `Request failed (${res.status}).`;
    try {
      const j = await res.json();
      if (j?.error?.message) msg = j.error.message;
      const friendly: Record<string, string> = {
        empty_file: "That file is empty. Please choose the file again.",
        missing_file: "Please choose both the GSTR-1 and the GSTR-3B file.",
        bad_register: "We could not read the purchase register. Please upload it as .xlsx or .csv.",
        empty_register: "The purchase register has a header but no invoice rows. Please check the file.",
      };
      if (friendly[j?.error?.code]) msg = friendly[j.error.code];
      if (j?.error?.code === "ocr_unavailable") msg = "Reading photos is not available right now. Please upload the notice as a PDF instead.";
    } catch {}
    throw new ApiError(msg);
  }
  return res.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

// Real call first; the mock answers when mocks are forced or the API is unreachable.
async function withFallback<T>(real: () => Promise<T>, mock: () => T | Promise<T>, allowMock = true): Promise<T> {
  if (FORCE_MOCKS) return mock();
  try {
    return await real();
  } catch (e) {
    if (allowMock && e instanceof ApiError && /Could not reach/.test(e.message)) return mock();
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
  );
}

export function extractFile(file: File): Promise<NoticeExtraction> {
  const fd = new FormData();
  fd.append("file", file);
  return withFallback(
    () => call<NoticeExtraction>("/api/notice/extract", { method: "POST", body: fd }),
    async () => {
      await wait(900);
      return mockNotice("asmt10-itc");
    },
    false,
  );
}

export function explain(notice: NoticeExtraction, lang: Lang, sampleId?: string): Promise<Explanation> {
  return withFallback(
    () => call<Explanation>("/api/notice/explain", json({ notice, lang })),
    async () => {
      await wait();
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
        headline: fix(e.headline),
        what_it_means: fix(e.what_it_means),
        if_ignored: fix(e.if_ignored),
        steps: e.steps.map(fix),
        documents_needed: e.documents_needed.map(fix),
        deadline: { ...e.deadline, date: notice.reply_due_date, days_left: daysLeft(notice.reply_due_date), rule: e.deadline.rule && fix(e.deadline.rule) },
      };
    },
  );
}

const askAll = askMock as unknown as Record<string, Record<string, string>>;

export function askNotice(notice: NoticeExtraction, question: string, lang: Lang, sampleId?: string): Promise<Answer> {
  return withFallback(
    () => call<Answer>("/api/notice/ask", json({ notice, question, lang })),
    async () => {
      await wait(700);
      const key = sampleId && askAll[sampleId] ? sampleId : "asmt10-itc";
      const set = explainAll[key].en;
      const text = askAll[key][question.trim().toLowerCase()] ?? "That is not stated in this notice. Please check with your CA.";
      const was = set.deadline.date && notice.reply_due_date ? fmtDate(set.deadline.date) : null;
      return { answer: was ? text.split(was).join(fmtDate(notice.reply_due_date)) : text, citations: set.citations, model: "rules" };
    },
  );
}

export function sampleReconcile(sampleId: string): Promise<Reconciliation> {
  return withFallback(
    () => call<Reconciliation>("/api/reconcile", json({ sample_id: sampleId })),
    async () => {
      await wait(500);
      return reconMock as unknown as Reconciliation;
    },
  );
}

export function reconcileFiles(gstr2b: File[], register: File, noticeAmount?: number | null): Promise<Reconciliation> {
  const fd = new FormData();
  gstr2b.forEach((f) => fd.append("gstr2b", f));
  fd.append("register", register);
  if (noticeAmount) fd.append("notice_amount", String(noticeAmount));
  return withFallback(
    () => call<Reconciliation>("/api/reconcile", { method: "POST", body: fd }),
    async () => {
      await wait(800);
      return reconMock as unknown as Reconciliation;
    },
    false,
  );
}

function mockDraft(notice: NoticeExtraction, recon: Reconciliation | null, t: Taxpayer): ReplyDraft {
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
      `We have written to the suppliers to report these invoices. We will reverse any ITC that remains unsupported, with interest, under the applicable provisions.`,
    );
  } else {
    lines.push(`We have examined the notice and submit our response with supporting documents.`);
  }
  lines.push(`We request that the proceedings be dropped on the basis of the above submission and that a personal hearing be allowed if needed.`, `Yours faithfully,\n${t.signatory || t.name || "Authorised signatory"}`);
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
  notice: NoticeExtraction, reconciliation: Reconciliation | null, taxpayer: Taxpayer, lang: Lang,
): Promise<ReplyDraft> {
  return withFallback(
    () => call<ReplyDraft>("/api/reply/draft", json({ notice, reconciliation, taxpayer, lang })),
    async () => {
      await wait(500);
      return mockDraft(notice, reconciliation, taxpayer);
    },
  );
}

export async function replyPdf(draft: ReplyDraft, reconciliation: Reconciliation | null): Promise<Blob> {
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
    if (!res.ok) throw new ApiError("Could not create the PDF. Please try again.");
    return await res.blob();
  } catch (e) {
    if (e instanceof ApiError) throw e;
    return mock();
  }
}

export function outwardSample(id = "outward-short"): Promise<OutwardResult> {
  return withFallback(
    () => call<OutwardResult>("/api/reconcile/outward", json({ sample_id: id })),
    async () => {
      await wait(500);
      return outwardMock as unknown as OutwardResult;
    },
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
