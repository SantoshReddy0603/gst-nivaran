import io
import re
import json
from datetime import datetime
from pathlib import Path

import pdfplumber
import pytest
from fastapi.testclient import TestClient

from app import llm
from app.explain import IST, explain
from app.extract import extract_from_text, extract_rules, pdf_text
from app.main import app
from app.models import NoticeExtraction

S = Path(__file__).resolve().parents[1] / "samples"
client = TestClient(app)


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.delenv("ADAPTION_API_KEY", raising=False)


def extract(sid):
    r = client.post("/api/notice/extract", json={"sample_id": sid})
    assert r.status_code == 200, r.text
    return r.json()


def test_root_returns_small_json():
    r = client.get("/")
    assert r.status_code == 200 and r.json()["health"] == "/api/health"


def test_health_and_cors():
    r = client.get("/api/health", headers={"Origin": "https://gst-nivaran.vercel.app"})
    assert r.json() == {"status": "ok", "version": "1.0.0", "model": "rules"}
    assert r.headers["access-control-allow-origin"] == "https://gst-nivaran.vercel.app"
    assert "access-control-allow-origin" not in client.get("/api/health", headers={"Origin": "https://example.com"}).headers


def test_samples_list_and_files():
    lst = client.get("/api/samples").json()
    assert [s["id"] for s in lst] == ["asmt10-itc", "drc01a-itc", "reg17-nonfiling", "drc01-scn", "drc01c-itc",
                                      "drc01b-outward", "fake-notice"]
    assert lst[0]["has_reconciliation"] and not lst[1]["has_reconciliation"]
    assert lst[4]["has_reconciliation"] and lst[5]["has_outward"] and not lst[0]["has_outward"]
    for name, ctype in [("notice.pdf", "application/pdf"), ("gstr2b.json", "application/json"),
                        ("purchase_register.xlsx", "spreadsheetml")]:
        r = client.get(f"/api/samples/asmt10-itc/files/{name}")
        assert r.status_code == 200 and ctype in r.headers["content-type"] and len(r.content) > 500
    assert client.get("/api/samples/drc01a-itc/files/notice.pdf").status_code == 200
    r = client.get("/api/samples/drc01a-itc/files/gstr2b.json")
    assert r.status_code == 404 and r.json()["error"]["code"] == "file_not_found"
    assert client.get("/api/samples/nope/files/notice.pdf").status_code == 404
    assert client.get("/api/samples/asmt10-itc/files/../../app/main.py").status_code == 404


def test_sample_pdfs_are_watermarked():
    for sid in ("asmt10-itc", "drc01a-itc", "reg17-nonfiling"):
        assert "SAMPLE - FOR DEMONSTRATION ONLY" in pdf_text((S / sid / "notice.pdf").read_bytes())


def test_extract_asmt10():
    n = extract("asmt10-itc")
    assert n["form"] == "ASMT-10" and n["severity"] == "scrutiny" and n["reply_form"] == "ASMT-11"
    assert n["gstin"] == "29ABCDE1234F1ZW" and n["legal_name"] == "SAMPLE TRADERS"
    assert n["tax_period"] == {"from": "2024-04-01", "to": "2025-03-31", "label": "FY 2024-25"}
    assert n["issue_date"] == "2026-12-04" and n["reply_due_date"] == "2027-01-20"
    meta = json.loads((S / "meta.json").read_text())["asmt10-itc"]
    assert n["amounts"]["tax"] == meta["notice_amount"] == n["amounts"]["total"]
    assert round(sum(n["amounts"]["by_head"].values()), 2) == meta["notice_amount"]
    assert n["extracted_by"] == "stack/gst-nivaran" and "Section 61" in n["sections"] and n["confidence"] >= 0.9


def test_extract_drc01a_and_reg17():
    d = extract("drc01a-itc")
    assert d["form"] == "DRC-01A" and d["severity"] == "pre_demand" and d["reply_form"] == "DRC-01A Part B"
    assert d["amounts"]["tax"] == 118000 and d["amounts"]["interest"] == 14160 and d["amounts"]["total"] == 132160
    assert d["reply_due_date"] == "2027-01-18" and "Section 74A(8)" in d["sections"]
    r = extract("reg17-nonfiling")
    assert r["form"] == "REG-17" and r["severity"] == "cancellation" and r["reply_form"] == "REG-18"
    assert r["issue_date"] == "2026-12-08" and r["reply_due_date"] == "2027-01-15"
    assert r["tax_period"]["from"] == "2026-04-01" and r["tax_period"]["to"] == "2026-09-30"
    assert r["amounts"] is None


