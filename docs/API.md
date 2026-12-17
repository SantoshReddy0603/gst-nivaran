# GST Nivaran API

Base URL: `NEXT_PUBLIC_API_URL` (local: `http://localhost:8000`). All JSON bodies are UTF-8. Dates are ISO `YYYY-MM-DD`. Money is in rupees as numbers (two decimals). The API is stateless: nothing a user uploads is stored.

Errors always look like `{"error": {"code": "string", "message": "human readable"}}` with a 4xx/5xx status.
Codes added for uploads: `empty_file` (empty upload), `bad_register` (not a readable .xlsx/.csv), `empty_register` (header but no invoice rows), `ocr_unavailable`, `file_too_large`, `unsupported_file`, `bad_pdf`, `bad_columns`, `unsupported_script` (422 on `/api/reply/pdf`: the PDF has fonts for English and the Indian scripts of the app, not for other scripts or emoji), `too_many_rows` (413, over 200,000 rows in a sheet).
Limits: notice file 4 MB, other uploads 10 MB each, whole request 40 MB, pasted notice text 200,000 characters, unpacked .xlsx 80 MB. On Vercel the platform rejects any request body over
4.5 MB with its own 413 before the API runs; the web app shows a clear message for it.

CORS: allowed origins are `http://localhost:3000`, `http://127.0.0.1:3000`, `http://localhost:3001` and this project's Vercel URLs (regex `https://gst-nivaran[a-z0-9-]*\.vercel\.app`); methods GET, POST, OPTIONS. Set `GST_CORS_ORIGINS` (comma separated) and `GST_CORS_REGEX` on the server to change them.

Cost guard (only when a model key is set; without one nothing costs anything): the routes that can call the model (`/api/notice/extract/model`, `/api/notice/explain`, `/api/notice/ask`, `/api/notice/extract/pages`, and photo uploads to `/api/notice/extract`) allow `GST_RATE_MAX` calls (default 60) per IP in `GST_RATE_WINDOW` seconds (default 600), then answer 429 `rate_limited`. The IP is the first `X-Forwarded-For` entry, else the socket address. `GST_MODEL_DAILY_MAX` (default 1000, `0` for no cap) is the number of model calls the server makes per UTC day; after it, every route answers from the rules, with the same response shapes. Both counters live in memory, per server instance, unless a shared store is set: with `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN` (or `KV_REST_API_URL` and `KV_REST_API_TOKEN`, the names Vercel uses) all instances share one count. The store gets a hash of the IP and a number, nothing else; if it does not answer within 1.5 s the server counts in memory. Unexpected errors and failed model calls are logged (`gst` logger, with traceback); notice text and the key are never logged.

## GET /api/health
`{"status": "ok", "version": "1.0.0", "model": "string"}`

## GET /api/samples
List of built-in sample cases (all marked SAMPLE, fake GSTINs).
```json
[{"id": "asmt10-itc", "title": "ASMT-10: ITC mismatch FY 2024-25", "form": "ASMT-10", "has_reconciliation": true, "has_outward": false}]
```
Built-in samples: `asmt10-itc` (with reconciliation files), `drc01a-itc`, `reg17-nonfiling`, `drc01-scn` (DRC-01 show cause notice, no reconciliation files), `drc01c-itc` (DRC-01C under Rule 88D; reuses the ASMT-10 reconciliation files, so `has_reconciliation` is true and `POST /api/reconcile` accepts its id), `drc01b-outward` (DRC-01B under Rule 88C; `has_outward` is true and `POST /api/reconcile/outward` accepts its id, same data as `outward-short`).
`has_outward` (boolean) is an additive field on every entry. All sample notices carry the SAMPLE watermark and fake GSTINs.

## GET /api/samples/{id}/files/{name}
Downloads a sample file. `name` is one of `notice.pdf`, `gstr2b.json`, `purchase_register.xlsx`.

