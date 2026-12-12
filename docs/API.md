# GST Nivaran API

Base URL: `NEXT_PUBLIC_API_URL` (local: `http://localhost:8000`). All JSON bodies are UTF-8. Dates are ISO `YYYY-MM-DD`. Money is in rupees as numbers (two decimals). The API is stateless: nothing a user uploads is stored.

Errors always look like `{"error": {"code": "string", "message": "human readable"}}` with a 4xx/5xx status.
Codes added for uploads: `empty_file` (empty upload), `bad_register` (not a readable .xlsx/.csv), `empty_register` (header but no invoice rows), `ocr_unavailable`, `file_too_large`, `unsupported_file`, `bad_pdf`, `bad_columns`, `too_many_rows` (413, over 200,000 rows in a sheet).
Limits: notice file 4 MB, other uploads 10 MB each, whole request 40 MB, pasted notice text 200,000 characters, unpacked .xlsx 80 MB. On Vercel the platform rejects any request body over
4.5 MB with its own 413 before the API runs; the web app shows a clear message for it.

CORS: allowed origins are `http://localhost:3000`, `http://127.0.0.1:3000`, `http://localhost:3001` and `https://*.vercel.app`; methods GET, POST, OPTIONS. Set `GST_CORS_ORIGINS` (comma separated) and `GST_CORS_REGEX` on the server to change them.

## GET /api/health
`{"status": "ok", "version": "0.1.0", "model": "string"}`

## GET /api/samples
List of built-in sample cases (all marked SAMPLE, fake GSTINs).
```json
[{"id": "asmt10-itc", "title": "ASMT-10: ITC mismatch FY 2024-25", "form": "ASMT-10", "has_reconciliation": true}]
```
Built-in samples: `asmt10-itc` (with reconciliation files), `drc01a-itc`, `reg17-nonfiling`, `drc01-scn` (DRC-01 show cause notice, no reconciliation files).

## GET /api/samples/{id}/files/{name}
Downloads a sample file. `name` is one of `notice.pdf`, `gstr2b.json`, `purchase_register.xlsx`.

## POST /api/notice/extract
Either `multipart/form-data` with `file` (PDF, JPG, PNG, max 4 MB), or JSON `{"sample_id": "asmt10-itc"}` or `{"text": "..."}`.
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
  "amounts": {"tax": 84250.0, "interest": 0.0, "penalty": 0.0, "total": 84250.0,
              "by_head": {"igst": 50000.0, "cgst": 17125.0, "sgst": 17125.0, "cess": 0.0}},
  "discrepancies": [{"description": "ITC claimed in GSTR-3B exceeds ITC available in GSTR-2B", "amount": 84250.0}],
  "reply_form": "ASMT-11",
  "confidence": 0.93,
  "extracted_by": "model-id or rules",
  "raw_text": "first 4000 chars of the notice text"
}
```
`severity` is one of `scrutiny`, `pre_demand`, `demand`, `cancellation`, `compliance`. Unknown fields are `null`.

## POST /api/notice/explain
Body: `{"notice": NoticeExtraction, "lang": "hi"}`. `lang` is one of `en, hi, kn, ta, te, mr, gu, bn`.
Returns:
```json
{
  "lang": "hi",
  "headline": "one line in the chosen language",
  "what_it_means": "2-4 sentences",
  "if_ignored": "1-2 sentences",
  "steps": ["step 1", "step 2"],
  "documents_needed": ["GSTR-2B for Apr 2024 - Mar 2025", "Purchase register"],
  "deadline": {"date": "2025-12-20", "days_left": 9, "rule": "30 days from service of notice"},
  "citations": [{"label": "Section 61, CGST Act", "url": "https://..."}],
  "speech_lang": "hi-IN"
}
```

## POST /api/reconcile
`multipart/form-data`: `gstr2b` (GSTR-2B `.json` or `.xlsx`, can repeat for many months), `register` (`.xlsx` or `.csv`), optional `notice_amount` (number), optional `period_from` and `period_to` (dates). Or JSON `{"sample_id": "asmt10-itc"}`.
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
`gstr2b_gstin` is set for `gstin_mismatch` rows (the GSTIN the supplier reported). `status` is one of `matched`, `missing_in_2b`, `missing_in_books`, `amount_mismatch`, `gstin_mismatch`, `period_mismatch`.

## POST /api/reconcile/outward
Optional. Compares the tax declared in GSTR-1 with the tax paid in GSTR-3B, month by month and head by head (a common cause of ASMT-10, DRC-01B and DRC-01 notices for short payment of output tax).
Input, one of:
- `multipart/form-data` with `gstr1` and `gstr3b`, each a `.csv`, `.xlsx` or `.json` monthly summary.
- JSON `{"gstr1": [row, ...], "gstr3b": [row, ...]}` where a row is `{"period": "2025-04", "taxable": 0, "igst": 0, "cgst": 0, "sgst": 0, "cess": 0}`.
- JSON `{"sample_id": "outward-short"}` (SAMPLE data: GSTR-1 CSV and GSTR-3B Excel, Apr to Sep 2025).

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

## POST /api/reply/draft
Body: `{"notice": NoticeExtraction, "reconciliation": Reconciliation | null, "taxpayer": {"name": "", "gstin": "", "address": "", "signatory": ""}, "lang": "en"}`.
Returns `{"form": "ASMT-11", "subject": "...", "body": "plain text with paragraphs", "annexures": ["Annexure A: invoice-wise reconciliation"], "citations": [...], "disclaimer": "Draft for review with your CA before filing."}`

## POST /api/reply/pdf
Body: the `/api/reply/draft` response plus `reconciliation` (optional). Returns `application/pdf` (reply letter + annexure table).

## GET /api/model
How the extraction model was built and how it scores: `{"model": "...", "base_model": "...", "train_rows": 1495, "eval": [{"name": "...", "form_acc": 1.0, "field_acc": 0.763, "latency_ms": 3770}], "adaption": {"dataset_id": "...", "win_rate": 0.683}}`.
Optional additions (older clients can ignore them): `served` (string, what answers live requests), `eval_set` (`{n, file, latency, field_acc_note}`), `datasets` (`[{id, role, rows}]`), `finetune` (`{tool, run_id, base, method, dataset_id, best_win_rate_vs_base, served_live, note}`), `pipeline` (list of step strings).
Numbers are from `ml/out/eval.json` (60 held-out synthetic notices) and the AutoScientist run; the fine-tuned checkpoint is not served live.
