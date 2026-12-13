import json
from pathlib import Path

KB = Path(__file__).resolve().parent.parent / "kb"


def _entries(name):
    data = json.loads((KB / name).read_text(encoding="utf-8"))
    return data if isinstance(data, list) else list(data.values())


def test_every_fact_has_an_official_source_and_check_date():
    for e in _entries("facts.json"):
        assert str(e.get("source_url", "")).startswith("https://"), e.get("id")
        assert e.get("checked_on"), e.get("id")


def test_every_notice_and_section_lists_sources():
    for name in ("notices.json", "sections.json"):
        for e in _entries(name):
            label = e.get("form") or e.get("id")
            assert e.get("sources"), f"{name}: {label}"
            assert all(str(u).startswith("https://") for u in e["sources"]), f"{name}: {label}"
