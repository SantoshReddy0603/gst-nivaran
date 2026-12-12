# GST Nivaran

Understand a GST notice, find the exact invoices behind it, and draft a reply before the deadline.

Built for Rack It Up 2026 (Local Business & Commerce, and Best Use of Adaption).

Live demo: (link)

## The problem

A small GST-registered trader gets a notice (ASMT-10, DRC-01A, DRC-01, DRC-01C, DRC-01B, REG-17) in legal English with a deadline.
The usual cause is that the input tax credit (ITC) claimed in GSTR-3B is higher than what GSTR-2B shows. Finding
which supplier invoices cause the gap means comparing two registers by hand, and the reply goes through a CA.

- About 1.67 crore active GST taxpayers as of 30 June 2026 (GSTN, "Nine Years of GST" statistical report).
- There is no official count of notices issued, so we make no claim about notice volume.

## What it does

1. Upload a notice (PDF or phone photo) or tap a sample. Extracts form, GSTIN, period, dates, amounts and sections.
2. Explains it in plain language: English, Hindi, Kannada, Tamil, Telugu, Marathi, Gujarati, Bengali. It gives
   what it means, what happens if ignored, the steps, the documents needed, and a deadline with days left.
3. Reconciles the purchase register (Excel or CSV) with GSTR-2B (JSON or Excel, several months allowed) invoice by
   invoice. Each invoice gets one label: matched, not in GSTR-2B, not in books, amount mismatch, wrong GSTIN, or
   period mismatch. It reports the ITC at risk against the notice amount and a per-supplier summary.
   Per flagged invoice it estimates Section 50 interest from the GSTR-3B due date (18%, and 24% shown as the
   alternative because the 50(3) rate is disputed; 24% applies only if the ITC was also utilised), with the saving
   from paying now rather than in 30 days. Suppliers get a risk share (high, medium, low) and an invoice is flagged
   when the claim period falls after the Section 16(4) limit (30 November after the financial year). Claim-period
   columns in the register are read automatically.
4. Drafts the reply for the notice type (ASMT-11, DRC-01A Part B, DRC-01C Part B, DRC-01B Part B, DRC-06, REG-18) with citations from a curated
   knowledge base, and renders a PDF marked "review with your CA".
5. Checks outward tax too: GSTR-1 against GSTR-3B month by month, with the short-paid tax by head (API
   `POST /api/reconcile/outward`; sample `outward-short`).
6. Web app extras: notice inbox kept in the browser, CA share link, supplier follow-up messages.

DRC-01C (Rule 88D, ITC claimed in GSTR-3B above GSTR-2B, 7 days to reply) reuses the purchase reconciliation. DRC-01B
(Rule 88C, GSTR-1 tax above GSTR-3B tax, 7 days) is linked to the outward check. The Rule 88C wording is not
verified against the primary text (`api/kb/SOURCES.md`), and the explanation says so. Reading a notice leaves
interest and penalty empty when the notice does not state them, and the reply omits empty lines.

Built-in samples (fake data, watermarked SAMPLE): ASMT-10 with reconciliation files and a photo, DRC-01A,
REG-17, DRC-01, DRC-01C with reconciliation files, DRC-01B with the outward files.

## Architecture

```
web/  Next.js app (browser-only storage, no account)
api/  FastAPI, stateless, nothing uploaded is stored
      app/extract.py    rules extraction, then model extraction merged and cross-checked
      app/reconcile.py  deterministic matching on supplier GSTIN and normalised invoice number
      app/explain.py    templates (en, hi), model rewrite for other languages, cached sample texts
      app/reply.py      reply letter and PDF (reportlab)
      kb/               GST facts, each tied to a CBIC or GST-portal source (kb/SOURCES.md)
ml/   Adaption data generation, validation, fine-tune and eval scripts
```

The reconciliation is plain code, not a model. The model reads and explains; it is never the source of a legal
fact. The explanation prompt allows only facts from the knowledge base entry, the extracted notice and the
template draft. Without an API key or when a model call fails, rules and templates answer (English and Hindi).
Model calls time out after 12 to 25 seconds so a request stays inside the 30 second function limit.

## How Adaption is used

| Part | What we did |
| --- | --- |
| Adaptive Data | Seed set of 120 hand-structured notice rows (dataset `dc97c70d`). A deterministic generator with schema and sanity validation produced 1,495 rows (dataset `cc4d36db`). Adaption augmentation of the seed to 2,120 rows kept only the 120 seed rows after validation, because the added rows drifted to other forms. A second augmentation (3,495 rows) was not validated, so it is unused. |
| AutoScientist | Run `831cdd8b`, base Qwen/Qwen3.5-2B, supervised LoRA on `cc4d36db`. Succeeded with best win rate 0.683 against its base. |
| Hosted inference | Live extraction and explanation use `gemma-4-31b-it` on Adaption, with few-shot examples from our dataset (no training rows; the live model is not fine-tuned). Photos are read by a vision call. |

The fine-tuned checkpoint is downloadable as LoRA weights, but Adaption hosted inference serves its catalogue models
only, so the fine-tune is not used in the live app. The 0.683 is the AutoScientist win rate against its base model.
We also scored the checkpoint ourselves on our test set (see Evaluation): it lifts the 2B base from 0.744 to 0.833
field accuracy.

## Evaluation

Frozen set of 60 synthetic notices (`ml/data/test/test.jsonl`, different generator and seed from the training data,
never trained on). Field accuracy is the share of 22 reference fields matched. Results are in `ml/out/eval.json`.

