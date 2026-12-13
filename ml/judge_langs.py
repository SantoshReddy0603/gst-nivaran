"""Score the translated explanation and answer rows with an Adaption custom eval (judge rubric).
Usage: python judge_langs.py <dataset_id> <name> [pairs [<dataset_id> <name> ...]]   starts one eval and waits for it"""
import os
import re
import sys
import time
from dotenv import load_dotenv
from adaption import Adaption, RateLimitError

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "api", ".env"))
RUBRIC = (
    "You are checking a plain-language explanation or answer about an Indian GST notice, written for a small trader. "
    "Score each row from 0 to 10 as a whole number, the average of five checks rounded to the nearest integer. "
    "1. Plain words: a shopkeeper with no tax training can follow it, with short sentences and no needless jargon. "
    "2. Numbers grounded: every amount, date, section and rule number in the answer also appears in the prompt or in "
    "the original answer, with no new number added or changed. "
    "3. Deadline: any reply or payment date or number of days is the same as in the original answer. "
    "4. Next step: the action it tells the trader to take (pay through DRC-03, reply in the named form, check with a CA) "
    "is the same as in the original answer. "
    "5. Language: the answer is written in the same language as the question, and form names such as DRC-01A and GSTIN "
    "stay as written. "
    "Give 10 only when all five hold. Give 0 when the answer contradicts the original or states a new legal fact.")
# per-language files hold only the translated pairs, so there is no original answer to compare with
if len(sys.argv) > 3 and sys.argv[3] == "pairs":
    RUBRIC = (RUBRIC.replace("in the prompt or in the original answer", "in the prompt or are form and section names")
              .replace("is the same as in the original answer", "is a correct step for that notice and is not invented")
              .replace("Give 0 when the answer contradicts the original or states a new legal fact.",
                       "Give 0 when the answer states a new legal fact."))
c = Adaption()
# usage: ids and names come as pairs after the mode word; launches are rate limited, so wait and retry
mode = sys.argv[3] if len(sys.argv) > 3 else ""
jobs = [(sys.argv[1], sys.argv[2])] + [(sys.argv[k], sys.argv[k + 1]) for k in range(4, len(sys.argv) - 1, 2)]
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
