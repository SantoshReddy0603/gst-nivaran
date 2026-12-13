# GST Nivaran

Understand a GST notice, find the exact invoices behind it, and draft a reply before the deadline.

Built for Rack It Up 2026 (Local Business & Commerce, and Best Use of Adaption).

- Live app: https://gst-nivaran.vercel.app
- API: https://gst-nivaran-api.vercel.app (health check: `/api/health`)
- Demo video (3 min): https://youtu.be/iyjapfii2As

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
   Per flagged invoice it estimates Section 50(3) interest at 18% a year, which applies only if the wrongly availed
   ITC was also used to pay tax. It counts from the GSTR-3B due date of the claim month in the register (the invoice
   month when the register has no claim period) and says which was used, with the saving from paying now rather
   than in 30 days. Suppliers get a risk share (high, medium, low) and an invoice is flagged when the claim period
   falls after the Section 16(4) limit: the October return of the next year is the last one in time, because the
   30 November cut-off comes before the November return can be filed. Claim-period columns in the register are
   read automatically.
4. Drafts the reply for the notice type (ASMT-11, DRC-01A Part B, DRC-01C Part B, DRC-01B Part B, DRC-06, REG-18) with citations from a curated
   knowledge base, and renders a PDF marked "review with your CA". Facts the taxpayer must vouch for (goods received,
   suppliers written to, default unintentional) appear in the draft only when ticked on the "Confirm before drafting"
   list; the draft always asks for a personal hearing under Section 75(4). Model-written explanations and answers are
   dropped in favour of the template when they contain a number or section the notice and knowledge base do not.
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
| Adaptive Data | Seed set of 120 hand-structured notice rows (dataset `dc97c70d`). A deterministic generator with schema and sanity validation produced 1,495 rows (dataset `cc4d36db`). Adaption augmentation of the seed to 2,120 rows kept only the 120 seed rows after validation, because the added rows drifted to other forms. A second augmentation (3,495 rows) was not validated, so it is unused. A final augment of the seed (`ml/augment_hard.py`, dataset `3e12f9aa`, 220 rows with 100 new) adds 100 generated rows that are not used for scoring or training. |
| AutoScientist | Run `831cdd8b`, base Qwen/Qwen3.5-2B, supervised LoRA on `cc4d36db`. Succeeded with best win rate 0.683 against its base. |
| Hosted inference | Live extraction and explanation use `gemma-4-31b-it` on Adaption through a private Adaption stack (`stack/gst-nivaran`, created by `ml/create_stack.py`; no web tools, memory off, self-improvement off; set with `ADAPTION_MODEL`). The extraction prompt gives the field schema plus two worked examples for the detected form (`api/app/shots.json`, built from the seed by `ml/build_shots.py`); no training rows, the live model is not fine-tuned. Ask uses function tools over the app's own engines (chat completions serve catalogue models, so it runs on the base `gemma-4-31b-it`) and falls back to rules when a number does not match the tool results. Photos are read by a vision call. |

| Language adapt | `ml/adapt_langs.py` turned the 23 English explanation and Ask pairs of the 6 sample notices (dataset `58ecb504`) into 7 languages with Adaption translate (dataset `33809628`, 184 rows, 2 credits). `ml/build_lang_shots.py` picks one example per language into `api/app/shots_lang.json`; the explanation rewrite and Ask carry it as a wording-only example (every number in it is marked as not a fact). |
| Judge | `ml/judge_langs.py` runs an Adaption custom eval (plain words, grounded numbers, deadline, next step, language; 0-10). Run `1905faf6` on `33809628` gives one combined score: 6.4 is the mean over the 100 translated rows, all 7 languages pooled. 2.04 is the same rubric applied to the original English rows; it is not a baseline and the two numbers are not a before/after improvement, because the rubric compares each row with the original answer. Per-language scores are pending: further launches were refused (429, launch limit) and per-language files of translated pairs alone failed in the judge. Hindi-only dataset `4dc70749` exists, unjudged. |
| Compare readers | How it works shows 5 readers on the same held-out notices from recorded files only (`api/app/readers.json`, built by `ml/record_readers.py`, served by `GET /api/readers`). On the 4 shown notices gemma with 2 examples beats the pipeline (85 vs 79 of 88 fields); on all 60 the pipeline wins (0.914 vs 0.763). |
| Adaption page | `/adaption` is generated from `model_card.json`: datasets, runs, judge score, AutoScientist, stack id and which feature uses which artifact. |
| Fine-tune serving (checked) | `autoscientist.list_models` lists 17 trainable base models; the hosted model list holds catalogue models and the stack only. A fine-tune output is not served through Adaption, so it stays offline. |

