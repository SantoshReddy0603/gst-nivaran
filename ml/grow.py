"""Grow the seed dataset with Adaption augment (similar rows)."""
import os, sys
from dotenv import load_dotenv
from adaption import Adaption
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
c = Adaption()
src, n = sys.argv[1], int(sys.argv[2])
r = c.datasets.augment(src, similar_rows=n)
print("new dataset_id", r.dataset_id, flush=True)
final = c.datasets.wait_for_completion(r.dataset_id, timeout=3 * 3600)
print(final.status, final.row_count)
