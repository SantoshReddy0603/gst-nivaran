import json
from pathlib import Path

import pytest

from app import llm
from app.extract import clean_model_fields, extract_from_text, extract_rules

NOTICE = (Path(__file__).parent / "fixtures" / "plain_asmt10.txt").read_text()

MODEL_JSON = {
    "form": "ASMT-10", "gstin": "36AAKFS1234H1Z9", "legal_name": "Shree Ganesh Traders",
    "reference_no": "ZD3611250123456", "issue_date": "2025-11-28", "reply_due_date": "2025-12-28",
    "tax_period": {"from": "2024-04-01", "to": "2025-03-31", "label": "FY 2024-25"},
    "amounts": {"tax": 51100, "interest": None, "penalty": None, "total": 51100,
                "by_head": {"igst": 8200, "cgst": 21450, "sgst": 21450, "cess": None}},
    "discrepancies": [{"description": "ITC claimed in GSTR-3B exceeds ITC in GSTR-2B", "amount": "51,100"}],
}


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.delenv("ADAPTION_API_KEY", raising=False)


def test_rules_read_inline_date_and_amounts():
    n = extract_rules(NOTICE)
    assert n.issue_date == "2025-11-28" and n.reply_due_date == "2025-12-28"
    assert n.amounts.tax == 51100 and n.amounts.total == 51100
    assert (n.amounts.by_head.cgst, n.amounts.by_head.sgst, n.amounts.by_head.igst) == (21450, 21450, 8200)
    assert n.amounts.interest is None and n.amounts.penalty is None
    assert n.discrepancies[0].amount == 51100


def test_due_date_is_not_taken_as_issue_date():
    n = extract_rules("FORM GST ASMT-10\nReference No.: ZD3611250123456\nDue date: 03-01-2026\n")
    assert n.issue_date is None and n.reply_due_date == "2026-01-03"


def test_model_answer_with_nulls_and_fences_is_used(monkeypatch):
    monkeypatch.setenv("ADAPTION_API_KEY", "x")
    monkeypatch.setattr(llm, "complete", lambda *a, **k: "```json\n" + json.dumps(MODEL_JSON) + "\n```")
    # text the rules cannot read amounts from, so the model has to supply them
    text = NOTICE.replace("CGST Rs 21,450 SGST Rs 21,450 IGST Rs 8,200 Total Rs 51,100", "see annexure")
    n = extract_from_text(text)
    assert n.extracted_by != "rules"
    assert n.amounts.tax == 51100 and n.amounts.by_head.cess == 0.0
    assert n.amounts.interest is None and n.amounts.penalty is None


def test_clean_model_fields_coerces_numbers():
    out = clean_model_fields({"amounts": {"tax": "1,200", "interest": None, "penalty": "abc", "total": True,
                                          "by_head": {"igst": None, "cgst": "600"}},
                              "discrepancies": [{"description": "x", "amount": "Rs 5"}]})
    assert out["amounts"] == {"tax": 1200.0, "interest": None, "penalty": None, "total": None,
                              "by_head": {"igst": 0.0, "cgst": 600.0, "sgst": 0.0, "cess": 0.0}}
    assert out["discrepancies"][0]["amount"] == 5.0


def test_amounts_not_stated_stay_null():
    n = extract_rules("FORM GST ASMT-10\nTotal difference in ITC: Rs 5,000\n")
    assert n.amounts.tax == 5000 and n.amounts.interest is None and n.amounts.penalty is None


def test_reply_omits_empty_lines():
    from app.models import NoticeExtraction, Taxpayer
    from app.reply import draft_reply
    n = NoticeExtraction(form="ASMT-10")
    body = draft_reply(n, None, Taxpayer()).body
    assert "Address" not in body and "GSTIN:" not in body and "Taxpayer:" not in body
    assert " - " not in body.split("Respected")[0] and "dated" not in body.split("Respected")[0]
    full = draft_reply(NoticeExtraction(form="ASMT-10", reference_no="ZD1", issue_date="2025-11-28",
                                        gstin="29ABCDE1234F1Z5"), None, Taxpayer(address="Mysuru")).body
    assert "Address: Mysuru" in full and "GSTIN: 29ABCDE1234F1Z5" in full and "ZD1 dated 28 Nov 2025" in full