| Extractor | Form accuracy | Field accuracy | JSON valid | Latency p50 |
| --- | --- | --- | --- | --- |
| gemma-4-31b-it, few-shot, hosted | 1.000 | 0.763 | 1.000 | 3,770 ms |
| App path: rules + model + validation, no form hint (`python eval.py --app`, `ml/out/eval_app.json`) | 0.967 | 0.902 | n/a | 5,264 ms |
| Rules only, no model | 0.967 | 0.570 | n/a | under 1 ms |
| Qwen3.5-2B + Adaption LoRA, local GPU (`python eval_finetune.py <adapter>`, `ml/out/eval_finetune.json`) | 0.967 | 0.833 | 1.000 | 16,371 ms |
| Qwen3.5-2B base, same prompt, local GPU | n/a | 0.744 | 1.000 | 17,958 ms |

The first row gives the model the form name in the prompt, so its form accuracy of 1.000 is not what the app does.
The app path gets no hint: it lands at 0.967 on form accuracy (the two misses are form codes garbled by OCR noise)
and 0.902 on field accuracy, because rules and the model are merged and money fields
are cross-checked (total = tax + interest + penalty, heads add up). The model was used on every notice, and the
app path is slower (median 5.3 s) because it runs rules first and then the model. The set is synthetic, so
real-notice accuracy is untested.
The two Qwen rows ran on a laptop RTX 3050 6GB (bf16, greedy, no form hint), so their latency is not comparable to
the hosted rows. The fine-tune writes form codes as "ASMT 10"; its form accuracy is after the same normalisation the
app applies. The 2B fine-tune (0.833) beats the hosted 31B few-shot model on raw fields (0.763), which is why it is
the candidate to serve once Adaption hosts custom checkpoints. Reply drafts and explanations are not scored automatically; they were read by hand.

Reconciliation is scored separately (`ml/eval_recon.py`, results in `ml/out/recon_eval.json`): 200 generated
registers for FY 2024-25, 120 lines each plus GSTR-2B-only invoices, with a known label for every line. The cases are
clean copies, reformatted invoice numbers, paise rounding, one wrong digit in the invoice number, missing, short
reported, wrong GSTIN, late return period, ITC not available, and look-alike invoices that must stay apart.

| Matcher | Lines labelled correctly | Error in ITC at risk |
| --- | --- | --- |
| GST Nivaran engine | 97.9% | 4.6% |
| Exact GSTIN + invoice number lookup (VLOOKUP style) | 80.5% | 22.8% |

Every case is labelled correctly except one we keep on purpose as a known limit: an invoice missing from GSTR-2B
while GSTR-2B holds another invoice from the same supplier, on the same date, for the same amounts, with a number
one character off. The engine treats that as a typo and pairs them. The registers are generated, so this measures the
matching rules, not real-world data quality.

## Run it

API (Python 3.12):

```
cd api
python -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
echo "ADAPTION_API_KEY=your-key" > .env     # optional; without it rules and templates are used
.venv/bin/uvicorn app.main:app --port 8000
```

Web:

```
cd web
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

Set `NEXT_PUBLIC_USE_MOCKS=1` to run the web app on recorded mock responses without the API.
Endpoints are listed in `docs/API.md`. Regenerate the samples with `python samples/generate.py` and the cached
sample explanations with `python samples/build_cache.py` (needs the key) from `api/`.

## Tests

```
cd api && .venv/bin/pytest -q      # 123 tests: reconciliation labels, parsing, extraction, explain, reply, outward check, security
cd web && npm run lint && npm run e2e
```

## Privacy

The API keeps no database and writes no uploaded file. Notices and results live in the browser's local storage on
the user's device. Text is sent to the Adaption API only when a key is configured, to read a photo or to explain a
notice in a language without a template. Samples use fake GSTINs and names and are watermarked.

## Limits

- It is a draft helper, not legal advice; every reply says to review it with a CA before filing.
- Handles ASMT-10, DRC-01A, DRC-01, DRC-01C, DRC-01B and REG-17 fully. Other forms in the knowledge base (REG-03,
  REG-31, GSTR-3A, CMP-05) get a generic explanation.
- Purchase reconciliation covers B2B invoices only (amendments, credit notes and imports are ignored). The GSTR-2B
  portal JSON layout is checked against a real portal file; the portal Excel layout is not yet verified.
- Reply letters are in English. The reply PDF uses a Latin font, so non-Latin text in a taxpayer's name does not render.
- Uploads are limited to 4 MB for notices and 10 MB per reconciliation file. On Vercel the whole request must also
  stay under 4.5 MB (a platform limit), which real GSTR-2B and register files for a small business easily do.
- Legal points not verified against a primary source are left out; the open items are in `api/kb/SOURCES.md`.
- The fine-tuned model is not served live (see Adaption above).

## Build log

- 11 Dec: API contract, then extraction, GSTIN checks, reconciliation, reply drafting and tests.
- 12 Dec: web app (inbox, notice view, reconciliation, reply), model data pipeline, training and eval scripts, DRC-01 sample,
  readable dates and amounts, real GSTR-2B portal format, GSTR-1 vs GSTR-3B check, Indian number formats and 8-language UI.
- 12 Dec (late): security limits, reconciliation eval with typo matching, full translations, accuracy table.
- 13 Dec: translated remaining screens, clear message for uploads over the hosting limit; then Section 50 interest,
  supplier risk, Section 16(4) flag, DRC-01C and DRC-01B support, model-output cleanup in extraction, and the app-path eval.