## POST /api/notice/extract
Either `multipart/form-data` with `file` (PDF, JPG, PNG, max 4 MB), or JSON `{"sample_id": "asmt10-itc"}` or `{"text": "..."}`.
Answers at once from the rules (no model call) for PDFs and pasted text; `model_pending` is `true` when a model is configured and `POST /api/notice/extract/model` can add to the result. Photos need the OCR model, so they are answered in one call (`model_pending` `false`). Sample ids and the sample PDFs are always rules only.
Returns `NoticeExtraction`:
```json
{
  "form": "ASMT-10",
  "form_title": "Notice for intimating discrepancies in the return after scrutiny",
  "severity": "scrutiny",
  "gstin": "29ABCDE1234F1Z5",
  "legal_name": "SAMPLE TRADERS",
  "reference_no": "ZD2905250012345",
  "issue_date": "2025-11-20",
  "reply_due_date": "2025-12-20",
  "tax_period": {"from": "2024-04-01", "to": "2025-03-31", "label": "FY 2024-25"},
  "sections": ["Section 61", "Rule 99"],
  "amounts": {"tax": 84250.0, "interest": null, "penalty": null, "total": 84250.0,
              "by_head": {"igst": 50000.0, "cgst": 17125.0, "sgst": 17125.0, "cess": 0.0}},
  "discrepancies": [{"description": "ITC claimed in GSTR-3B exceeds ITC available in GSTR-2B", "amount": 84250.0}],
  "reply_form": "ASMT-11",
  "confidence": 0.93,
  "extracted_by": "model-id or rules",
  "model_pending": false,
  "raw_text": "first 4000 chars of the notice text"
}
```
`severity` is one of `scrutiny`, `pre_demand`, `demand`, `cancellation`, `compliance`. Unknown fields are `null`.
`amounts.interest` and `amounts.penalty` are `null` when the notice does not state them (they used to come back as `0`); clients show "Not stated". `amounts.total` is the stated total, or the sum of the stated parts. Forms DRC-01B and DRC-01C are recognised (reply due 7 days from the issue date when the notice does not say). When the notice gives no reply date, `reply_due_date` is the issue date plus the form's time limit.

Added checks on the same result:
- `my_gstin` (optional form field or JSON key): the taxpayer's own GSTIN, used by the authenticity check.
- `authenticity`: `{"level": "green|amber|red", "checks": [{"id", "level", "evidence": [{"word", "context"}]}], "portal_path", "verify_rfn_url", "citations"}`. Check ids: `gstin_valid`, `gstin_mine`, `form_content`, `din_rfn`, `payment`, `threats`. It also runs on text read from scanned PDFs and photos.
- `time_limit`: `{"status": "ok|barred|ask_ca", "section", "fy", "order_deadline", "notice_deadline", "extended", "reason", "citation", "ground"}` or `null`. Sections 73, 74 and 74A with the Section 168A extensions; where a limit cannot be confirmed the status is `ask_ca`.
- `ladder`: for DRC-07 only, `{"issue_date", "disputed_tax", "appeal_by", "appeal_condonable_to", "rectify_by", "pre_deposit", "capped", "cap_note", "citations"}`. The pre-deposit is 10 percent of the disputed tax, with the central tax part capped at Rs 20 crore; the State and IGST caps are not checked. Dates count from the order date, not the date it was communicated.
- A scanned PDF (no text layer) is rendered to images of its first 2 pages, which the OCR model reads. `pages_read` and `pages_total` (integers, `null` for anything but a scanned PDF) say how much was read, and `raw_text` holds the whole text of those pages. The model is sent the first 4,500 and last 1,500 characters of long notices.

## POST /api/notice/extract/model
Same input as `/api/notice/extract`; returns the rules result merged with the model's (the model fills gaps and amounts are cross-checked), `model_pending` `false`. If the model is off, over its limit or fails, the rules result comes back unchanged, so `extracted_by` shows which one answered. The web app calls it in the background after an uploaded notice is shown and swaps the result in with a small note.

## POST /api/notice/extract/pages
Multipart `file` (the same scanned PDF) and `start` (page number from 1, at most 8; default 3). Reads the next 2 pages and returns `{"text": "...", "pages_read": 2, "pages_total": 6}`. The web app calls it in the background until 8 pages are read, then sends the joined text to `/api/notice/extract/model` as `{"text": "..."}`. Two pages a call keeps each request inside the 30 s a Vercel function may run.

## POST /api/notice/explain
Body: `{"notice": NoticeExtraction, "lang": "hi", "live": false}`. `lang` is one of `en, hi, kn, ta, te, mr, gu, bn`. `live: true` skips the stored text of a built-in sample and asks the model now. `recorded` in the answer is `true` when the text came from that store.
Returns:
```json
{
  "lang": "hi",
  "headline": "one line in the chosen language",
  "what_it_means": "2-4 sentences",
  "if_ignored": "1-2 sentences",
  "steps": ["step 1", "step 2"],
  "documents_needed": ["GSTR-2B for Apr 2024 - Mar 2025", "Purchase register"],
  "deadline": {"date": "2025-12-20", "days_left": 9, "rule": "30 days from service of notice", "estimated": false, "from_issue": true},
  "citations": [{"label": "Section 61, CGST Act", "url": "https://..."}],
  "speech_lang": "hi-IN"
}
```
`deadline.estimated` is `true` for working-day deadlines (public holidays are not excluded). `deadline.from_issue` is `true` when the date is counted from the issue date; a notice received later may have a later date. DRC-07 has an explanation of the appeal (APL-01), pre-deposit and Section 161 steps in English and Hindi; other languages fall back to English.

