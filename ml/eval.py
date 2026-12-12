"""Score extraction on the frozen test set (data/test/test.jsonl, never used for training).
Usage: python eval.py name=model_id [name=model_id ...]
Every model is called through Adaption responses.create with the same instruction; the hosted gemma gets two
few-shot examples from the seed set. Writes out/eval.json and updates out/model_card.json."""
import json
import os
import re
import sys
import time
from datetime import datetime

from dotenv import load_dotenv
from adaption import Adaption
from common import INSTRUCTION, prompt_for

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(HERE, ".env"))
FIELDS = ["form", "form_title", "severity", "gstin", "legal_name", "reference_no", "issue_date", "reply_due_date",
          "tax_period.from", "tax_period.to", "tax_period.label", "sections", "amounts.tax", "amounts.interest",
          "amounts.penalty", "amounts.total", "amounts.by_head.igst", "amounts.by_head.cgst", "amounts.by_head.sgst",
          "amounts.by_head.cess", "discrepancies", "reply_form"]


def get(d, path):
    for k in path.split("."):
        d = d.get(k) if isinstance(d, dict) else None
    return d


def same(path, a, b):
    if path.startswith("amounts."):
        try:
            return abs(float(a) - float(b)) <= 1
        except (TypeError, ValueError):
            return False
    if path == "discrepancies":
        try:
            return sorted(round(float(x["amount"])) for x in a) == sorted(round(float(x["amount"])) for x in b)
        except Exception:
            return False
    if path == "sections":
        return isinstance(a, list) and sorted(map(str, a)) == sorted(map(str, b))
    return a == b


def parse(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except Exception:
        return None


HINT = (" Use hyphenated form codes exactly like ASMT-10, DRC-01A, REG-17, GSTR-3B. severity must be one of "
        "scrutiny, pre_demand, demand, cancellation, compliance. tax_period.label is like 'FY 2024-25' or 'Jul 2025'.")


def shots():
    rows = [json.loads(l) for l in open(os.path.join(HERE, "data/seed/seed.jsonl"), encoding="utf-8")][:2]
    return "\n\n".join("EXAMPLE NOTICE:\n%s\nEXAMPLE JSON:\n%s" % (r["text"], json.dumps(r["target"], ensure_ascii=False))
                       for r in rows)


def call(c, model, text):
    few = model.startswith("gemma")
    ins = INSTRUCTION + (HINT + "\n\n" + shots() if few else "")
    t0 = time.time()
    try:
        r = c.responses.create(model=model, instructions=ins, input="NOTICE:\n" + text)
        out = r.output_text
    except Exception as e:
        out = ""
        print("  call error:", str(e)[:120])
    return parse(out), int((time.time() - t0) * 1000)


def main(specs):
    c = Adaption()
    test = [json.loads(l) for l in open(os.path.join(HERE, "data/test/test.jsonl"), encoding="utf-8")]
    results = []
    for spec in specs:
        name, model = spec.split("=", 1)
        form_ok, hits, lat, valid = 0, 0, [], 0
        for r in test:
            pred, ms = call(c, model, r["text"])
            lat.append(ms)
            if pred:
                valid += 1
                form_ok += pred.get("form") == r["target"]["form"]
                hits += sum(same(p, get(pred, p), get(r["target"], p)) for p in FIELDS)
        n = len(test)
        res = dict(name=name, model=model, form_acc=round(form_ok / n, 3), field_acc=round(hits / (n * len(FIELDS)), 3),
                   json_valid=round(valid / n, 3), latency_ms=int(sorted(lat)[len(lat) // 2]), n=n)
        results.append(res)
        print(res, flush=True)
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    print("\nrun %s on data/test/test.jsonl (%d notices)" % (stamp, len(test)))
    print("%-14s %9s %9s %10s %11s" % ("model", "form_acc", "field_acc", "json_valid", "p50_ms"))
    for r in results:
        print("%-14s %9.3f %9.3f %10.3f %11d" % (r["name"], r["form_acc"], r["field_acc"], r["json_valid"], r["latency_ms"]))
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    json.dump(dict(run_at=stamp, test_file="data/test/test.jsonl", results=results),
              open(os.path.join(HERE, "out/eval.json"), "w"), indent=2)
    card_path = os.path.join(HERE, "out/model_card.json")
    card = json.load(open(card_path)) if os.path.exists(card_path) else {}
    card["eval"] = [dict(name=r["name"], form_acc=r["form_acc"], field_acc=r["field_acc"], latency_ms=r["latency_ms"]) for r in results]
    json.dump(card, open(card_path, "w"), indent=2)


if __name__ == "__main__":
    main(sys.argv[1:])