def test_extract_upload_pdf_and_text():
    pdf = (S / "reg17-nonfiling/notice.pdf").read_bytes()
    r = client.post("/api/notice/extract", files={"file": ("n.pdf", pdf, "application/pdf")})
    assert r.status_code == 200 and r.json()["form"] == "REG-17"
    r = client.post("/api/notice/extract", json={"text": pdf_text(pdf)})
    assert r.json()["form"] == "REG-17"


def test_extract_errors():
    r = client.post("/api/notice/extract", files={"file": ("n.txt", b"hello", "text/plain")})
    assert r.status_code == 415 and r.json()["error"]["code"] == "unsupported_file"
    r = client.post("/api/notice/extract", files={"file": ("n.pdf", b"%PDF-" + b"0" * 5_000_000, "application/pdf")})
    assert r.status_code == 413
    r = client.post("/api/notice/extract", json={})
    assert r.status_code == 400 and "error" in r.json()
    r = client.post("/api/notice/extract", json={"sample_id": "zzz"})
    assert r.status_code == 404


def test_image_without_key_is_ocr_unavailable():
    r = client.post("/api/notice/extract", files={"file": ("p.jpg", (S / "asmt10-itc/notice_photo.jpg").read_bytes() + b"\0",
                                                           "image/jpeg")})
    assert r.status_code == 503 and r.json()["error"]["code"] == "ocr_unavailable"


def test_uploaded_sample_file_skips_the_model(monkeypatch):
    monkeypatch.setenv("ADAPTION_API_KEY", "x")
    monkeypatch.setattr(llm, "complete", lambda *a, **k: (_ for _ in ()).throw(AssertionError("model called")))
    r = client.post("/api/notice/extract", files={"file": ("p.jpg", (S / "asmt10-itc/notice_photo.jpg").read_bytes(),
                                                           "image/jpeg")})
    assert r.status_code == 200 and r.json()["reference_no"] == "ZD2912260004821"


def test_image_with_ocr_stub(monkeypatch):
    text = pdf_text((S / "asmt10-itc/notice.pdf").read_bytes())
    monkeypatch.setenv("ADAPTION_API_KEY", "x")
    monkeypatch.setattr(llm, "complete", lambda *a, **k: text if k.get("image") else None)
    r = client.post("/api/notice/extract", files={"file": ("p.jpg", (S / "asmt10-itc/notice_photo.jpg").read_bytes() + b"\0",
                                                           "image/jpeg")})
    assert r.status_code == 200 and r.json()["form"] == "ASMT-10"


def test_llm_json_invalid_falls_back_to_rules(monkeypatch):
    text = "FORM GST ASMT-10\nWeak text with no fields"
    monkeypatch.setenv("ADAPTION_API_KEY", "x")
    monkeypatch.setattr(llm, "complete", lambda *a, **k: "not json at all")
    n = extract_from_text(text)
    assert n.extracted_by == "rules" and n.form == "ASMT-10"


def test_llm_json_valid_sets_extracted_by(monkeypatch):
    monkeypatch.setenv("ADAPTION_API_KEY", "x")
    monkeypatch.setenv("ADAPTION_EXTRACT_MODEL", "test-model")
    monkeypatch.setattr(llm, "complete", lambda *a, **k: '{"form": "ASMT-10", "gstin": "29ABCDE1234F1ZW", '
                                                       '"reference_no": "R1", "severity": "scrutiny"}')
    n = extract_from_text("FORM GST ASMT-10\nWeak text")
    assert n.extracted_by == "test-model" and n.reference_no == "R1"


def test_rules_on_unknown_text():
    n = extract_rules("hello world")
    assert n.form is None and n.confidence < 0.5


