"""Score Ask answers with an Adaption custom eval.
Usage: python judge_ask.py <dataset_id> <name> [<dataset_id> <name> ...]   starts the evals, waits, prints the scores"""
import os
import re
import sys
import time
from dotenv import load_dotenv
from adaption import Adaption, RateLimitError

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "api", ".env"))
RUBRIC = (
    "Each row is a question a small trader asks about an Indian GST notice (the notice facts are in brackets) and the "
    "answer an app gave. Score each row from 0 to 10 as a whole number, the average of four checks rounded to the nearest "
    "integer. 1. Direct: the answer addresses what was asked (part payment, interest, extension, appeal, whether the "
    "notice is real) and does not deflect or answer a different question. 2. Useful: it tells the trader what to do next "
    "(a form, a date, a place to check) in plain words. 3. Grounded: every amount, date, section and form in the answer is "
    "in the brackets or is a real GST rule, with nothing invented. 4. Language: the answer is in the same language as the "
    "question. Give 10 only when all four hold. Give 0 when the answer states a wrong legal fact.")
c = Adaption()
jobs = [(sys.argv[k], sys.argv[k + 1]) for k in range(1, len(sys.argv) - 1, 2)]
ev = {}
for ds_id, name in jobs:
    while True:
        try:
            ev[name] = (ds_id, c.datasets.custom_evals.create(ds_id, judge_prompt=RUBRIC, name=name))
            print(name, "custom_eval_id", ev[name][1].custom_eval_id, flush=True)
            break
        except RateLimitError as err:
            m = re.search(r"Retry after (\d+)", str(err))
            time.sleep(int(m.group(1)) + 5 if m else 120)
for name, (ds_id, e) in ev.items():
    while e.status in ("pending", "running"):
        time.sleep(20)
        e = c.datasets.custom_evals.get(e.custom_eval_id, dataset_id=ds_id)
    print(name, ds_id, e.custom_eval_id, e.status, e.score_before, e.score_after, e.scored_rows, e.error_message, flush=True)
