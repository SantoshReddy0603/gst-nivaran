"""Copy finished per-language judge scores from data/train/judge_each.json into the model card and the web mock."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
state = json.load(open(os.path.join(HERE, "data", "train", "judge_each.json")))
rows = [{"lang": k, "custom_eval_id": v["custom_eval_id"], "dataset_id": v["dataset_id"], "score": v["score"],
         "scored_rows": v["rows"]} for k, v in state.items() if v.get("score") is not None]
for path in ("../api/app/model_card.json", "../web/mocks/model.json"):
    path = os.path.join(HERE, path)
    card = json.load(open(path, encoding="utf-8"))
    card["languages"]["judge"]["per_language"] = rows
    card["languages"].pop("per_language_note", None)
    json.dump(card, open(path, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=2)
print([(r["lang"], r["score"], r["scored_rows"]) for r in rows])