def _sample(sid):
    from fastapi.testclient import TestClient

    from app.main import app
    c = TestClient(app)
    r = c.post("/api/notice/extract", json={"sample_id": sid})
    assert r.status_code == 200, r.text
    return c, r.json()


def test_drc01c_sample_extracts_and_reconciles():
    c, n = _sample("drc01c-itc")
    assert n["form"] == "DRC-01C" and n["reply_form"] == "DRC-01C Part B" and n["severity"] == "pre_demand"
    assert n["issue_date"] == "2026-12-10" and n["reply_due_date"] == "2026-12-17"  # 7 days
    assert n["amounts"]["tax"] == 66006.0 and n["amounts"]["interest"] is None and n["confidence"] == 1.0
    assert "SAMPLE" in n["raw_text"]
    rec = c.post("/api/reconcile", json={"sample_id": "drc01c-itc"}).json()
    assert rec["summary"]["excess_itc"] == 66006.0 and rec["interest"]["lines"]
    assert c.get("/api/samples/drc01c-itc/files/gstr2b.json").status_code == 200


def test_drc01b_sample_extracts_and_links_to_outward():
    c, n = _sample("drc01b-outward")
    assert n["form"] == "DRC-01B" and n["reply_form"] == "DRC-01B Part B"
    assert n["reply_due_date"] == "2026-12-17" and n["amounts"]["tax"] == 36000.0
    assert n["discrepancies"][0]["amount"] == 36000.0 and n["confidence"] == 1.0
    out = c.post("/api/reconcile/outward", json={"sample_id": "drc01b-outward"}).json()
    assert out["summary"]["short_paid_total"] == n["amounts"]["tax"]


@pytest.mark.parametrize("sid,part", [("drc01c-itc", "Rule 88D"), ("drc01b-outward", "DRC-03")])
def test_new_forms_explain_and_reply(sid, part):
    c, n = _sample(sid)
    for lang in ("en", "hi"):
        e = c.post("/api/notice/explain", json={"notice": n, "lang": lang}).json()
        assert e["lang"] == lang and len(e["steps"]) >= 4 and e["deadline"]["date"] == "2026-12-17"
    d = c.post("/api/reply/draft", json={"notice": n, "lang": "en"}).json()
    assert d["form"] == n["form"] + " Part B" and "Part B" in d["subject"] and part in d["body"] + str(d["citations"])
    assert c.post("/api/reply/pdf", json=d).content[:4] == b"%PDF"


def test_drc01c_reply_with_reconciliation_and_drc01b_with_outward():
    c, n = _sample("drc01c-itc")
    rec = c.post("/api/reconcile", json={"sample_id": "drc01c-itc"}).json()
    d = c.post("/api/reply/draft", json={"notice": n, "reconciliation": rec}).json()
    assert "DRC-03" in d["body"] and "Annexure A: invoice-wise reconciliation (purchase register vs GSTR-2B)" in d["annexures"]
    c, n = _sample("drc01b-outward")
    out = c.post("/api/reconcile/outward", json={"sample_id": "drc01b-outward"}).json()
    d = c.post("/api/reply/draft", json={"notice": n, "reconciliation": out}).json()
    assert "2025-07" in d["body"] and not any("Annexure A" in a for a in d["annexures"])
    assert c.post("/api/reply/pdf", json={**d, "reconciliation": out}).content[:4] == b"%PDF"


def test_samples_have_cached_explanations_in_all_languages():
    import json as j

    from app.explain import CACHE_FILE, LANG_NAME
    cache = j.loads(CACHE_FILE.read_text(encoding="utf-8"))
    for sid in ("drc01c-itc", "drc01b-outward"):
        _, n = _sample(sid)
        assert set(cache[f"{n['form']}|{n['reference_no']}"]) == set(LANG_NAME)
