import json
from collections import defaultdict, deque

import pytest
from fastapi.testclient import TestClient

from app import llm, main
from app.main import app

client = TestClient(app)
NOTICE = client.post("/api/notice/extract", json={"sample_id": "asmt10-itc"}).json()
REC = client.post("/api/reconcile", json={"sample_id": "asmt10-itc"}).json()


@pytest.fixture(autouse=True)
def model_on(monkeypatch):
    monkeypatch.setenv("ADAPTION_API_KEY", "x")
    monkeypatch.setattr(main, "_hits", defaultdict(deque))  # these tests must not use up the shared rate limit
    monkeypatch.setattr(llm, "complete", lambda *a, **k: None)  # the single-call answer path stays off


def scripted(monkeypatch, tool, args, final):
    """A fake model: first turn calls one tool, second turn writes final(tool_result)."""
    def chat(messages, tools):
        done = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
        if not done:
            return {"content": None, "tool_calls": [{"id": "c1", "name": tool, "arguments": json.dumps(args)}]}
        return {"content": final(done[0]), "tool_calls": []}
    monkeypatch.setattr(llm, "chat", chat)


def ask(q, lang="en", rec=REC):
    r = client.post("/api/notice/ask", json={"notice": NOTICE, "question": q, "lang": lang, "reconciliation": rec})
    assert r.status_code == 200, r.text
    return r.json()


CASES = [
    ("How many days do I have left?", "days_left", {}, lambda r: f"Reply by {r['reply_due_date']}, {r['days_left']} days from today.", "en"),
    ("What is my GSTIN on this notice?", "get_notice_field", {"field": "gstin"}, lambda r: f"It is {r['value']}.", "en"),
    ("How much interest if I pay on 31 Dec 2026?", "interest_if_paid_on", {"date": "2026-12-31"},
     lambda r: f"Paying on 31 Dec 2026 costs Rs {r['interest']} interest at {r['rate_percent']}% a year.", "en"),
    ("What is section 61?", "lookup_section", {"id": "61"}, lambda r: r["summary"], "en"),
    ("Which invoices are missing in 2B?", "list_flagged", {"reason": "missing_in_2b"},
     lambda r: f"{r['count']} invoices are missing, with Rs {r['itc_at_risk']} of ITC at risk.", "en"),
    ("Tell me about supplier 27AAACD2222B1ZH", "supplier_summary", {"gstin": "27AAACD2222B1ZH"},
     lambda r: f"{r['name']} has {r['invoices']} flagged invoices out of {r['invoices_total']}.", "en"),
    ("What should I attach?", "what_to_attach", {}, lambda r: "Attach: " + "; ".join(r["documents"]), "en"),
    ("What do the checks say about this notice?", "notice_checks", {}, lambda r: f"The authenticity check level is {r['authenticity']['level']}.", "en"),
    ("मुझे कब तक जवाब देना है?", "days_left", {}, lambda r: f"जवाब की तारीख {r['reply_due_date']} है, यानी {r['days_left']} दिन बाकी।", "hi"),
    ("What is the total in the notice?", "get_notice_field", {"field": "total"}, lambda r: f"The total is Rs {r['value']}.", "en"),
]


@pytest.mark.parametrize("q,tool,args,final,lang", CASES)
def test_tool_questions(monkeypatch, q, tool, args, final, lang):
    scripted(monkeypatch, tool, args, final)
    r = ask(q, lang)
    assert r["model"] == llm.chat_model() and r["lang"] == lang
    assert [t["tool"] for t in r["trace"]] == [tool] and r["trace"][0]["line"].startswith(tool + "(")


def test_trace_shows_the_tool_call_and_its_result(monkeypatch):
    scripted(monkeypatch, "interest_if_paid_on", {"date": "2026-12-31"}, lambda r: f"Interest is Rs {r['interest']}.")
    line = ask("Interest if I pay on 31 Dec?")["trace"][0]["line"]
    assert "interest_if_paid_on(date=2026-12-31) ->" in line and "interest " in line


def test_invented_number_is_rejected_and_rules_answer(monkeypatch):
    scripted(monkeypatch, "days_left", {}, lambda r: "You must reply within 99999 days.")
    r = ask("How many days do I have left?")
    assert r["model"] == "rules" and r["trace"] == [] and "99999" not in r["answer"]


def test_answer_without_a_tool_call_is_rejected(monkeypatch):
    monkeypatch.setattr(llm, "chat", lambda m, t: {"content": "Reply within 30 days.", "tool_calls": []})
    assert ask("How many days do I have left?")["model"] == "rules"


def test_invented_section_is_rejected(monkeypatch):
    scripted(monkeypatch, "days_left", {}, lambda r: "Under Section 74A you reply by " + r["reply_due_date"])
    assert ask("How many days do I have left?")["model"] == "rules"


def test_invoice_tools_say_so_without_a_reconciliation(monkeypatch):
    scripted(monkeypatch, "list_flagged", {}, lambda r: r["error"])
    r = ask("Which invoices are flagged?", rec=None)
    assert r["trace"][0]["line"].startswith("list_flagged() -> error")


def test_model_failure_falls_back_to_rules(monkeypatch):
    monkeypatch.setattr(llm, "chat", lambda m, t: None)
    assert ask("How many days do I have left?")["model"] == "rules"
