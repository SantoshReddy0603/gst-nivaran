"""Upload the seed notices to Adaption as a raw SFT dataset (prompt, completion) and price the growth step."""
import csv
import json
import os
from dotenv import load_dotenv
from adaption import Adaption
from common import prompt_for

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
c = Adaption()
path = "data/train/seed_sft.csv"
with open(path, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["prompt", "completion"])
    for line in open("data/seed/seed.jsonl", encoding="utf-8"):
        r = json.loads(line)
        w.writerow([prompt_for(r["text"]), json.dumps(r["target"], ensure_ascii=False, separators=(",", ":"))])
ds = c.datasets.upload_file(path, name="gst-notice-seed-v1", processing_mode="raw",
                            column_mapping={"prompt": "prompt", "completion": "completion"})
print("dataset_id", ds.dataset_id)
final = c.datasets.wait_for_completion(ds.dataset_id)
print(final.status, getattr(final, "row_count", None))
est = c.datasets.augment(ds.dataset_id, similar_rows=2000, estimate=True)
print("estimate similar 2000:", est)
