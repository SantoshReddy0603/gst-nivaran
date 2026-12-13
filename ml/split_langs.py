"""Write one CSV per language from the adapted download (translated prompt and completion only)."""
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
rows = [json.loads(x) for x in open(os.path.join(HERE, "data/train/explain_adapted.jsonl"), encoding="utf-8")]
for code in ("hi", "kn", "ta", "te", "mr", "gu", "bn"):
    with open(os.path.join(HERE, f"data/train/explain_{code}.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["prompt", "completion"])
        for r in rows:
            if r["target_language_code"] == code:
                w.writerow([r["prompt"], r["completion"]])