The fine-tuned checkpoint is downloadable as LoRA weights, but Adaption hosted inference serves its catalogue models
only, so the fine-tune is not used in the live app. The 0.683 is the AutoScientist win rate against its base model.
We also scored the checkpoint ourselves on our test set (see Evaluation): it lifts the 2B base from 0.744 to 0.833
field accuracy.

## Evaluation

Frozen set of 60 synthetic notices (`ml/data/test/test.jsonl`, different generator and seed from the training data,
never trained on). Field accuracy is the share of 22 reference fields matched. Results are in `ml/out/eval.json`.

| Extractor | Form accuracy | Field accuracy | JSON valid | Latency p50 |
| --- | --- | --- | --- | --- |
| gemma-4-31b-it, few-shot prompt in `ml/eval.py` (not the live app prompt), hosted | 1.000 | 0.763 | 1.000 | 3,770 ms |
| App path: rules + model + validation, no form hint (`python eval.py --app`, `ml/out/eval_app.json`) | 0.967 | 0.914 | n/a | 4,456 ms |
| Rules only, no model | 0.967 | 0.570 | n/a | under 1 ms |
| Qwen3.5-2B + Adaption LoRA, local GPU (`python eval_finetune.py <adapter>`, `ml/out/eval_finetune.json`) | 0.967 | 0.833 | 1.000 | 16,371 ms |
| Qwen3.5-2B base, same prompt, local GPU | n/a | 0.744 | 1.000 | 17,958 ms |

`ml/eval.py` counts a null interest or penalty as 0 when it compares with the reference. The first row gives the model the form name and two few-shot examples in the prompt, so its form accuracy of 1.000 is not what the app does.
The app path gets no hint: it lands at 0.967 on form accuracy (the two misses are form codes garbled by OCR noise)
and 0.914 on field accuracy (0.902 before the few-shot examples were added), because rules and the model are merged and money fields
are cross-checked (total = tax + interest + penalty, heads add up). The model was used on every notice, and the
app path is slower (median 5.3 s) because it runs rules first and then the model. The set is synthetic, so
real-notice accuracy is untested.
The two Qwen rows ran on a laptop RTX 3050 6GB (bf16, greedy, no form hint), so their latency is not comparable to
the hosted rows. The fine-tune writes form codes as "ASMT 10"; its form accuracy is after the same normalisation the
app applies. The 2B fine-tune (0.833) beats the hosted 31B model on raw fields (0.763, few-shot prompt in the eval harness), which is why it is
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

Set `NEXT_PUBLIC_USE_MOCKS=1` to run the web app on recorded mock responses without the API. The mocks in `web/mocks` are recordings of the live local API (cached samples, no fresh model calls).
The web app is an installable PWA: a small service worker (`web/public/sw.js`) keeps the app shell, and the six sample notices with their recorded results are part of the app's own scripts, so the shell, the samples list and notices already opened open offline.
Server settings (all optional): `GST_CORS_ORIGINS`, `GST_CORS_REGEX`, `GST_RATE_MAX`, `GST_RATE_WINDOW`, `GST_MODEL_DAILY_MAX`; see `docs/API.md`.
Endpoints are listed in `docs/API.md`. Regenerate the samples with `python samples/generate.py` and the cached
sample explanations with `python samples/build_cache.py` (needs the key) from `api/`.

## Tests

```
cd api && .venv/bin/pytest -q      # 225 tests: reconciliation labels, parsing, extraction, explain, reply, outward check, security, limits, authenticity, ladder, tool Ask, provenance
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
