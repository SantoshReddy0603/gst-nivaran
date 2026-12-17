import type { Reconciliation, ReplyDraft, StoredNotice, SupplierSummary } from "./types";
import { reconCsv } from "./csv";
import { replyPdf } from "./api";
import { fmtDate, inr, titleCase } from "./utils";

export type Tone = "polite" | "firm";

export function supplierMessage(sp: SupplierSummary, tone: Tone = "polite", lang: "en" | "hi" = "en"): string {
  // the portal gives names in capitals; the message reads better with the same title case as the list
  return (sp.messages?.[lang]?.[tone] ?? sp.message).split(sp.name).join(titleCase(sp.name));
}

export function supplierMessages(r: Reconciliation, tone: Tone = "polite", lang: "en" | "hi" = "en"): string {
  return r.suppliers.map((sp) => `To: ${titleCase(sp.name)} (${sp.gstin})\n\n${supplierMessage(sp, tone, lang)}`).join("\n\n------------------------------\n\n");
}

const slug = (s: string | null | undefined) => (s ?? "").replace(/[^A-Za-z0-9]+/g, "-").replace(/^-|-$/g, "");

function readme(rec: StoredNotice, files: string[]): string {
  const n = rec.notice;
  const a = n.amounts;
  const lines = [
    `GST Nivaran: pack for your CA`,
    ``,
    `Notice: ${n.form ?? "-"} ${n.form_title ?? ""}`.trim(),
    `Reference no.: ${n.reference_no ?? "-"}`,
    `Taxpayer: ${n.legal_name ?? "-"} (GSTIN ${n.gstin ?? "-"})`,
    `Tax period: ${n.tax_period?.label ?? "-"}`,
    `Issued on: ${fmtDate(n.issue_date)}`,
    `Reply due: ${fmtDate(n.reply_due_date)}`,
    `Amounts in the notice: tax ${inr(a?.tax)}, interest ${inr(a?.interest)}, penalty ${inr(a?.penalty)}, total ${inr(a?.total)}`,
  ];
  const s = rec.reconciliation?.summary;
  if (s) lines.push(`Reconciliation: ${inr(s.explained_amount)} of ${inr(s.notice_amount)} explained, ${inr(s.excess_itc)} excess ITC found`);
  lines.push(``, `Files:`, ...files.map((f) => `- ${f}`), ``, `This is a draft for review with your CA before filing. It is guidance, not legal advice.`);
  return lines.join("\n");
}

// Builds the zip in the browser; nothing is uploaded.
export async function buildCaPack(rec: StoredNotice, draft: ReplyDraft): Promise<{ name: string; blob: Blob }> {
  const { default: JSZip } = await import("jszip");
  const zip = new JSZip();
  const recon = rec.reconciliation ?? null;
  const files = [`reply-${draft.form}.pdf`];
  zip.file(files[0], await replyPdf(draft, recon, rec.sampleId));
  if (recon) {
    const issues = { ...recon, rows: recon.rows.filter((x) => x.status !== "matched") };
    zip.file("mismatches.csv", reconCsv(issues));
    files.push("mismatches.csv");
    if (recon.suppliers.length) {
      zip.file("supplier-messages.txt", supplierMessages(recon));
      files.push("supplier-messages.txt");
    }
  }
  zip.file("README.txt", readme(rec, files));
  const name = `gst-nivaran-${slug(rec.notice.form) || "notice"}-${slug(rec.notice.reference_no) || rec.id}.zip`;
  return { name, blob: await zip.generateAsync({ type: "blob" }) };
}
