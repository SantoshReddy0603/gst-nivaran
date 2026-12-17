import json
import re
from pathlib import Path

from app.explain import explain
from app.extract import FORMS
from app.models import Amounts, NoticeExtraction, TaxPeriod, Taxpayer
from app.reply import draft_reply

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


NOTES = re.compile(r"secondary source|not retriev|not verified|unverified|not found as notified|see SOURCES", re.I)


def test_research_notes_stay_out_of_the_text_users_read():
    for e in _entries("sections.json"):
        assert not NOTES.search(e["summary"]), e["id"]
    for e in _entries("notices.json"):
        assert not NOTES.search(json.dumps(e, ensure_ascii=False)), e["form"]
    for e in _entries("facts.json"):
        assert not NOTES.search(e["fact"]), e["id"]


def test_letters_and_explanations_carry_no_research_notes():
    for form in FORMS:
        n = NoticeExtraction(form=form, gstin="29ABCDE1234F1ZW", reference_no="ZD2912260004821", issue_date="2026-12-04",
                             reply_due_date="2027-01-03", sections=["61", "73", "74A", "16(4)", "Rule 36(4)", "Rule 88D"],
                             tax_period=TaxPeriod(**{"from": "2024-04", "to": "2025-03"}), amounts=Amounts(tax=1000, total=1000))
        for lang in ("en", "hi"):
            e = explain(n, lang, use_cache=False)
            assert not NOTES.search(e.model_dump_json()) and "जाँचा नहीं" not in e.model_dump_json(), (form, lang)
        if form != "DRC-07":
            assert not NOTES.search(draft_reply(n, None, Taxpayer()).model_dump_json()), form