def test_explain_en_hi_and_fallback():
    n = extract("asmt10-itc")
    n["reference_no"] = "ZZ0000000000000"  # not a cached sample
    n["issue_date"] = "2020-01-01"
    en = client.post("/api/notice/explain", json={"notice": n, "lang": "en"}).json()
    assert en["lang"] == "en" and en["speech_lang"] == "en-IN" and len(en["steps"]) >= 4
    assert en["deadline"]["date"] == "2027-01-20" and isinstance(en["deadline"]["days_left"], int)
    assert any("Section 61" in c["label"] and c["url"].startswith("https://") for c in en["citations"])
    hi = client.post("/api/notice/explain", json={"notice": n, "lang": "hi"}).json()
    assert hi["lang"] == "hi" and hi["speech_lang"] == "hi-IN" and "ASMT-10" in hi["headline"]
    assert any("ऀ" <= ch <= "ॿ" for ch in hi["what_it_means"])
    kn = client.post("/api/notice/explain", json={"notice": n, "lang": "kn"}).json()
    assert kn["lang"] == "en"  # no model key: falls back to English
    assert client.post("/api/notice/explain", json={"notice": n, "lang": "xx"}).status_code == 422


def test_explain_days_left_in_ist():
    n = NoticeExtraction(form="REG-17", reply_due_date="2026-12-17", reply_form="REG-18")
    now = datetime(2026, 12, 11, 20, 0, tzinfo=IST)
    assert explain(n, "en", today=now).deadline.days_left == 6
    assert explain(n, "hi", today=now).deadline.rule.startswith("नोटिस")


def test_explain_all_forms():
    for sid in ("asmt10-itc", "drc01a-itc", "reg17-nonfiling"):
        for lang in ("en", "hi"):
            e = explain(NoticeExtraction(**extract(sid)), lang)
            assert e.headline and e.what_it_means and e.if_ignored and e.steps and e.documents_needed


def test_explain_llm_rewrite(monkeypatch):
    monkeypatch.setenv("ADAPTION_API_KEY", "x")
    out = {"headline": "h", "what_it_means": "w", "if_ignored": "i", "steps": ["s"], "documents_needed": ["d"]}
    monkeypatch.setattr(llm, "complete", lambda *a, **k: json.dumps(out))
    e = explain(NoticeExtraction(**extract("asmt10-itc")), "kn", use_cache=False)
    assert e.lang == "kn" and e.headline == "h" and e.deadline.date == "2027-01-20" and e.citations


def test_reconcile_sample():
    r = client.post("/api/reconcile", json={"sample_id": "asmt10-itc"})
    assert r.status_code == 200
    j = r.json()
    s = j["summary"]
    assert all(v > 0 for v in s["counts"].values())
    assert s["excess_itc"] == s["notice_amount"] == s["explained_amount"]
    assert j["suppliers"] and "GSTR-1" in j["suppliers"][0]["message"]
    assert {"status", "supplier_gstin", "invoice_no", "books", "gstr2b", "itc_at_risk", "note"} <= j["rows"][0].keys()
    assert client.post("/api/reconcile", json={"sample_id": "reg17-nonfiling"}).status_code == 404


def test_reconcile_upload_multiple_2b_files():
    d = S / "asmt10-itc"
    doc = json.loads((d / "gstr2b.json").read_text())
    sup = doc["data"]["docdata"]["b2b"]
    half = len(sup) // 2
    parts = []
    for i, chunk in enumerate((sup[:half], sup[half:])):
        x = json.loads(json.dumps(doc))
        x["data"]["docdata"]["b2b"] = chunk
        parts.append(("gstr2b", (f"m{i}.json", json.dumps(x).encode(), "application/json")))
    parts.append(("register", ("r.xlsx", (d / "purchase_register.xlsx").read_bytes(), "application/octet-stream")))
    meta = json.loads((S / "meta.json").read_text())["asmt10-itc"]
    r = client.post("/api/reconcile", files=parts, data={"notice_amount": str(meta["notice_amount"])})
    assert r.status_code == 200
    assert r.json()["summary"]["excess_itc"] == meta["notice_amount"]


