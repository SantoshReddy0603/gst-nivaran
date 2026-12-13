"""Grow ~100 extra notices from the seed dataset with Adaption augment. Run with --estimate first, then --run."""
import json
import os
import sys
from dotenv import load_dotenv
from adaption import Adaption

load_dotenv(os.path.join(os.path.dirname(__file__), "..", "api", ".env"))
SEED = "dc97c70d-0db6-4ba4-8aaa-304b743c132f"
ROWS = 100
c = Adaption()
if "--run" not in sys.argv:
    print("estimate:", c.datasets.augment(SEED, similar_rows=ROWS, estimate=True))
    sys.exit()
r = c.datasets.augment(SEED, similar_rows=ROWS, idempotency_key="gst-nivaran-hard-v1")
print("dataset_id", r.dataset_id, flush=True)
final = c.datasets.wait_for_completion(r.dataset_id, timeout=3600)
print(final.status, final.row_count)
