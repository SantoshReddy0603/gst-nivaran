import json

import pytest
from fastapi.testclient import TestClient

from app import extract, llm
from app.explain import CACHE_MODEL, explain
from app.main import SAMPLE_LIST, app
from app.models import NoticeExtraction

client = TestClient(app)


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.delenv("ADAPTION_API_KEY", raising=False)


def test_every_sample_has_a_recorded_model_read():
    cache = json.loads(extract.SAMPLE_CACHE.read_text(encoding="utf-8"))
    assert {s["id"] for s in SAMPLE_LIST} == set(cache)
    assert all(v["model"] and v["fields"]["form"] for v in cache.values())


def test_sample_extraction_names_the_recorded_model_without_a_live_call(monkeypatch):
    monkeypatch.setenv("ADAPTION_API_KEY", "x")
    monkeypatch.setattr(llm, "complete", lambda *a, **k: (_ for _ in ()).throw(AssertionError("model called")))
    r = client.post("/api/notice/extract", json={"sample_id": "drc01-scn"}).json()
    cache = json.loads(extract.SAMPLE_CACHE.read_text(encoding="utf-8"))
    assert r["extracted_by"] == cache["drc01-scn"]["model"] and r["form"] == "DRC-01"
    assert r["model_pending"] is False


def test_explain_reports_who_wrote_the_text(monkeypatch):
    n = NoticeExtraction(**client.post("/api/notice/extract", json={"sample_id": "asmt10-itc"}).json())
    assert explain(n, "kn").model == CACHE_MODEL  # recorded model output
    assert explain(n, "en", use_cache=False).model == "rules"  # built-in template, no key
    assert client.post("/api/notice/explain", json={"notice": n.model_dump(), "lang": "hi"}).json()["model"] in (
        CACHE_MODEL, "rules")


def test_few_shots_cover_every_form_and_match_the_form_only():
    from app import extract
    forms = ["ASMT-10", "CMP-05", "DRC-01", "DRC-01A", "GSTR-3A", "REG-03", "REG-17", "RFD-08"]
    for f in forms:
        s = extract.shots_for(f)
        assert s.count("Example notice:") == 2 and s.count("Example JSON:") == 2
    assert extract.shots_for(None) == "" and extract.shots_for("XYZ-1") == ""
    assert extract.shots_for("REG-03") != extract.shots_for("CMP-05")
