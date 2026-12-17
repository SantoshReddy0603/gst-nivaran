"""Judge score per language: adapt one dataset per language (English rows translated), then run the judge on it.
Launches are rate limited, so each one waits and retries; progress is kept in data/train/judge_each.json.
Usage: python judge_each.py [lang ...]"""
import json
import os
import re
import sys
import time

from adaption import Adaption, APIConnectionError, RateLimitError
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(HERE, "..", "api", ".env"))
STATE = os.path.join(HERE, "data", "train", "judge_each.json")
SRC = os.path.join(HERE, "data", "train", "explain_en.csv")
LANGS = ["hi", "kn", "ta", "te", "mr", "gu", "bn"]
COLS = {"prompt": "prompt", "completion": "completion"}
RUBRIC = re.search(r"RUBRIC = \((.*?)\)\n#", open(os.path.join(HERE, "judge_langs.py"), encoding="utf-8").read(), re.S)
RUBRIC = "".join(re.findall(r'"([^"]*)"', RUBRIC.group(1)))
c = Adaption()
state = json.load(open(STATE)) if os.path.exists(STATE) else {}


def save():
    json.dump(state, open(STATE, "w"), indent=1)


def launch(call):
    while True:
        try:
            return call()
        except RateLimitError as err:
            m = re.search(r"Retry after (\d+)", str(err))
            wait = int(m.group(1)) + 5 if m else 120
            print("launch limit, waiting", wait, "s", flush=True)
            time.sleep(wait)


def step(lang):
    """Move one language as far as it goes without waiting on a running job. True when finished."""
    s = state.setdefault(lang, {})
    if s.get("score") is not None or s.get("failed"):
        return True
    if not s.get("dataset_id"):
        ds = c.datasets.upload_file(SRC, name=f"gst-explain-each-{lang}", processing_mode="raw", column_mapping=COLS)
        c.datasets.wait_for_completion(ds.dataset_id)
        launch(lambda: c.datasets.adapt(ds.dataset_id, column_mapping=COLS, recipe_specification={
            "recipes": {"prompt_rephrase": False, "deduplication": False, "reasoning_traces": False}},
            translate={"languages": [lang], "sample_rate": 1.0}))
        s["dataset_id"] = ds.dataset_id
        print(lang, "adapt started", ds.dataset_id, flush=True)
    elif not s.get("custom_eval_id"):
        st = c.datasets.get(s["dataset_id"]).status
        if st == "failed":
            s["failed"] = "adapt"
        if st == "succeeded":
            e = launch(lambda: c.datasets.custom_evals.create(s["dataset_id"], judge_prompt=RUBRIC,
                                                              name=f"gst-judge-each-{lang}"))
            s["custom_eval_id"] = e.custom_eval_id
            print(lang, "judge started", e.custom_eval_id, flush=True)
    else:
        e = c.datasets.custom_evals.get(s["custom_eval_id"], dataset_id=s["dataset_id"])
        if e.status not in ("pending", "running"):
            if e.status == "succeeded":
                s.update(score=e.score_after, original=e.score_before, rows=e.scored_rows)
            else:
                s["failed"] = f"judge: {e.error_message}"
            print(lang, e.status, e.score_before, e.score_after, e.scored_rows, flush=True)
    save()
    return bool(s.get("score") is not None or s.get("failed"))


if __name__ == "__main__":
    todo = sys.argv[1:] or LANGS
    while todo:
        for lang in list(todo):
            try:
                if step(lang):
                    todo.remove(lang)
            except APIConnectionError:  # progress is saved, so the next round picks it up
                print(lang, "connection dropped, trying again", flush=True)
                time.sleep(60)
        time.sleep(15)
    print(json.dumps(state, indent=1))
