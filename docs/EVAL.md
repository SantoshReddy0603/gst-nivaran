# Evaluation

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