## POST /api/reconcile
`multipart/form-data`: `gstr2b` (GSTR-2B `.json` or `.xlsx`, can repeat for many months), `register` (`.xlsx` or `.csv`), optional `notice_amount` (number), optional `period_from` and `period_to` (dates). Or JSON `{"sample_id": "asmt10-itc"}`. With `before_notice` (`1` in the form, `true` in JSON) the supplier messages do not mention a notice.
GSTR-2B JSON and Excel are read with credit notes (`cdnr`, `cdnra`, reducing ITC), amendments (`b2ba`, replacing the original), and `isd` and `impg` lines, which are listed in `not_checked` and not matched. Money is held in integer paise, so screen, PDF and CSV agree to the paisa. A 5,000-line register reconciles in under 3 seconds.
Extra fields: each row has `doc_type` (`cn`, `dn` or absent) and `ims` (`{"action": "accept|pending|reject_or_pending|none", "reason"}`); the result has `ims` (`{"counts", "line", "note", "citation"}`) and `not_checked`. Supplier cards are grouped by PAN: `gstin` (main), `gstins`, `risk` by rupee share (`risk_share` is the share of claimed tax at risk), and `messages` (`{"en"|"hi": {"polite"|"firm": text}}`; `message` is the polite English one), with Indian digit grouping.
Returns `Reconciliation`:
```json
{
  "summary": {
    "books_count": 142, "gstr2b_count": 131,
    "counts": {"matched": 120, "missing_in_2b": 9, "missing_in_books": 2, "amount_mismatch": 3, "gstin_mismatch": 1, "period_mismatch": 1},
    "itc_books": {"igst": 0, "cgst": 0, "sgst": 0, "cess": 0, "total": 0},
    "itc_2b": {"igst": 0, "cgst": 0, "sgst": 0, "cess": 0, "total": 0},
    "excess_itc": 84250.0,
    "excess_by_head": {"igst": 50000.0, "cgst": 17125.0, "sgst": 17125.0, "cess": 0.0},
    "period": {"from": "2024-04-01", "to": "2025-03-31"},
    "notice_amount": 84250.0,
    "explained_amount": 84250.0
  },
  "rows": [{
    "status": "missing_in_2b",
    "supplier_gstin": "27AAACX1234B1Z2", "supplier_name": "SAMPLE SUPPLIER",
    "invoice_no": "INV/24-25/0091", "invoice_date": "2024-08-14",
    "books": {"taxable": 100000.0, "igst": 18000.0, "cgst": 0, "sgst": 0, "cess": 0},
    "gstr2b": null,
    "gstr2b_gstin": null,
    "itc_at_risk": 18000.0,
    "note": "Supplier has not reported this invoice in GSTR-1"
  }],
  "suppliers": [{"gstin": "27AAACX1234B1Z2", "name": "SAMPLE SUPPLIER", "invoices": 3, "itc_at_risk": 41000.0,
                 "message": "ready-to-send WhatsApp text in English"}]
}
```
Additive fields (older clients can ignore them):
- `interest` (Section 50(3) interest on the ITC at risk, always present):
```json
"interest": {
  "as_of": "2026-12-13",
  "rate": 18.0,
  "basis": "claim_period",
  "lines": [{"supplier_gstin": "27AAACX1234B1Z2", "invoice_no": "INV/24-25/0091", "invoice_date": "2024-08-14",
             "itc_at_risk": 18000.0, "due_date": "2024-10-20", "days": 784, "basis": "claim_period", "interest": 6969.0}],
  "totals": {"itc_at_risk": 84250.0, "interest": 0.0},
  "pay_later": {"days": 30, "extra": 0.0},
  "note": "plain-language note on the rate and the start date",
  "citation": {"label": "Section 50, CGST Act", "url": "https://..."}
}
```
Interest per invoice = ITC at risk x rate x days / 365, to `as_of` (today, IST). The rate is read from `api/kb/facts.json` (18 percent under Section 50(3)). Interest applies only if the wrongly availed ITC was also used to pay tax, so the figure is an upper estimate. Rule 88B(3) counts it from the date of utilisation; the estimate starts at the GSTR-3B due date (the 20th of the next month) of the month the register shows the ITC was claimed (`basis` `claim_period`), or of the invoice month when the register has no claim period (`invoice_month`); the top-level `basis` is `mixed` when both occur. One line per row with `itc_at_risk` above zero and an invoice date. `pay_later` is the extra interest if the amount is paid `days` (30) days from today instead of today. Interest is an estimate for planning, not a computed liability. Rows also carry `claim_period` (`YYYY-MM`) when the register has one.
- `suppliers[]` entries gain `invoices_total` (all this supplier's invoices in the register), `risk_share` (flagged invoices / `invoices_total`, 0 to 1) and `risk` (`high` at 50 percent or more, `medium` at 20 percent or more, else `low`).
- Section 16(4) check, only when the register has a column for the return period in which ITC was claimed (headers such as "ITC claimed period", "GSTR-3B period", "Claim month"; a month like `2025-12`, `Dec-2025` or `122025`): a row whose ITC was claimed after the October return of the year that follows the invoice's financial year (the last return that can be filed before the 30 November cut-off) gets `"late_claim": {"claimed_in": "2025-12", "last_period": "2025-10"}`, and `summary.late_claims` is `{"count": 2, "itc": 12000.0}`. Without that column neither field is present.

`gstr2b_gstin` is set for `gstin_mismatch` rows (the GSTIN the supplier reported). `status` is one of `matched`, `missing_in_2b`, `missing_in_books`, `amount_mismatch`, `gstin_mismatch`, `period_mismatch`.

## POST /api/reconcile/outward
Optional. Compares the tax declared in GSTR-1 with the tax paid in GSTR-3B, month by month and head by head (a common cause of ASMT-10, DRC-01B and DRC-01 notices for short payment of output tax).
Input, one of:
- `multipart/form-data` with `gstr1` and `gstr3b`, each a `.csv`, `.xlsx` or `.json` monthly summary.
- JSON `{"gstr1": [row, ...], "gstr3b": [row, ...]}` where a row is `{"period": "2025-04", "taxable": 0, "igst": 0, "cgst": 0, "sgst": 0, "cess": 0}`.
- JSON `{"sample_id": "outward-short"}` or `{"sample_id": "drc01b-outward"}` (SAMPLE data: GSTR-1 CSV and GSTR-3B Excel, Apr to Sep 2025).

Tables need a title-tolerant header row with `Period` (or Month) and any of Taxable value, IGST, CGST, SGST, Cess. Period can be `2025-04`, `042025` or `Apr-2025`; repeated months are added up. `GET /api/reconcile/outward/template` returns a CSV template. Official GSTR-1 and GSTR-3B downloads are not read; copy the monthly totals into the template.
Returns:
```json
{
  "summary": {"months": 6, "short_paid_months": 2, "short_paid_total": 36000.0,
              "short_paid_by_head": {"igst": 18000.0, "cgst": 9000.0, "sgst": 9000.0, "cess": 0.0},
              "excess_paid_total": 1000.0, "gstr1_total": 0.0, "gstr3b_total": 0.0},
  "rows": [{"period": "2025-07",
            "gstr1": {"taxable": 910000.0, "igst": 90000.0, "cgst": 36900.0, "sgst": 36900.0, "cess": 0.0, "total": 163800.0},
            "gstr3b": {"taxable": 910000.0, "igst": 72000.0, "cgst": 36900.0, "sgst": 36900.0, "cess": 0.0, "total": 145800.0},
            "difference": {"igst": 18000.0, "cgst": 0.0, "sgst": 0.0, "cess": 0.0, "total": 18000.0},
            "status": "short_paid", "note": "Tax declared in GSTR-1 is more than tax paid in GSTR-3B."}],
  "next_steps": ["plain-language steps from the knowledge base"],
  "citations": [{"label": "Section 50 interest", "url": "https://..."}]
}
```
`difference` is GSTR-1 minus GSTR-3B. `status` is `short_paid`, `excess_paid` or `matched` (within Rs 1). `short_paid_total` adds only the short-paid months; an excess in another month is not netted off. Errors: `missing_file` (400), `bad_columns` (422), `bad_outward` (422), `empty_file` (422).

## POST /api/notice/ask
Body: `{"notice": NoticeExtraction, "question": "...", "lang": "en"}`. Returns `{"answer": "...", "citations": [...], "model": "...", "lang": "en"}`. A model answer (or a stored sample answer) is in the asked language; the built-in rules answer in English only, so `lang` is `"en"` and `model` is `"rules"` then. A model answer is used only if every number and section or rule number in it also appears in the notice or the knowledge-base text given to the model.

## POST /api/reply/draft
Body: `{"notice": NoticeExtraction, "reconciliation": Reconciliation | null, "taxpayer": {"name": "", "gstin": "", "address": "", "signatory": ""}, "lang": "en", "confirmations": []}`.
`confirmations` lists the facts the taxpayer has confirmed: `goods_received` (goods were received and the invoices are genuine), `suppliers_written` (the taxpayer has written to each supplier), `default_unintentional` (REG-17: the default was unintentional). The draft states a fact only when it is listed; otherwise it says the taxpayer is verifying it and will furnish proof. The prayer always asks for a personal hearing under Section 75(4). When the reconciliation has a late claim under Section 16(4), the draft makes no promise to re-avail the ITC.
Returns `{"form": "ASMT-11", "subject": "...", "body": "plain text with paragraphs", "annexures": ["Annexure A: invoice-wise reconciliation"], "citations": [...], "disclaimer": "Draft for review with your CA before filing."}`

`authenticity.level` red needs `"verified_on_portal"` in `confirmations`; otherwise the answer is `409` with code `notice_unverified`. DRC-07 is an order, so a reply draft answers `422` with code `draft_unsupported` (the explanation gives the appeal and rectification steps instead).

## POST /api/reply/pdf
Body: the `/api/reply/draft` response plus `reconciliation` (optional). Returns `application/pdf` (reply letter + annexure table).

## GET /api/readers
Recorded results of five readers on the same held-out notices, no model call: `{"n_eval": 60, "fields": [...], "notices": [{"id", "form", "reference"}], "readers": [{"key", "label", "field_acc_60", "items": [{"id", "values", "ok", "right", "of"}]}]}`. `ok` marks each wrong field. A reader without a recorded file is left out.

## GET /api/model
How the extraction model was built and how it scores: `{"model": "...", "base_model": "...", "train_rows": 1495, "eval": [{"name": "...", "form_acc": 1.0, "field_acc": 0.763, "latency_ms": 3770}], "adaption": {"dataset_id": "...", "win_rate": 0.683}}`.
Optional additions (older clients can ignore them): `served` (string, what answers live requests), `eval_set` (`{n, file, latency, field_acc_note}`), `datasets` (`[{id, role, rows}]`), `finetune` (`{tool, run_id, base, method, dataset_id, best_win_rate_vs_base, served_live, note}`), `pipeline` (list of step strings).
Corrections in this version (no mixed fields): the live model is `gemma-4-31b-it` through the private Adaption stack `stack/gst-nivaran` (no web tools, memory off) with two few-shot examples per form and no training rows, so `train_rows` is `0` and `adaption` is `{"dataset_id": "..."}` (the 120-row seed dataset the few-shot examples come from; `win_rate` is gone). The Qwen3.5-2B LoRA run belongs only to `finetune`, which now also carries `train_rows` (1495); its win rate is `finetune.best_win_rate_vs_base` (0.683) and it is not served live.
Optional `app_eval` (present once measured): the same 60 held-out notices run through the real app path (rules, model, validation, no form hint): `{"n": 60, "mode": "app", "form_acc": 0.0, "field_acc": 0.0, "model_used_rate": 0.0, "latency_ms": 0, "note": "..."}`. `model_used_rate` is the share of notices where the model answer passed validation and was used (the rest fell back to rules).
Numbers are from `ml/out/eval.json` (60 held-out synthetic notices) and the AutoScientist run; the fine-tuned checkpoint is not served live.
Further optional fields: `languages` (`{dataset_id, source_dataset_id, rows, languages, credits, judge: {rubric, scale, all: {custom_eval_id, dataset_id, score_original_rows, score_translated_rows, scored_rows}, per_language: [{lang, custom_eval_id, dataset_id, score, scored_rows}]}}`; `per_language` holds the finished runs only; scores are for Adaption's adapted rows, English rows included), `runs` (`[{kind, id, dataset_id, note}]`), `features` (`[{key, artifacts}]`, which artifact each live feature uses) and `adaption.stack` (`{id, model_id, base, tools, agentic_memory, self_improvement}`).
