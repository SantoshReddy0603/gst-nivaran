"""Add the language adapt, judge scores, runs and feature map to api/app/model_card.json (and the web mock).
Per-language judge scores stay empty until those runs can be launched."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
SRC, ADAPTED, COMBINED = "58ecb504-a409-4d9a-8783-02fc501d1d25", "33809628-2c94-4781-bd28-ce63fc0f0f57", "1905faf6-de51-44f8-b1fa-802222fbb79f"
RUBRIC = ("Five checks, averaged to a 0-10 score per row: plain words, every number grounded in the prompt, "
          "correct deadline, correct next step, right language with form names unchanged.")
order = ["hi", "kn", "ta", "te", "mr", "gu", "bn"]
# per-language judge runs were refused by the launch rate limit (429); only the combined run has a score
per = []
HI = "4dc70749-4174-487a-a132-7b62cd410122"
for path in (os.path.join(ROOT, "api/app/model_card.json"), os.path.join(ROOT, "web/mocks/model.json")):
    m = json.load(open(path, encoding="utf-8"))
    ds = [d for d in m["datasets"] if d["id"] not in (SRC, ADAPTED, HI)]
    ds += [{"id": SRC, "role": "English explanation and Ask answers of the 6 sample notices, source for the language adapt", "rows": 23},
           {"id": ADAPTED, "role": "Adaption translate to 7 Indian languages: per-language few-shots for explain and Ask", "rows": 184}]
    ds.append({"id": HI, "role": "Hindi only translate of the same 23 rows, not yet judged (launch limit)", "rows": 46})
    m["datasets"] = ds
    m["languages"] = {"dataset_id": ADAPTED, "source_dataset_id": SRC, "rows": 184, "languages": order, "credits": 2, "per_language_note": "blocked",
        "judge": {"rubric": RUBRIC, "scale": 10,
                  "all": {"custom_eval_id": COMBINED, "dataset_id": ADAPTED, "score_original_rows": 2.04, "score_translated_rows": 6.4, "scored_rows": 100},
                  "per_language": per}}
    m["ask_eval"] = {"questions": 15, "before_pass": 1, "after_pass": 15,
                     "before_ref": "api/ at commit cb98bd5, no model", "script": "ml/build_ask_eval.py",
                     "judge": {"before": {"dataset_id": "ca158eb0-12e5-4a8f-8410-a75e74f10e7b", "adapted_id": "2f5254b3-af5d-42ff-b027-673ad87a719d"},
                               "after": {"dataset_id": "d1cfd0d4-5351-4377-bd83-3177e3934851", "adapted_id": "eb00eb91-5b6e-4edd-8fe5-0318f213ccd0"}}}
    m["runs"] = [
        {"kind": "AutoScientist", "id": m["finetune"]["run_id"], "dataset_id": m["finetune"]["dataset_id"], "note": "Qwen/Qwen3.5-2B LoRA, win rate 0.683 vs base, not served"},
        {"kind": "Translate", "id": ADAPTED, "dataset_id": SRC, "note": "7 languages, 23 rows each, 2 credits"},
        {"kind": "Judge, one combined score", "id": COMBINED, "dataset_id": ADAPTED, "note": "mean 6.4 of 10 on 100 sampled adapted rows, 7 languages pooled"},
    ]
    m["features"] = [
        {"key": "extract", "artifacts": [m["adaption"]["stack"]["id"], "3e12f9aa-2c00-4add-9489-9b57c0a57bd9"]},
        {"key": "explain", "artifacts": [m["adaption"]["stack"]["id"], ADAPTED]},
        {"key": "ask", "artifacts": [ADAPTED]},
        {"key": "compare", "artifacts": [m["finetune"]["run_id"], m["adaption"]["stack"]["id"]]},
    ]
    json.dump(m, open(path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
print(len(per), "languages written")
