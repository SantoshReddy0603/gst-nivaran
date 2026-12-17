import logging
import sys
import types

import pytest
from fastapi.testclient import TestClient

from app import llm, main
from app.main import app

client = TestClient(app, raise_server_exceptions=False)
NOTICE = {"form": "ASMT-10", "severity": "scrutiny", "reference_no": "ZD0000000000001", "reply_due_date": "2027-01-03"}
TEXT = ("FORM GST ASMT-10\nNotice for intimating discrepancies in the return after scrutiny\n"
        "GSTIN: 29ABCDE1234F1Z5\nReference No: ZD2912260004821\nDate: 01/12/2026\n"
        "Legal name: Sample Traders\nTax period: April 2024 to March 2025\n")


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    main._hits.clear()
    llm._spent.update(day="", calls=0)
    monkeypatch.delenv("GST_MODEL_DAILY_MAX", raising=False)
    monkeypatch.delenv("GST_RATE_MAX", raising=False)


def test_rate_limit_applies_per_ip_when_a_model_is_set(monkeypatch):
    monkeypatch.setenv("ADAPTION_API_KEY", "test-key")
    monkeypatch.setenv("GST_RATE_MAX", "3")
    monkeypatch.setattr(llm, "complete", lambda *a, **k: None)
    body = {"notice": NOTICE, "question": "When must I reply?"}
    codes = [client.post("/api/notice/ask", json=body).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    assert client.post("/api/notice/ask", json=body).json()["error"]["code"] == "rate_limited"
    other = client.post("/api/notice/ask", json=body, headers={"x-forwarded-for": "9.9.9.9"})
    assert other.status_code == 200


def test_recorded_sample_answers_do_not_use_the_rate_limit(monkeypatch):
    monkeypatch.setenv("ADAPTION_API_KEY", "test-key")
    monkeypatch.setenv("GST_RATE_MAX", "1")
    monkeypatch.setattr(llm, "complete", lambda *a, **k: None)
    n = client.post("/api/notice/extract", json={"sample_id": "asmt10-itc"}).json()
    for lang in ("en", "hi", "ta"):
        assert client.post("/api/notice/explain", json={"notice": n, "lang": lang}).status_code == 200
    assert client.post("/api/notice/extract/model", json={"sample_id": "asmt10-itc"}).status_code == 200
    assert client.post("/api/notice/extract/model", json={"sample_id": "drc01a-itc"}).status_code == 200


def test_rate_limit_is_off_without_a_model(monkeypatch):
    monkeypatch.delenv("ADAPTION_API_KEY", raising=False)
    monkeypatch.setenv("GST_RATE_MAX", "1")
    body = {"notice": NOTICE, "question": "When must I reply?"}
    assert all(client.post("/api/notice/ask", json=body).status_code == 200 for _ in range(3))


def test_daily_cap_falls_back_to_rules(monkeypatch):
    calls = []

    class Fake:
        def __init__(self, **kw):
            self.responses = types.SimpleNamespace(create=self.create)

        def create(self, **kw):
            calls.append(1)
            return types.SimpleNamespace(output_text="answer")

    monkeypatch.setitem(sys.modules, "adaption", types.SimpleNamespace(Adaption=Fake))
    monkeypatch.setenv("ADAPTION_API_KEY", "test-key")
    monkeypatch.setenv("GST_MODEL_DAILY_MAX", "2")
    assert [llm.complete("i", "p") for _ in range(4)] == ["answer", "answer", None, None]
    assert len(calls) == 2


def test_extract_answers_with_rules_then_model_route_upgrades(monkeypatch):
    monkeypatch.setenv("ADAPTION_API_KEY", "test-key")
    seen = []
    monkeypatch.setattr(llm, "complete", lambda *a, **k: seen.append(1))
    first = client.post("/api/notice/extract", json={"text": TEXT}).json()
    assert first["model_pending"] is True and first["extracted_by"] == "rules" and not seen
    second = client.post("/api/notice/extract/model", json={"text": TEXT}).json()
    assert second["model_pending"] is False and seen  # the model was asked


def test_extract_has_nothing_pending_without_a_model(monkeypatch):
    monkeypatch.delenv("ADAPTION_API_KEY", raising=False)
    r = client.post("/api/notice/extract", json={"text": TEXT}).json()
    assert r["model_pending"] is False
    assert client.post("/api/notice/extract", json={"sample_id": "asmt10-itc"}).json()["model_pending"] is False


def test_unexpected_errors_are_logged_without_the_request_text(monkeypatch, caplog):
    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(main.extract, "extract_from_text", boom)
    with caplog.at_level(logging.ERROR, logger="gst"):
        r = client.post("/api/notice/extract", json={"text": "SECRET NOTICE TEXT"})
    assert r.status_code == 500
    assert "unexpected error" in caplog.text and "SECRET NOTICE TEXT" not in caplog.text


def test_model_failure_is_logged_without_prompt_or_key(monkeypatch, caplog):
    class Broken:
        def __init__(self, **kw):
            raise RuntimeError("down")

    monkeypatch.setitem(sys.modules, "adaption", types.SimpleNamespace(Adaption=Broken))
    monkeypatch.setenv("ADAPTION_API_KEY", "test-key-123")
    with caplog.at_level(logging.ERROR, logger="gst"):
        assert llm.complete("i", "PRIVATE PROMPT") is None
    assert "model call failed" in caplog.text
    assert "PRIVATE PROMPT" not in caplog.text and "test-key-123" not in caplog.text


def test_cors_allows_localhost_and_project_previews_only():
    def allowed(origin):
        r = client.options("/api/health", headers={"Origin": origin, "Access-Control-Request-Method": "GET"})
        return r.headers.get("access-control-allow-origin") == origin

    assert allowed("http://localhost:3001")
    assert allowed("https://gst-nivaran-git-main-x.vercel.app")
    assert not allowed("https://evil.vercel.app")


def _fake_sdk(monkeypatch, errors):
    made, calls = [], []

    class Err(Exception):
        def __init__(self, code):
            self.status_code = code

    class Fake:
        def __init__(self, **kw):
            made.append(kw)
            self.responses = types.SimpleNamespace(create=self.create)

        def create(self, **kw):
            calls.append(1)
            if errors and len(calls) <= errors[0]:
                raise Err(errors[1])
            return types.SimpleNamespace(output_text="answer")

    monkeypatch.setitem(sys.modules, "adaption", types.SimpleNamespace(Adaption=Fake))
    monkeypatch.setenv("ADAPTION_API_KEY", "test-key")
    monkeypatch.setattr(llm, "RETRY_PAUSE", 0)
    llm._clients.clear()
    return made, calls


def test_one_client_is_shared(monkeypatch):
    made, _ = _fake_sdk(monkeypatch, None)
    assert [llm.complete("i", "p") for _ in range(3)] == ["answer"] * 3
    assert len(made) == 1 and made[0] == {"max_retries": 0}


def test_retry_once_on_429_and_5xx_only(monkeypatch):
    _, calls = _fake_sdk(monkeypatch, (1, 429))
    assert llm.complete("i", "p") == "answer" and len(calls) == 2
    _, calls = _fake_sdk(monkeypatch, (5, 503))
    assert llm.complete("i", "p") is None and len(calls) == 2
    _, calls = _fake_sdk(monkeypatch, (5, 400))
    assert llm.complete("i", "p") is None and len(calls) == 1


def test_no_retry_when_the_timeout_has_no_room(monkeypatch):
    _, calls = _fake_sdk(monkeypatch, (1, 429))
    assert llm.complete("i", "p", timeout=3) is None and len(calls) == 1
