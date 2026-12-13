"""Record what each reader extracts from a few held-out notices, for the Compare readers view.
Usage: python record_readers.py --hosted <adapter>   rules, gemma (eval.py prompt) and the app pipeline (api venv)
       python record_readers.py --qwen <adapter>     Qwen3.5-2B base and base + LoRA (GPU venv)
       python record_readers.py --build              merges them into api/app/readers.json
Each reader gets the same notices. Fields are scored with the same rule as eval.py."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
PICK = [0, 1, 3, 5]  # ASMT-10, DRC-01A, REG-17, GSTR-3A
SHOW = ["form", "severity", "gstin", "reference_no", "issue_date", "reply_due_date", "tax_period.label",
        "amounts.tax", "amounts.interest", "amounts.penalty", "amounts.total", "reply_form"]
OUT = os.path.join(HERE, "out")


def test_rows():
    rows = [json.loads(l) for l in open(os.path.join(HERE, "data/test/test.jsonl"), encoding="utf-8")]
    return [rows[i] for i in PICK]


def score(pred, ref, fields):
    from eval import get, same
    return {p: bool(pred) and bool(same(p, get(pred, p), get(ref, p))) for p in fields}


def record(name, preds, rows):
    from eval import FIELDS, get
    items = []
    for r, pred in zip(rows, preds):
        ok = score(pred, r["target"], FIELDS)
        items.append({"id": r["id"], "values": {p: get(pred, p) if pred else None for p in SHOW},
                      "ok": {p: ok[p] for p in SHOW}, "right": sum(ok.values()), "of": len(FIELDS)})
    return {"name": name, "items": items}


def hosted():
    from dotenv import load_dotenv
    load_dotenv(os.path.join(HERE, "..", "api", ".env"))
    sys.path.insert(0, os.path.join(HERE, "..", "api"))
    from adaption import Adaption
    from app.extract import extract_from_text, extract_rules
    from eval import call
    rows, c = test_rows(), Adaption()
    dump = lambda n: n.model_dump(by_alias=True)
    gem = [call(c, "gemma-4-31b-it", r["text"])[0] for r in rows]  # same prompt as the 60-notice eval
    res = [record("rules", [dump(extract_rules(r["text"])) for r in rows], rows),
           record("gemma", gem, rows),
           record("pipeline", [dump(extract_from_text(r["text"])) for r in rows], rows)]
    json.dump(res, open(os.path.join(OUT, "readers_hosted.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print([(x["name"], sum(i["right"] for i in x["items"])) for x in res])


def qwen(adapter):
    import types
    sys.modules.setdefault("adaption", types.SimpleNamespace(Adaption=None))  # eval.py imports the SDK; not needed here
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from eval import parse
    from eval_finetune import BASE, norm_form, text_only_adapter
    from common import prompt_for
    tok = AutoTokenizer.from_pretrained(adapter)
    model = AutoModelForCausalLM.from_pretrained(BASE, dtype=torch.bfloat16, device_map="cuda")
    model = PeftModel.from_pretrained(model, text_only_adapter(adapter), autocast_adapter_dtype=False).eval()
    rows = test_rows()

    def run(text):
        ids = tok.apply_chat_template([{"role": "user", "content": prompt_for(text)}], add_generation_prompt=True,
                                      enable_thinking=False, return_tensors="pt")
        ids = (ids["input_ids"] if hasattr(ids, "keys") else ids).to("cuda")
        with torch.no_grad():
            out = model.generate(ids, max_new_tokens=768, do_sample=False)
        pred = parse(tok.decode(out[0][ids.shape[1]:], skip_special_tokens=True))
        if pred:
            pred["form"] = norm_form(pred.get("form"))
        return pred

    lora = [run(r["text"]) for r in rows]
    with model.disable_adapter():
        base = [run(r["text"]) for r in rows]
    res = [record("qwen_base", base, rows), record("qwen_lora", lora, rows)]
    json.dump(res, open(os.path.join(OUT, "readers_qwen.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print([(x["name"], sum(i["right"] for i in x["items"])) for x in res])


def build():
    """Merge the recorded files with the aggregate scores already measured on all 60 notices."""
    load = lambda f: json.load(open(os.path.join(OUT, f), encoding="utf-8")) if os.path.exists(os.path.join(OUT, f)) else []
    rec = {x["name"]: x for x in load("readers_hosted.json") + load("readers_qwen.json")}
    app = load("eval_app.json")
    ft = {x["name"]: x for x in load("eval_finetune.json")["results"]}
    meta = {
        "rules": ("Rules only", app["rules_only"]["field_acc"]),
        "gemma": ("gemma-4-31b-it, 2 examples", load("eval.json")["results"][0]["field_acc"]),
        "pipeline": ("Our pipeline (rules + gemma + checks)", app["app"]["field_acc"]),
        "qwen_base": ("Qwen3.5-2B base", ft["Qwen3.5-2B base"]["field_acc"]),
        "qwen_lora": ("Qwen3.5-2B + Adaption LoRA", ft["Qwen3.5-2B + Adaption LoRA"]["field_acc"]),
    }
    from eval import get
    rows = test_rows()
    readers = [{"key": k, "label": meta[k][0], "field_acc_60": meta[k][1], "items": rec[k]["items"]}
               for k in meta if k in rec]
    out = {"n_eval": 60, "fields": SHOW,
           "notices": [{"id": r["id"], "form": r["target"]["form"],
                        "reference": {p: get(r["target"], p) for p in SHOW}} for r in rows],
           "readers": readers}
    json.dump(out, open(os.path.join(HERE, "..", "api", "app", "readers.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print([r["key"] for r in readers])


if __name__ == "__main__":
    {"--hosted": hosted, "--build": build}.get(sys.argv[1], lambda: qwen(sys.argv[2]))()