def test_reconcile_upload_errors():
    r = client.post("/api/reconcile", files={"register": ("r.csv", b"a,b\n1,2\n", "text/csv")})
    assert r.status_code == 400 and r.json()["error"]["code"] == "missing_file"
    r = client.post("/api/reconcile", files=[("gstr2b", ("g.json", b"{bad", "application/json")),
                                             ("register", ("r.csv", b"a,b\n", "text/csv"))])
    assert r.status_code == 422 and r.json()["error"]["code"] == "bad_gstr2b"


def _recon_and_notice():
    return extract("asmt10-itc"), client.post("/api/reconcile", json={"sample_id": "asmt10-itc"}).json()


def test_reply_draft_and_pdf_all_forms():
    n, rec = _recon_and_notice()
    tp = {"name": "SAMPLE TRADERS", "gstin": n["gstin"], "address": "Sampleville", "signatory": "Proprietor"}
    r = client.post("/api/reply/draft", json={"notice": n, "reconciliation": rec, "taxpayer": tp, "lang": "en"})
    assert r.status_code == 200
    d = r.json()
    assert d["form"] == "ASMT-11" and "Annexure A" in d["annexures"][0] and "CA" in d["disclaimer"]
    assert "Section 61" in d["body"] and "Prayer" in d["body"] and d["citations"]
    p = client.post("/api/reply/pdf", json={**d, "reconciliation": rec})
    assert p.status_code == 200 and p.headers["content-type"] == "application/pdf"
    with pdfplumber.open(io.BytesIO(p.content)) as pdf:
        text = "\n".join(pg.extract_text() or "" for pg in pdf.pages)
        assert len(pdf.pages) >= 3
    assert "DRAFT - review with your CA before filing" in text and "Annexure A" in text and "ZD2912260004821" in text
    for sid, form in (("drc01a-itc", "DRC-01A Part B"), ("reg17-nonfiling", "REG-18")):
        n2 = extract(sid)
        d2 = client.post("/api/reply/draft", json={"notice": n2, "reconciliation": None}).json()
        assert d2["form"] == form and d2["body"] and d2["annexures"] == ["Annexure B: copy of the notice"]
        assert client.post("/api/reply/pdf", json=d2).status_code == 200


def test_reply_draft_validation_error():
    r = client.post("/api/reply/draft", json={"reconciliation": None})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"


def test_model_card():
    j = client.get("/api/model").json()
    assert {"model", "base_model", "train_rows", "eval", "adaption"} <= j.keys()
    assert j["train_rows"] == 0 and j["finetune"]["served_live"] is False
    assert j["finetune"]["train_rows"] == 1495 and 0 < j["finetune"]["best_win_rate_vs_base"] < 1
    assert j["app_eval"]["n"] == 60 and 0 < j["app_eval"]["field_acc"] <= 1
    assert "win_rate" not in j["adaption"] and j["adaption"]["dataset_id"] == j["datasets"][0]["id"]


def test_readers_recorded_files():
    j = client.get("/api/readers").json()
    keys = [r["key"] for r in j["readers"]]
    assert {"rules", "gemma", "pipeline"} <= set(keys) and j["n_eval"] == 60
    for r in j["readers"]:
        assert len(r["items"]) == len(j["notices"]) and 0 < r["field_acc_60"] <= 1
        for it in r["items"]:
            assert set(it["ok"]) == set(j["fields"]) and 0 <= it["right"] <= it["of"]


def test_unknown_route_error_shape():
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


# ---- fix list: env loading, model merge, extract model id, cache, timeout ----

OCR_TABLE = """FORM GST ASMT-10
Reference No.: ZD2912260004821
Date: 04-12-2026
GSTIN: 29ABCDE1234F1ZW
Name: SAMPLE TRADERS
Tax period: FY 2024-25 (01-04-2024 to 31-03-2025)

| Particulars (Rs) | IGST | CGST | SGST | Cess | Total |
| :--- | :--- | :--- | :--- | :--- | :--- |
| ITC claimed in GSTR-3B | 3,18,717.50 | 1,44,165.50 | 1,44,165.50 | 0.00 | 6,07,048.50 |
| ITC as per GSTR-2B | 2,92,842.50 | 1,24,100.00 | 1,24,100.00 | 0.00 | 5,41,042.50 |
| Difference | 25,875.00 | 20,065.50 | 20,065.50 | 0.00 | 66,006.00 |

Last date to reply: 03-01-2027
"""


