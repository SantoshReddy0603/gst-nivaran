# GST Nivaran

[![CI](https://github.com/SantoshReddy0603/gst-nivaran/actions/workflows/ci.yml/badge.svg)](https://github.com/SantoshReddy0603/gst-nivaran/actions/workflows/ci.yml)

A GST notice, explained in your language, matched to the exact invoices behind it, with a reply drafted before the deadline.

![Dashboard](docs/img/home-1440.png)

![Notice explained](docs/img/notice-1440.png)

![Find the mismatch](docs/img/reconcile-1440.png)

**Try it in 30 seconds:** open https://gst-nivaran.vercel.app, press "Try as guest with a sample notice", then "Find the mismatch" and "Use sample files". Round 2 demo video (3 min): https://youtu.be/Q7spaUF--Ss

| What we measured | Result |
| --- | --- |
| Notice fields read correctly, 60 synthetic notices (app path) | 0.914 (rules alone 0.570) |
| Invoice lines labelled correctly, 200 generated registers | 97.9% (VLOOKUP-style 80.5%) |
| Real GSTR-2B file from the portal (80 invoices) | all 80 read, tax totals equal the portal summary |
| Languages | 8 |
| Automated API tests | 290 |

Built for Rack It Up 2026 (Local Business & Commerce, and Best Use of Adaption). The model reads and writes words; code decides every rupee.

## The problem

A small GST-registered trader gets a notice (ASMT-10, DRC-01A, DRC-01, DRC-01C, DRC-01B, REG-17) in legal English with a deadline.
The usual cause is that the input tax credit (ITC) claimed in GSTR-3B is higher than what GSTR-2B shows. Finding
which supplier invoices cause the gap means comparing two registers by hand, and the reply goes through a CA.

- About 1.67 crore active GST taxpayers as of 30 June 2026 (GSTN, "Nine Years of GST" statistical report).
- There is no official count of notices issued, so we make no claim about notice volume.

## How it compares

| | Explains the notice in your language | Matches invoices with GSTR-2B | Links the gap to the notice amount | Drafts the reply |
| --- | --- | --- | --- | --- |
| **GST Nivaran** | 8 languages | yes | yes | yes, for a CA to review |
| ClearTax | not stated in its help pages | [yes](https://docs.cleartax.in/product-help-and-support/clear-finance-cloud/gst-compliance/gstr-2b-vs-pr-recon) | not stated | not stated; it [tracks notices and cases](https://docs.cleartax.in/product-help-and-support/for-large-businesses/notice-tracker/handling-and-responding-for-gst-compliance) |
| TallyPrime | not stated | [yes](https://help.tallysolutions.com/tally-prime/gst-reports/india-gst-status-gstr-2b-reconciliation-tally) | not stated | not stated |
| Zoho Books | not stated | [yes](https://www.zoho.com/in/books/help/gst/gstr2b-reconcile.html) | not stated | not stated |
| General chatbot | yes | not with a fixed matching engine | no | yes, but nothing checks its numbers and sections |

From the public help pages linked above, read on 17 Dec 2026. We did not test the paid products. They start from
your books; GST Nivaran starts from the notice and needs no account: the login page only asks who you are, with no
password, and keeps the answer in your browser.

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
6. Warns before a notice comes: "Early warning" compares this month's purchase register with GSTR-2B before GSTR-3B is
   filed, and shows the extra ITC that Rule 88D looks at (DRC-01C), what is safe to claim now and what to hold. The limit
   for the automatic notice is not published, so the page shows every extra rupee and says so.
7. Supplier risk: the suppliers behind your ITC at risk, from every match saved in this browser, largest first, with
   repeat months and a CSV. Each one can be messaged on WhatsApp or by email.
8. For a CA or tax consultant: notices grouped by client with the nearest deadline first, several notices read at once,
   and a CSV of the list.
9. Ask by voice: speak a question about the notice and hear the answer. The browser turns speech into text (Chrome sends
   the sound to Google for this; the page says so). The button is hidden where the browser cannot listen.
10. Also: notice list kept in the browser, CA share link, supplier follow-up dates.

DRC-01C (Rule 88D, ITC claimed in GSTR-3B above GSTR-2B, 7 days to reply) reuses the purchase reconciliation. DRC-01B
(Rule 88C, GSTR-1 tax above GSTR-3B tax, 7 days) is linked to the outward check. The Rule 88C wording is not
verified against the primary text (`api/kb/SOURCES.md`), and the explanation says so. Reading a notice leaves
interest and penalty empty when the notice does not state them, and the reply omits empty lines.

Built-in samples (fake data, watermarked SAMPLE): ASMT-10 with reconciliation files and a photo, DRC-01A,
REG-17, DRC-01, DRC-01C with reconciliation files, DRC-01B with the outward files.

## Architecture

```mermaid
flowchart LR
  N[Notice: PDF, scan or photo] --> X[Read fields: rules first, then model]
  X --> C[Checks in code: GSTIN, DIN, dates, time limit, fake signs]
  C --> E[Explanation in 8 languages]
  B[Purchase register] --> M[Matching engine: plain code, integer paise]
  G[GSTR-2B files] --> M
  C --> M
  M --> P[Reply draft and PDF]
  M --> D[DRC-03 amounts and supplier messages]
  K[(Knowledge base with CBIC and GSTN sources)] --> E
  K --> P
  A{{Adaption: gemma-4-31b-it stack}} -.reads and writes words.-> X
  A -.-> E
  E --> Q[Ask: answers from our own engines]
  M --> Q
```

```
web/  Next.js app (browser-only storage, no account)
api/  FastAPI, stateless, nothing uploaded is stored
      app/extract.py    rules extraction, then model extraction merged and cross-checked
      app/reconcile.py  deterministic matching on supplier GSTIN and normalised invoice number
      app/explain.py    templates (en, hi), model rewrite for other languages, cached sample texts
      app/reply.py      reply letter and PDF (reportlab)
      app/pdftext.py    fonts and letter shaping for the Indian scripts in the PDF
      app/counter.py    call counters shared by all servers (optional)
      kb/               GST facts, each tied to a CBIC or GST-portal source (kb/SOURCES.md)
ml/   Adaption data generation, validation, fine-tune and eval scripts
```

The reconciliation is plain code, not a model. The model reads and explains; it is never the source of a legal
fact. The explanation prompt allows only facts from the knowledge base entry, the extracted notice and the
template draft. Without an API key or when a model call fails, rules and templates answer (English and Hindi).
Model calls are given 12 to 25 seconds, and reading images is cut off at 24, so a request stays inside the 30 second function limit.

## How Adaption is used

| Part | What we did |
| --- | --- |
| Adaptive Data | Seed set of 120 hand-structured notice rows (dataset `dc97c70d`). A deterministic generator with schema and sanity validation produced 1,495 rows (dataset `cc4d36db`). Adaption augmentation of the seed to 2,120 rows kept only the 120 seed rows after validation, because the added rows drifted to other forms. A second augmentation (3,495 rows) was not validated, so it is unused. A final augment of the seed (`ml/augment_hard.py`, dataset `3e12f9aa`, 220 rows with 100 new) adds 100 generated rows that are not used for scoring or training. |
| AutoScientist | Run `831cdd8b`, base Qwen/Qwen3.5-2B, supervised LoRA on `cc4d36db`. Succeeded with best win rate 0.683 against its base. |
| Hosted inference | Live extraction and explanation use `gemma-4-31b-it` on Adaption through a private Adaption stack (`stack/gst-nivaran`, created by `ml/create_stack.py`; no web tools; memory and self-improvement are off on purpose, because a notice is private and nothing from one user may reach another; set with `ADAPTION_MODEL`). The extraction prompt gives the field schema plus two worked examples for the detected form (`api/app/shots.json`, built from the seed by `ml/build_shots.py`); no training rows, the live model is not fine-tuned. Ask uses function tools over the app's own engines (chat completions serve catalogue models, so it runs on the base `gemma-4-31b-it`) and falls back to rules when a number does not match the tool results. Photos and scanned PDFs (two pages a call, up to 8) are read by `gemma-4-26b-a4b-it` (set with `ADAPTION_VISION_MODEL`), which read a page in about 10 s in our checks; the 31B model took 22 s or more. |
| Language adapt | `ml/adapt_langs.py` turned the 23 English explanation and Ask pairs of the 6 sample notices (dataset `58ecb504`) into 7 languages with Adaption translate (dataset `33809628`, 184 rows, 2 credits). `ml/build_lang_shots.py` picks one example per language into `api/app/shots_lang.json`; the explanation rewrite and Ask carry it as a wording-only example (every number in it is marked as not a fact). |
| Judge | `ml/judge_langs.py` runs an Adaption custom eval (plain words, grounded numbers, deadline, next step, language; 0-10). Run `1905faf6` on `33809628` gives one combined score: 6.4 is the mean over 100 sampled rows, all 7 languages pooled. `ml/judge_each.py` runs it per language. The judge reads Adaption's adapted (rewritten) answers, not the app's replies, and each language set also holds the 23 English rows. |
| Compare readers | How it works shows 5 readers on the same held-out notices from recorded files only (`api/app/readers.json`, built by `ml/record_readers.py`, served by `GET /api/readers`). On the 4 shown notices gemma with 2 examples beats the pipeline (85 vs 79 of 88 fields); on all 60 the pipeline wins (0.914 vs 0.763). |
| Adaption page | `/adaption` is generated from `model_card.json`: datasets, runs, judge score, AutoScientist, stack id and which feature uses which artifact. |
| Fine-tune serving (checked) | `autoscientist.list_models` lists 17 trainable base models; the hosted model list holds catalogue models and the stack only. A fine-tune output is not served through Adaption, so it stays offline. |

The fine-tuned checkpoint is downloadable as LoRA weights, but Adaption hosted inference serves its catalogue models
only, so the fine-tune is not used in the live app. The 0.683 is the AutoScientist win rate against its base model.
We also scored the checkpoint ourselves on our test set (see Evaluation): it lifts the 2B base from 0.744 to 0.833
field accuracy.

## Evaluation

Frozen set of 60 synthetic notices, never trained on. The app path reads 0.914 of fields correctly (0.902 before the
few-shot examples), against 0.570 for rules alone and 0.763 for the hosted 31B model with a bare prompt. The 2B
fine-tune lifts its base from 0.744 to 0.833. The reconciliation engine labels 97.9% of lines correctly, against 80.5% for
a VLOOKUP-style match. Tables, method and limits: [docs/EVAL.md](docs/EVAL.md).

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
cd api && .venv/bin/pytest -q      # 290 tests: reconciliation labels, parsing, extraction, explain, reply, outward check, security, limits, authenticity, ladder, tool Ask, provenance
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
- Purchase reconciliation reads b2b, b2ba, cdnr and cdnra (invoices, amendments, credit and debit notes) from GSTR-2B and matches them. ISD and import lines (isd, impg) are parsed and listed but not matched. The GSTR-2B
  portal JSON layout is checked against a real portal file; the portal Excel layout was checked against a public copy of a portal workbook, not a download of our own.
- Purchase registers are tested on files built with the usual Tally, Busy and Zoho Books column names; real Busy and Zoho exports have not been tried yet.
- Reply letters are drafted in English. You can edit them in any of the eight languages and the PDF prints them (Noto Sans fonts, SIL Open Font
  License). Other scripts and emoji are refused with a clear message.
- A scanned PDF opens from its first two pages; the next ones are read in the background, up to 8 pages. The notice page says so when there are more.
- Call limits are counted per server instance unless a shared Redis store is set (see `docs/API.md`).
- The web app accepts 4 MB per upload, and 4 MB in total for the reconciliation files, because Vercel refuses a request
  over 4.5 MB. Real GSTR-2B and register files for a small business are usually far smaller.
- Legal points not verified against a primary source are left out; the open items are in `api/kb/SOURCES.md`.
- The fine-tuned model is not served live (see Adaption above).

## Build log

- 11 Dec: API contract, then extraction, GSTIN checks, reconciliation, reply drafting and tests.
- 12 Dec: web app (inbox, notice view, reconciliation, reply), model data pipeline, training and eval scripts, DRC-01 sample,
  readable dates and amounts, real GSTR-2B portal format, GSTR-1 vs GSTR-3B check, Indian number formats and 8-language UI.
- 12 Dec (late): security limits, reconciliation eval with typo matching, full translations, accuracy table.
- 13 Dec: translated remaining screens, clear message for uploads over the hosting limit; then Section 50 interest,
  supplier risk, Section 16(4) flag, DRC-01C and DRC-01B support, model-output cleanup in extraction, and the app-path eval.
- 17 Dec: login page without a password, side menu and dashboard, client list for CAs, early warning before a notice,
  supplier risk, questions by voice, email to suppliers.
