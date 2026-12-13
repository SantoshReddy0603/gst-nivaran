"""Turn the English explanation and Ask answers of the sample notices into the other 7 languages with Adaption adapt.
Usage: python adapt_langs.py --upload      writes data/train/explain_en.csv and uploads it
       python adapt_langs.py --estimate    prices the translation
       python adapt_langs.py --run         runs it and waits
       python adapt_langs.py --each        one dataset per language (English rows + that language), for per-language
                                           judge scores; prints the dataset ids"""
import csv
import json
import os
import sys
from dotenv import load_dotenv
from adaption import Adaption

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "api"))
from app.explain import humanize_dates, Texts  # noqa: E402

load_dotenv(os.path.join(HERE, "..", "api", ".env"))
APP = os.path.join(HERE, "..", "api", "app", "cache")
LANGS = ["hi", "kn", "ta", "te", "mr", "gu", "bn"]
SAMPLE_RATE = 1.0
c = Adaption()


def rows():
    exp = json.load(open(os.path.join(APP, "explain.json"), encoding="utf-8"))
    ask = json.load(open(os.path.join(APP, "ask.json"), encoding="utf-8"))
    out = []
    for key, langs in exp.items():
        t = humanize_dates(Texts.model_validate(langs["en"]))
        form = key.split("|")[0]
        done = " ".join(f"{i}. {s}" for i, s in enumerate(t.steps, 1))
        out.append((f"Explain this {form} GST notice to a small trader in plain words: {t.headline}",
                    f"{t.what_it_means} {t.if_ignored} What to do: {done}"))
        for q, v in ask.get(key, {}).items():
            ans = humanize_dates(Texts(headline="", what_it_means=v["en"]["answer"], if_ignored="", steps=[],
                                       documents_needed=[])).what_it_means
            out.append((f"{q.capitalize()} ({form} notice)", ans))
    return out


def ds_id():
    return open(os.path.join(HERE, "data/train/explain_en.id")).read().strip()


mode = sys.argv[1] if len(sys.argv) > 1 else ""
if mode == "--upload":
    path = os.path.join(HERE, "data/train/explain_en.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["prompt", "completion"])
        w.writerows(rows())
    ds = c.datasets.upload_file(path, name="gst-explain-en-v1", processing_mode="raw",
                                column_mapping={"prompt": "prompt", "completion": "completion"})
    open(os.path.join(HERE, "data/train/explain_en.id"), "w").write(ds.dataset_id)
    print("dataset_id", ds.dataset_id)
    print(c.datasets.wait_for_completion(ds.dataset_id).status, len(rows()), "rows")
elif mode == "--each":
    from concurrent.futures import ThreadPoolExecutor
    path = os.path.join(HERE, "data/train/explain_en.csv")

    def one(lang):
        ds = c.datasets.upload_file(path, name=f"gst-explain-{lang}", processing_mode="raw",
                                    column_mapping={"prompt": "prompt", "completion": "completion"})
        c.datasets.wait_for_completion(ds.dataset_id)
        r = c.datasets.adapt(ds.dataset_id, column_mapping={"prompt": "prompt", "completion": "completion"},
                             recipe_specification={"recipes": {"prompt_rephrase": False, "deduplication": False,
                                                               "reasoning_traces": False}},
                             translate={"languages": [lang], "sample_rate": SAMPLE_RATE})
        final = c.datasets.wait_for_completion(ds.dataset_id, timeout=3600)
        return lang, r.dataset_id, final.status

    with ThreadPoolExecutor(len(LANGS)) as ex:
        for lang, out_id, status in ex.map(one, LANGS):
            print(lang, out_id, status, flush=True)
else:
    kw = dict(column_mapping={"prompt": "prompt", "completion": "completion"},
              recipe_specification={"recipes": {"prompt_rephrase": False, "deduplication": False,
                                                "reasoning_traces": False}},
              translate={"languages": LANGS, "sample_rate": SAMPLE_RATE})
    if mode == "--estimate":
        print(c.datasets.adapt(ds_id(), estimate=True, **kw))
    elif mode == "--run":
        r = c.datasets.adapt(ds_id(), job_specification={"idempotency_key": "gst-nivaran-langs-v1"}, **kw)
        print(r, flush=True)
        final = c.datasets.wait_for_completion(ds_id(), timeout=3600)
        print(final.status, final.row_count)
