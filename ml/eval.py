"""Score extraction on the frozen test set (data/test/test.jsonl, never used for training).
Usage: python eval.py name=model_id [name=model_id ...]
       python eval.py --app    (runs the app's own extraction, no form hint; writes out/eval_app.json)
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
            return abs(float(0 if a is None else a) - float(b)) <= 1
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


def app_eval():
    """Score the extraction the app really runs: rules, then the model, then validation and merge.
    No instruction hint and no few-shot examples beyond what the app sends. Amounts the notice does not state
    come back as null in the app, so null counts as equal to a reference 0."""
    sys.path.insert(0, os.path.join(HERE, "..", "api"))
    load_dotenv(os.path.join(HERE, "..", "api", ".env"))
    from app.extract import extract_from_text, extract_rules
    test = [json.loads(l) for l in open(os.path.join(HERE, "data/test/test.jsonl"), encoding="utf-8")]

    def score(run):
        form_ok, hits, lat, used = 0, 0, [], 0
        for r in test:
            t0 = time.time()
            n = run(r["text"])
            lat.append(int((time.time() - t0) * 1000))
            pred = n.model_dump(by_alias=True)
            used += n.extracted_by != "rules"
            form_ok += pred.get("form") == r["target"]["form"]
            hits += sum(same(p, get(pred, p), get(r["target"], p)) for p in FIELDS)
        k = len(test)
        return dict(n=k, form_acc=round(form_ok / k, 3), field_acc=round(hits / (k * len(FIELDS)), 3),
                    model_used_rate=round(used / k, 3), latency_ms=int(sorted(lat)[len(lat) // 2]))

    res = dict(run_at=datetime.now().astimezone().isoformat(timespec="seconds"), test_file="data/test/test.jsonl",
               mode="app", app=score(extract_from_text), rules_only=score(extract_rules))
    print(json.dumps(res, indent=2))
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    json.dump(res, open(os.path.join(HERE, "out/eval_app.json"), "w"), indent=2)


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
    app_eval() if sys.argv[1:] == ["--app"] else main(sys.argv[1:])