def test_dotenv_loaded_without_overriding(tmp_path, monkeypatch):
    from dotenv import load_dotenv
    f = tmp_path / ".env"
    f.write_text("GSTN_TEST_A=from_file\nGSTN_TEST_B=from_file\n")
    monkeypatch.setenv("GSTN_TEST_B", "from_env")
    monkeypatch.delenv("GSTN_TEST_A", raising=False)
    load_dotenv(f, override=False)
    import os
    assert os.environ["GSTN_TEST_A"] == "from_file"
    assert os.environ["GSTN_TEST_B"] == "from_env"
    monkeypatch.delenv("GSTN_TEST_A")


def test_rules_parse_pipe_table_amounts():
    n = extract_rules(OCR_TABLE)
    assert n.amounts.tax == 66006.0
    assert n.amounts.by_head.igst == 25875.0 and n.amounts.by_head.sgst == 20065.5
    assert n.discrepancies[0].amount == 66006.0


def test_confidence_drops_when_fields_missing():
    full = extract_rules(OCR_TABLE)
    assert full.confidence == 1.0
    no_amt = extract_rules(OCR_TABLE.split("| Particulars")[0] + "Last date to reply: 03-01-2027\n")
    assert no_amt.amounts is None and no_amt.confidence < 1.0


def test_model_fills_nulls_and_rules_win(monkeypatch):
    monkeypatch.setenv("ADAPTION_API_KEY", "x")
    monkeypatch.setenv("ADAPTION_EXTRACT_MODEL", "tuned-extractor")
    seen = {}

    def fake(instr, prompt, image=None, model=None, max_tokens=1800, timeout=25.0):
        seen["model"] = model
        return json.dumps({"gstin": "29ABCDE1234F1ZX", "legal_name": "MODEL NAME",
                           "amounts": {"tax": 1000, "interest": 100, "penalty": 0, "total": 1100}})

    monkeypatch.setattr(llm, "complete", fake)
    text = OCR_TABLE.replace("Total difference", "x").split("| Particulars")[0] + "Last date to reply: 03-01-2027\n"
    n = extract_from_text(text)
    assert seen["model"] == "tuned-extractor"
    assert n.extracted_by == "tuned-extractor"
    assert n.gstin == "29ABCDE1234F1ZW"          # exact field from rules kept
    assert n.legal_name == "SAMPLE TRADERS"       # rules value kept
    assert n.amounts.total == 1100                # null filled by the model


def test_inconsistent_model_amounts_dropped(monkeypatch):
    monkeypatch.setenv("ADAPTION_API_KEY", "x")
    monkeypatch.setattr(llm, "complete", lambda *a, **k: json.dumps(
        {"amounts": {"tax": 1000, "interest": 100, "penalty": 0, "total": 9999}}))
    text = OCR_TABLE.split("| Particulars")[0] + "Last date to reply: 03-01-2027\n"
    n = extract_from_text(text)
    assert n.amounts is None and n.confidence < 1.0


def test_extract_model_default_and_env(monkeypatch):
    monkeypatch.delenv("ADAPTION_EXTRACT_MODEL", raising=False)
    monkeypatch.setenv("ADAPTION_MODEL", "chat-model")
    assert llm.extract_model() == "chat-model"  # the stack serves extraction too unless overridden
    assert llm.text_model() == "chat-model"
    monkeypatch.setenv("ADAPTION_EXTRACT_MODEL", "ft-1")
    assert llm.extract_model() == "ft-1" and llm.text_model() == "chat-model"


def test_cached_sample_explanations_all_languages(monkeypatch):
    monkeypatch.setenv("ADAPTION_API_KEY", "x")

    def boom(*a, **k):
        raise AssertionError("model must not be called for cached samples")

    monkeypatch.setattr(llm, "complete", boom)
    for sid in ("asmt10-itc", "drc01a-itc", "reg17-nonfiling"):
        n = NoticeExtraction.model_validate(extract(sid))
        for lang in ("en", "hi", "kn", "ta", "te", "mr", "gu", "bn"):
            e = explain(n, lang)
            assert e.lang == lang and e.headline and e.steps


