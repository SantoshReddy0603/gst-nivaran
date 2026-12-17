import io
import json

from fastapi.testclient import TestClient

from app import counter, llm, main


def _store(monkeypatch, sent, fail=False):
    monkeypatch.setenv("UPSTASH_REDIS_REST_URL", "https://store.test")
    monkeypatch.setenv("UPSTASH_REDIS_REST_TOKEN", "t")
    counts = {}

    def urlopen(req, timeout):
        if fail:
            raise OSError("down")
        key = json.loads(req.data)[0][1]
        sent.append(key)
        counts[key] = counts.get(key, 0) + 1
        return io.BytesIO(json.dumps([{"result": counts[key]}, {"result": 1}]).encode())

    monkeypatch.setattr(counter.urllib.request, "urlopen", urlopen)


def test_no_store_means_no_shared_count(monkeypatch):
    for k in ("UPSTASH_REDIS_REST_URL", "KV_REST_API_URL"):
        monkeypatch.delenv(k, raising=False)
    assert counter.add("k", 60) is None


def test_the_ip_limit_is_shared_and_the_address_is_not_sent(monkeypatch):
    sent = []
    _store(monkeypatch, sent)
    monkeypatch.setattr(main.time, "time", lambda: 1_000_000.0)
    monkeypatch.setattr(llm, "enabled", lambda: True)
    monkeypatch.setattr(llm, "complete", lambda *a, **k: None)
    monkeypatch.setenv("GST_RATE_MAX", "2")
    client = TestClient(main.app)
    codes = []
    for _ in range(3):
        main._hits.clear()  # a new server instance knows nothing
        codes.append(client.post("/api/notice/extract/model", json={"text": "FORM GST ASMT-10"},
                                 headers={"x-forwarded-for": "203.0.113.9"}).status_code)
    assert codes == [200, 200, 429]
    assert sent and not any("203.0.113.9" in k for k in sent)


def test_the_daily_cap_is_shared(monkeypatch):
    _store(monkeypatch, [])
    monkeypatch.setenv("GST_MODEL_DAILY_MAX", "2")
    assert [llm._within_budget() for _ in range(3)] == [True, True, False]


def test_a_store_that_is_down_falls_back_to_memory(monkeypatch):
    _store(monkeypatch, [], fail=True)
    assert counter.add("k", 60) is None
    assert llm._within_budget() is True
