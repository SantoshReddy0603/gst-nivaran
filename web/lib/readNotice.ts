import { extractFile, extractFileModel, extractPages, extractTextModel } from "./api";
import { checkSize, prepareUpload } from "./image";
import { getMyGstin, updateNotice } from "./store";
import type { NoticeExtraction } from "./types";

// how many of the notice's details are filled in
const filled = (n: NoticeExtraction) =>
  [n.form, n.gstin, n.legal_name, n.reference_no, n.issue_date, n.reply_due_date, n.tax_period, n.reply_form, n.amounts]
    .filter(Boolean).length + (n.sections.length ? 1 : 0) + (n.discrepancies.length ? 1 : 0);

// Runs after the page has moved on: swaps the model's result into the saved notice, or keeps the rules result.
async function upgrade(id: string, rules: NoticeExtraction, file: File) {
  const m = await extractFileModel(file, getMyGstin());
  if (!m) return updateNotice(id, { notice: { ...rules, model_pending: false }, ai: { state: "failed", added: 0 } });
  const added = Math.max(0, filled(m) - filled(rules));
  // new details change what the explanation says, so it is fetched again
  updateNotice(id, { notice: { ...m, model_pending: false }, ai: { state: "done", added }, ...(added ? { explanations: {} } : {}) });
}

const SCAN_STEP = 2; // pages the API reads in one call
const SCAN_MAX = 8;
const morePages = (n: NoticeExtraction) => n.pages_total != null && n.pages_read != null && Math.min(n.pages_total, SCAN_MAX) > SCAN_STEP;

// A long scan: the notice opens from its first two pages, the rest are read here and then used together.
async function readRest(id: string, first: NoticeExtraction, file: File) {
  const last = Math.min(first.pages_total ?? 0, SCAN_MAX);
  let text = first.raw_text ?? "";
  let read = first.pages_read ?? 0;
  for (let start = SCAN_STEP + 1; start <= last; start += SCAN_STEP) {
    const more = await extractPages(file, start);
    if (!more) break;
    text += `\n\n${more.text}`;
    read += more.pages_read;
    updateNotice(id, { notice: { ...first, pages_read: read, model_pending: true } });
  }
  const all = read > (first.pages_read ?? 0) ? await extractTextModel(text, getMyGstin()) : null;
  if (!all) return updateNotice(id, { notice: { ...first, model_pending: false }, ai: { state: "failed", added: 0 } });
  const added = Math.max(0, filled(all) - filled(first));
  updateNotice(id, {
    notice: { ...all, pages_read: read, pages_total: first.pages_total, model_pending: false },
    ai: { state: "done", added }, explanations: {},
  });
}

export interface ReadResult { notice: NoticeExtraction; file: File }

// The quick first read of a file; finishRead() then fills in the rest in the background.
export async function readFile(f: File): Promise<ReadResult> {
  const file = await prepareUpload(f);
  checkSize([file]);
  const got = await extractFile(file, getMyGstin());
  return { file, notice: morePages(got) ? { ...got, model_pending: true } : got };
}

export async function finishRead(id: string, { notice, file }: ReadResult): Promise<void> {
  if (morePages(notice)) await readRest(id, notice, file);
  else if (notice.model_pending) await upgrade(id, notice, file);
}
