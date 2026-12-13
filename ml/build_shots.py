"""Write api/app/shots.json: two worked examples per form, taken from the seed notices, for the live extraction prompt.
Picks the two shortest seed notices per form that state a tax amount, so the prompt stays small."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
rows = [json.loads(l) for l in open(os.path.join(HERE, "data/seed/seed.jsonl"), encoding="utf-8")]
shots = {}
for form in sorted({r["target"]["form"] for r in rows}):
    pool = [r for r in rows if r["target"]["form"] == form and (r["target"].get("amounts") or {}).get("tax")]
    pool = sorted(pool or [r for r in rows if r["target"]["form"] == form], key=lambda r: len(r["text"]))[:2]
    for r in pool:
        a = r["target"].get("amounts")
        if a and not any(a[k] for k in ("tax", "interest", "penalty", "total")):
            r["target"] = {**r["target"], "amounts": None}  # the app reads an unstated amount as null, not 0
    shots[form] = [{"text": r["text"], "fields": r["target"]} for r in pool]
out = os.path.join(HERE, "..", "api", "app", "shots.json")
json.dump(shots, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print({f: [len(s["text"]) for s in v] for f, v in shots.items()})