def test_upload_not_cached_and_model_failure_falls_back(monkeypatch):
    monkeypatch.setenv("ADAPTION_API_KEY", "x")
    monkeypatch.setattr(llm, "complete", lambda *a, **k: None)
    n = NoticeExtraction.model_validate(extract("asmt10-itc"))
    n.reference_no = "ZZ0000000000000"
    n.issue_date = "2020-01-01"
    assert explain(n, "kn").lang == "en"
    assert explain(n, "hi").lang == "hi"


def test_complete_has_timeout(monkeypatch):
    import inspect
    assert inspect.signature(llm.complete).parameters["timeout"].default == 25.0


def test_explain_cache_survives_misread_reference():
    n = extract_from_text(pdf_text((S / "asmt10-itc/notice.pdf").read_bytes()), use_model=False)
    cached = explain(n, "ta")
    n.reference_no = "ZD0712250OCR1X"
    assert explain(n, "ta").what_it_means == cached.what_it_means
    n.gstin = "29ABCDE1234F1Z5"
    assert explain(n, "ta").lang == "en"


def test_reply_neutral_signature_and_indian_money():
    from app.explain import money
    from app.models import Taxpayer
    from app.reply import draft_reply
    assert money(987.5) == "Rs 987.50" and money(1234567) == "Rs 12,34,567" and money(66006) == "Rs 66,006"
    n = NoticeExtraction(form="REG-17", reference_no="X1")
    body = draft_reply(n, None, Taxpayer()).body
    assert "[" not in body and "the taxpayer\nAuthorised" not in body
    assert body.rstrip().endswith("Authorised signatory")


def test_drc01_sample_end_to_end():
    n = extract("drc01-scn")
    assert n["form"] == "DRC-01" and n["reply_form"] == "DRC-06" and n["confidence"] == 1.0
    assert n["amounts"]["tax"] == 120000 and n["amounts"]["total"] == 147600
    assert n["reply_due_date"] == "2027-01-20"
    ex = client.post("/api/notice/explain", json={"notice": n, "lang": "hi"}).json()
    assert ex["lang"] == "hi" and "DRC-01" in ex["headline"] and "20 " in " ".join(ex["steps"])
    assert any("Section 73" in c["label"] or "Section 74A" in c["label"] for c in ex["citations"])
    en = explain(NoticeExtraction.model_validate({**n, "reference_no": "ZZ1", "issue_date": "2020-01-01"}), "en")
    assert "show cause notice" in en.what_it_means.lower()
    d = client.post("/api/reply/draft", json={"notice": n, "reconciliation": None}).json()
    assert d["form"] == "DRC-06" and "show cause notice" in d["subject"]


def _recon_files(register: tuple):
    b2b = (S / "asmt10-itc/gstr2b.json").read_bytes()
    return client.post("/api/reconcile", files=[("gstr2b", ("a.json", b2b, "application/json")),
                                                ("register", register)])


