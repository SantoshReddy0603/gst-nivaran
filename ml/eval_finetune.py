"""Score Qwen3.5-2B base and the Adaption LoRA fine-tune on data/test/test.jsonl with the eval.py metric.

Usage: python eval_finetune.py <adapter_dir>
The adapter dir is the AutoScientist checkpoint (adapter_config.json, adapter_model.safetensors, tokenizer).
Needs a CUDA GPU with about 5 GB free, plus torch, transformers>=5, peft, safetensors.
Writes out/eval_finetune.json.
"""
import json
import os
import re
import shutil
import sys
import tempfile
import time
import types

import torch
from peft import PeftModel
from safetensors.torch import load_file, save_file
from transformers import AutoModelForCausalLM, AutoTokenizer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.modules.setdefault("adaption", types.SimpleNamespace(Adaption=None))  # eval.py imports the SDK; not needed here
from common import prompt_for  # noqa: E402
from eval import FIELDS, get, parse, same  # noqa: E402

BASE = "Qwen/Qwen3.5-2B"
FORM = re.compile(r"(ASMT|DRC|REG|GSTR|CMP|ADT|RFD|MOV|PMT|ITC)\s*[-‐-–]?\s*(\d{1,2}[A-D]?)", re.I)


def text_only_adapter(src: str) -> str:
    """The checkpoint was saved on the multimodal wrapper; rename its keys for the text-only model."""
    dst = tempfile.mkdtemp()
    shutil.copytree(src, dst, dirs_exist_ok=True)
    sd = load_file(os.path.join(src, "adapter_model.safetensors"))
    save_file({k.replace("model.language_model.", "model."): v for k, v in sd.items()},
              os.path.join(dst, "adapter_model.safetensors"))
    return dst


def norm_form(v):
    m = FORM.search(v or "")
    return f"{m.group(1).upper()}-{m.group(2).upper()}" if m else v


def main(adapter: str) -> None:
    tok = AutoTokenizer.from_pretrained(adapter)
    model = AutoModelForCausalLM.from_pretrained(BASE, dtype=torch.bfloat16, device_map="cuda")
    model = PeftModel.from_pretrained(model, text_only_adapter(adapter), autocast_adapter_dtype=False).eval()
    test = [json.loads(line) for line in open(os.path.join(HERE, "data/test/test.jsonl"), encoding="utf-8")]

    def run(text):
        msgs = [{"role": "user", "content": prompt_for(text)}]
        ids = tok.apply_chat_template(msgs, add_generation_prompt=True, enable_thinking=False, return_tensors="pt")
        ids = (ids["input_ids"] if hasattr(ids, "keys") else ids).to("cuda")
        with torch.no_grad():
            out = model.generate(ids, max_new_tokens=768, do_sample=False)
        return tok.decode(out[0][ids.shape[1]:], skip_special_tokens=True)

    results = []
    for name in ("Qwen3.5-2B + Adaption LoRA", "Qwen3.5-2B base"):
        form_ok = hits = 0
        lat = []
        for i, r in enumerate(test, 1):
            t0 = time.time()
            if name.endswith("base"):
                with model.disable_adapter():
                    pred = parse(run(r["text"]))
            else:
                pred = parse(run(r["text"]))
            lat.append(int((time.time() - t0) * 1000))
            if pred:
                form_ok += norm_form(pred.get("form")) == r["target"].get("form")
                hits += sum(same(p, get(pred, p), get(r["target"], p)) for p in FIELDS)
            if i % 10 == 0:
                print(name, i, "field_acc so far", round(hits / (i * len(FIELDS)), 3), flush=True)
        n = len(test)
        lat.sort()
        results.append(dict(name=name, form_acc=round(form_ok / n, 3), field_acc=round(hits / (n * len(FIELDS)), 3),
                            latency_ms=lat[n // 2]))
        print(results[-1], flush=True)
    out = dict(test_file="data/test/test.jsonl", hardware=torch.cuda.get_device_name(0) + ", bf16, greedy", results=results)
    json.dump(out, open(os.path.join(HERE, "out/eval_finetune.json"), "w"), indent=2)


if __name__ == "__main__":
    main(sys.argv[1])
