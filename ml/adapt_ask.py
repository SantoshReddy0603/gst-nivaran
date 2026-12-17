"""Translate the Ask eval sets into the 7 languages with Adaption adapt.
Usage: python adapt_ask.py <dataset_id> <name> [<dataset_id> <name> ...]   prints the adapted dataset id of each"""
import os
import re
import sys
import time
from dotenv import load_dotenv
from adaption import Adaption, RateLimitError

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "api", ".env"))
LANGS = ["hi", "kn", "ta", "te", "mr", "gu", "bn"]
cm = {"prompt": "prompt", "completion": "completion"}
kw = dict(column_mapping=cm, recipe_specification={"recipes": {"prompt_rephrase": False, "deduplication": False, "reasoning_traces": False}},
          translate={"languages": LANGS, "sample_rate": 1.0})
c = Adaption()
jobs = [(sys.argv[k], sys.argv[k + 1]) for k in range(1, len(sys.argv) - 1, 2)]
runs = {}
for ds_id, name in jobs:
    while True:
        try:
            runs[name] = (ds_id, c.datasets.adapt(ds_id, **kw))
            print(name, "launched", runs[name][1].dataset_id, flush=True)
            break
        except RateLimitError as err:
            m = re.search(r"Retry after (\d+)", str(err))
            time.sleep(int(m.group(1)) + 5 if m else 120)
for name, (ds_id, r) in runs.items():
    print(name, c.datasets.wait_for_completion(ds_id, timeout=3600).status, flush=True)
