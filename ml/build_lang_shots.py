"""Write api/app/shots_lang.json: one explanation and one answer per language, taken from the Adaption translation of
the English sample explanations (data/train/explain_adapted.jsonl, from adapt_langs.py --run). Digits are written
as 0-9, as the app writes them."""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
INDIC = {c: str(i) for base in (0x966, 0x9E6, 0xA66, 0xAE6, 0xB66, 0xBE6, 0xC66, 0xCE6) for i, c in
         enumerate(chr(base + k) for k in range(10))}
ascii_digits = lambda s: "".join(INDIC.get(ch, ch) for ch in s)
rows = [json.loads(l) for l in open(os.path.join(HERE, "data/train/explain_adapted.jsonl"), encoding="utf-8")]
out = {}
for lang in sorted({r["target_language_code"] for r in rows} - {"original"}):
    mine = [r for r in rows if r["target_language_code"] == lang]
    asks = sorted((r for r in mine if len(r["prompt"]) < 80 and "ASMT-10" in r["prompt"]), key=lambda r: len(r["completion"]))
    expl = sorted((r for r in mine if len(r["prompt"]) >= 80 and "DRC-01A" in r["prompt"]), key=lambda r: len(r["completion"]))
    out[lang] = {"explain": ascii_digits(expl[0]["completion"]), "ask": ascii_digits(asks[0]["completion"])}
json.dump(out, open(os.path.join(HERE, "..", "api", "app", "shots_lang.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print({k: (len(v["explain"]), len(v["ask"])) for k, v in out.items()})
