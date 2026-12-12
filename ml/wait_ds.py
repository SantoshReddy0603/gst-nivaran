"""Resume waiting on a dataset job: python wait_ds.py <dataset_id>"""
import os, sys
from dotenv import load_dotenv
from adaption import Adaption
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
f = Adaption().datasets.wait_for_completion(sys.argv[1], timeout=4 * 3600)
print(f.status, f.row_count, flush=True)
