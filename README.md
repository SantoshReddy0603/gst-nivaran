# GST Nivaran

Understand a GST notice, find the exact invoices behind it, and draft a reply before the deadline.

Built for Rack It Up 2026 (Local Business & Commerce, and Best Use of Adaption).

## The problem

A small GST-registered trader gets a notice (ASMT-10, DRC-01A, DRC-01, REG-17) in legal English with a deadline.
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
4. Drafts the reply for the notice type (ASMT-11, DRC-01A Part B, DRC-06, REG-18) with citations from a curated
   knowledge base, and renders a PDF marked "review with your CA".
5. Checks outward tax too: GSTR-1 against GSTR-3B month by month, with the short-paid tax by head (API
   `POST /api/reconcile/outward`; sample `outward-short`).
6. Web app extras: notice inbox kept in the browser, CA share link, supplier follow-up messages.

Built-in samples (fake data, watermarked SAMPLE): ASMT-10 with reconciliation files and a photo, DRC-01A,
REG-17, DRC-01.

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
| Hosted inference | Live extraction and explanation use `gemma-4-31b-it` on Adaption, with few-shot examples from our dataset. Photos are read by a vision call. |

The fine-tuned checkpoint is downloadable as LoRA weights, but Adaption hosted inference serves its catalogue models
only, so the fine-tune is not used in the live app. The 0.683 is the AutoScientist win rate against its base model;
we did not score the fine-tuned checkpoint on our own test set.

## Evaluation

Frozen set of 60 synthetic notices (`ml/data/test/test.jsonl`, different generator and seed from the training data,
never trained on). Field accuracy is the share of 22 reference fields matched. Results are in `ml/out/eval.json`.

| Extractor | Form accuracy | Field accuracy | JSON valid | Latency p50 |
| --- | --- | --- | --- | --- |
| gemma-4-31b-it, few-shot, hosted | 1.000 | 0.763 | 1.000 | 3,770 ms |

Without the form hint in the prompt the same model scored 0.483 on form accuracy in our first run; the live app
adds the rules extractor and cross-checks money fields (total = tax + interest + penalty, heads add up), which the
eval does not include. The set is synthetic, so real-notice accuracy is untested. Reply drafts and explanations are
not scored automatically; they were read by hand.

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
cd api && .venv/bin/pytest -q      # 106 tests: reconciliation labels, parsing, extraction, explain, reply, outward check, security
cd web && npm run lint && npm run e2e
```

## Privacy

The API keeps no database and writes no uploaded file. Notices and results live in the browser's local storage on
the user's device. Text is sent to the Adaption API only when a key is configured, to read a photo or to explain a
notice in a language without a template. Samples use fake GSTINs and names and are watermarked.

## Limits

- It is a draft helper, not legal advice; every reply says to review it with a CA before filing.
- Handles ASMT-10, DRC-01A, DRC-01 and REG-17 fully. Other forms in the knowledge base (DRC-01B, DRC-01C, REG-03,
  REG-31, GSTR-3A, CMP-05) get a generic explanation.
- Purchase reconciliation covers B2B invoices only (amendments, credit notes and imports are ignored). The GSTR-2B
  portal JSON layout is checked against a real portal file; the portal Excel layout is not yet verified.
- Reply letters are in English. The reply PDF uses a Latin font, so non-Latin text in a taxpayer's name does not render.
- Uploads are limited to 4 MB for notices and 10 MB per reconciliation file. On Vercel the whole request must also
  stay under 4.5 MB (a platform limit), which real GSTR-2B and register files for a small business easily do.
- Legal points not verified against a primary source are left out; the open items are in `api/kb/SOURCES.md`.
- The fine-tuned model is not served live (see Adaption above).