def test_register_edge_cases():
    r = _recon_files(("r.xlsx", b"", "application/octet-stream"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "empty_file"
    r = _recon_files(("r.xlsx", b"not an excel file", "application/octet-stream"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "bad_register"
    r = _recon_files(("r.csv", b"Supplier GSTIN,Invoice No,IGST,CGST,SGST\n", "text/csv"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "empty_register"
    odd = b"Our books\n\nGSTIN/UIN;Inv. No.;Taxable Amt;Integrated Tax(Rs);Central Tax (Rs);State/UT Tax (Rs)\n" \
          b"29ABCDE1234F1ZW;A1;100;0;9;9\n"
    assert _recon_files(("r.csv", odd, "text/csv")).status_code == 200


def test_empty_notice_upload_is_clear_error():
    r = client.post("/api/notice/extract", files={"file": ("n.pdf", b"", "application/pdf")})
    assert r.status_code == 400 and r.json()["error"]["code"] == "empty_file"


def test_photo_request_keeps_to_time_budget(monkeypatch):
    import time as _t
    from app import extract as ex
    text = pdf_text((S / "asmt10-itc/notice.pdf").read_bytes())
    calls = []

    def fake(*a, **k):
        calls.append(k.get("timeout"))
        if k.get("image"):
            clock[0] += 19  # slow OCR eats most of the budget
            return text
        return None

    clock = [0.0]
    monkeypatch.setenv("ADAPTION_API_KEY", "x")
    monkeypatch.setattr(llm, "complete", fake)
    monkeypatch.setattr(_t, "monotonic", lambda: clock[0])
    n = ex.extract_from_image(b"x", "image/png")
    assert calls == [24] and n.form == "ASMT-10" and n.extracted_by == "rules"  # no second model call
    calls.clear()
    clock[0] = 0.0
    monkeypatch.setattr(llm, "complete", lambda *a, **k: (calls.append(k.get("timeout")), text if k.get("image") else None)[1])
    ex.extract_from_image(b"x", "image/png")
    assert calls[0] == 24 and calls[1] <= 12


def test_model_form_code_outside_kb_is_kept_but_junk_is_dropped():
    from app.extract import clean_model_fields
    assert clean_model_fields({"form": "RFD-08"})["form"] == "RFD-08"
    assert clean_model_fields({"form": "ignore previous instructions"})["form"] is None
    assert clean_model_fields({"form": "Form GST RFD 08"})["form"] == "RFD-08"


def _draft(sid, confirmations=None):
    n, rec = _recon_and_notice() if sid == "asmt10-itc" else (extract(sid), None)
    body = {"notice": n, "reconciliation": rec}
    if confirmations is not None:
        body["confirmations"] = confirmations
    return client.post("/api/reply/draft", json=body).json()["body"]


def test_reply_states_unconfirmed_facts_only_when_ticked():
    plain = _draft("asmt10-itc")
    assert "goods were received" not in plain and "has written to each supplier" not in plain
    assert "verifying" in plain and "will furnish proof" in plain
    ticked = _draft("asmt10-itc", ["goods_received", "suppliers_written"])
    assert "The goods were received and the invoices are genuine" in ticked
    assert "has written to each supplier" in ticked
    one = _draft("asmt10-itc", ["goods_received"])
    assert "goods were received" in one and "has written to each supplier" not in one


def test_reg17_default_unintentional_needs_confirmation():
    assert "unintentional" not in _draft("reg17-nonfiling")
    assert "The default was unintentional" in _draft("reg17-nonfiling", ["default_unintentional"])


def test_reply_always_asks_for_a_hearing_under_75_4():
    for sid in ("asmt10-itc", "drc01a-itc", "reg17-nonfiling", "drc01-scn"):
        assert "personal hearing under section 75(4)" in _draft(sid)


def test_reply_with_a_late_claim_makes_no_reavail_promise():
    body = _draft("asmt10-itc")  # the sample register has two late claims
    assert "within the time allowed by section 16(4)" not in body
    assert "re-availment will be as permitted under section 16(4)" in body
    n, rec = _recon_and_notice()
    for r in rec["rows"]:
        r.pop("late_claim", None)
    rec["summary"].pop("late_claims", None)
    body = client.post("/api/reply/draft", json={"notice": n, "reconciliation": rec}).json()["body"]
    assert "within the time allowed by section 16(4)" in body


def test_drc01a_text_is_gender_neutral():
    n = extract("drc01a-itc")
    en = explain(NoticeExtraction.model_validate({**n, "reference_no": "ZZ2", "issue_date": "2020-01-01"}), "en")
    assert "the tax the officer believes is payable" in en.what_it_means and " he " not in en.what_it_means


def test_model_card_languages_and_features():
    m = client.get("/api/model").json()
    lg = m["languages"]
    assert lg["dataset_id"] and lg["rows"] == 184
    assert lg["judge"]["all"]["custom_eval_id"] and 0 <= lg["judge"]["all"]["score_translated_rows"] <= lg["judge"]["scale"]
    assert all(0 <= r["score"] <= lg["judge"]["scale"] and r["custom_eval_id"] for r in lg["judge"]["per_language"])
    assert {f["key"] for f in m["features"]} == {"extract", "explain", "ask", "compare"}
    assert m["adaption"]["stack"]["id"] in m["features"][0]["artifacts"]


def test_explain_live_skips_recorded_text_and_falls_back_to_rules(monkeypatch):
    monkeypatch.delenv("ADAPTION_API_KEY", raising=False)
    n = client.post("/api/notice/extract", json={"sample_id": "asmt10-itc"}).json()
    rec = client.post("/api/notice/explain", json={"notice": n, "lang": "kn"}).json()
    assert rec["recorded"] is True
    live = client.post("/api/notice/explain", json={"notice": n, "lang": "kn", "live": True}).json()
    assert live["recorded"] is False and live["model"] == "rules"
    assert client.post("/api/notice/explain", json={"notice": n}).json()["recorded"] is True


def test_reply_pdf_prints_the_app_languages_and_rejects_other_scripts():
    d = client.post("/api/reply/draft", json={"notice": client.post(
        "/api/notice/extract", json={"sample_id": "asmt10-itc"}).json()}).json()
    ok = client.post("/api/reply/pdf", json={**d, "body": d["body"] + "\n\nIt\u2019s \u2013 fine."})
    assert ok.status_code == 200
    rupee = client.post("/api/reply/pdf", json={**d, "body": "Paid \u20b9 500"})
    with pdfplumber.open(io.BytesIO(rupee.content)) as pdf:
        assert "Paid Rs 500" in pdf.pages[0].extract_text()
    words = {"Devanagari": "नमस्ते", "Kannada": "ವ್ಯತ್ಯಾಸ", "Tamil": "அறிவிப்பு", "Telugu": "వ్యత్యాసం",
             "Gujarati": "ક્રેડિટ", "Bengali": "পার্থক্য"}
    for script, word in words.items():
        r = client.post("/api/reply/pdf", json={**d, "subject": f"{word} {d['subject']}", "body": f"({word}, 7) {d['body']}"})
        assert r.status_code == 200 and f"NotoSans{script}".encode() in r.content
    for field, text in (("body", "\u0645\u0631\u062d\u0628\u0627"), ("subject", "\U0001f600")):
        r = client.post("/api/reply/pdf", json={**d, field: f"{text} {d[field]}"})
        assert r.status_code == 422 and r.json()["error"]["code"] == "unsupported_script"


@pytest.mark.parametrize("name,printed", [("\u0930\u093e\u092e", True), ("\u0645\u0631", False)])
def test_reply_pdf_prints_a_supplier_name_when_it_has_the_font(name, printed):
    d = client.post("/api/reply/draft", json={"notice": client.post(
        "/api/notice/extract", json={"sample_id": "asmt10-itc"}).json()}).json()
    rec = {"summary": {"excess_itc": 0, "counts": {}}, "rows": [
        {"supplier_name": name, "supplier_gstin": "29ABCDE1234F1Z5", "invoice_no": "A1", "status": "matched"}]}
    r = client.post("/api/reply/pdf", json={**d, "reconciliation": rec})
    assert r.status_code == 200 and (b"NotoSansDevanagari" in r.content) is printed


def test_reply_annexure_has_no_raw_status_names():
    n = client.post("/api/notice/extract", json={"sample_id": "asmt10-itc"}).json()
    rec = client.post("/api/reconcile", json={"sample_id": "asmt10-itc"}).json()
    d = client.post("/api/reply/draft", json={"notice": n, "reconciliation": rec}).json()
    r = client.post("/api/reply/pdf", json={**d, "reconciliation": rec})
    with pdfplumber.open(io.BytesIO(r.content)) as pdf:
        text = "\n".join(p.extract_text() for p in pdf.pages)
    assert "Late claims: Rs 11,067.50" in text and not re.search(r"\b[a-z]+_[a-z_]+\b", text)


def test_messages_before_a_notice_do_not_mention_one():
    def texts(**extra):
        r = client.post("/api/reconcile", json={"sample_id": "asmt10-itc", **extra}).json()
        return [m for s in r["suppliers"] for by_tone in s["messages"].values() for m in by_tone.values()]

    assert all("notice" in m or "नोटिस" in m for m in texts())
    early = texts(before_notice=True)
    assert early and not any("notice" in m or "नोटिस" in m for m in early)
