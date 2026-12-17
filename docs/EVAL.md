# Evaluation

Three kinds of evidence, kept apart:

| Evidence | Data | Result |
| --- | --- | --- |
| Reading notices | 60 synthetic notices | 0.914 of fields (below) |
| Matching invoices | 200 generated registers with known labels | 97.9% of lines (below) |
| Reading GSTR-2B | 1 real file downloaded from the GST portal (Jan 2022, 80 invoices, public sample in another repository) | 80 of 80 invoices; IGST 2,01,840.23, CGST 2,06,420.03 and SGST 2,06,420.03 equal the portal's own summary |

`ml/eval_real_2b.py` downloads the real file and repeats the check. It tests reading the file, not matching, because
there is no purchase register with it. No real notice has been scored yet.

## Reading notices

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

## Ask: before and after

The 15 panel questions of `api/tests/test_ask.py` (part payment, interest, extension, appeal, is the notice real) are
asked about the ASMT-10 sample with its invoice check. An answer passes when it contains the fact the question needs
(for example "DRC-03" for part payment, "Section 50(3)" for interest). `ml/build_ask_eval.py` writes the answers to CSV
and prints the count.

| | Passes |
|---|---|
| Before: `api/` at commit `cb98bd5` (before the Ask fix), no model key | 1 of 15 |
| After: current code, no model key | 15 of 15 |

Both rows are deterministic and reproducible. The before row is the old code run without a model, not the live answer
recorded in the review ("depends on the specific legal provisions of the notice", also a miss), because the live model
cannot be re-run on the old code.

There is no Adaption judge score for Ask: the answers were uploaded (`ca158eb0`, `d1cfd0d4`) and translated into 7
languages (`2f5254b3` before, `eb00eb91` after), but not judged.

### Judge scores for the explanation sets

Run `1905faf6` gave 6.4 of 10 on 100 sampled rows, 7 languages pooled. `ml/judge_each.py` runs the same rubric on one
language at a time; the scores are in `api/app/model_card.json` and on the Adaption page. How to read them: the judge scores
Adaption's adapted (rewritten) answers, not the app's replies; each set holds 23 rows in the language and the same 23 in
English; and the score of the original rows (about 2) is not a baseline, because the rubric asks for a comparison with an
original answer.

| Language | Judge score (0-10) | Rows scored |
| --- | --- | --- |
| Hindi | 6.89 | 45 |
| Telugu | 6.24 | 46 |
| Gujarati | 5.93 | 46 |
| Marathi | 5.61 | 46 |
| Kannada | 5.59 | 46 |
| Bengali | 5.22 | 46 |
| Tamil | 5.17 | 46 |
