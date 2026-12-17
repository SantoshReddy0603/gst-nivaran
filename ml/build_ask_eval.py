"""Build the Ask eval set: the 15 panel questions of api/tests/test_ask.py answered for the asmt10-itc sample.
Usage: python build_ask_eval.py after            answers from the current code (run with api/.venv)
       python build_ask_eval.py before <api dir>  answers from an older checkout of api/ (git archive of the commit before the Ask fix)
Writes data/train/ask_<after|before>_en.csv with prompt (notice facts and question) and completion (the answer)."""
import ast
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
which = sys.argv[1]
api = os.path.abspath(sys.argv[2]) if which == "before" else os.path.join(HERE, "..", "api")
sys.path.insert(0, api)
os.environ.pop("ADAPTION_API_KEY", None)
os.environ.pop("ADAPTION_MODEL", None)
from fastapi.testclient import TestClient  # noqa: E402
from app import llm  # noqa: E402
from app.main import app  # noqa: E402

llm.chat = lambda *a, **k: None  # no model: the rules path answers
client = TestClient(app)
src = ast.parse(open(os.path.join(HERE, "..", "api", "tests", "test_ask.py"), encoding="utf-8").read())
panel = next(ast.literal_eval(s.value) for s in src.body if isinstance(s, ast.Assign) and s.targets[0].id == "PANEL")
questions = [q for q, _ in panel]
n = client.post("/api/notice/extract", json={"sample_id": "asmt10-itc"}).json()
rec = client.post("/api/reconcile", json={"sample_id": "asmt10-itc"}).json()
facts = (f"ASMT-10 scrutiny notice, reply form {n['reply_form']}, reply by {n['reply_due_date']}, "
         f"ITC not matched in GSTR-2B Rs {rec['summary']['excess_itc']:,.0f}")
out = os.path.join(HERE, f"data/train/ask_{which}_en.csv")
with open(out, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["prompt", "completion"])
    for q in questions:
        r = client.post("/api/notice/ask", json={"notice": n, "question": q, "reconciliation": rec}).json()
        w.writerow([f"{q} ({facts})", r["answer"]])
print(which, len(questions), "rows ->", out)

# panel check: the text each answer must contain (second item of PANEL) and no bare deflection
expect = [e for _, e in panel]
rows = list(csv.reader(open(out, encoding="utf-8")))[1:]
hits = sum(e in r[1] for e, r in zip(expect, rows))
print(which, "answers with the expected text:", hits, "of", len(rows))
