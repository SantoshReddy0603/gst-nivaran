from app import explain, extract, ladder
from app.models import Amounts, ByHead, NoticeExtraction

ORDER = """FORM GST DRC-07
Summary of the order
GSTIN 27AAPFU0939F1ZV  Reference No ZD270326000001A
Date of issue: 10/01/2027
Order under Section 73
Tax 5,00,000 Interest 50,000 Penalty 50,000
"""


def test_drc07_detected_with_dates():
    n = extract.extract_rules(ORDER)
    assert n.form == "DRC-07"
    assert n.issue_date == "2027-01-10"
    assert n.reply_due_date == "2027-04-10"


def test_ladder_dates_and_predeposit():
    n = NoticeExtraction(form="DRC-07", issue_date="2027-01-31", amounts=Amounts(tax=5_00_000))
    L = ladder.check(n)
    assert L["appeal_by"] == "2027-04-30"
    assert L["appeal_condonable_to"] == "2027-05-31"
    assert L["rectify_by"] == "2027-04-30"
    assert L["pre_deposit"] == 50_000


def test_predeposit_cap_central():
    n = NoticeExtraction(form="DRC-07", issue_date="2027-01-10",
                         amounts=Amounts(tax=300_00_00_000, by_head=ByHead(cgst=300_00_00_000)))
    L = ladder.check(n)
    assert L["pre_deposit"] == 20_00_00_000
    assert "Rs 20 crore" in L["cap_note"]


def test_other_forms_have_no_ladder():
    assert ladder.check(NoticeExtraction(form="DRC-01")) is None


def test_drc07_explanation_has_ladder_in_en_and_hi():
    n = NoticeExtraction(form="DRC-07", issue_date="2027-01-31", amounts=Amounts(tax=5_00_000))
    en = explain.template_en(n)
    assert any("APL-01" in s and "2027-04-30" in s for s in en.steps)
    assert any("Section 161" in s or "section 161" in s for s in en.steps)
    hi = explain.template_hi(n)
    assert any("2027-04-30" in s for s in hi.steps)


def test_deadline_honesty_flags():
    d = explain.build_deadline(NoticeExtraction(form="REG-17", issue_date="2027-01-04", reply_due_date="2027-01-13"),
                               False)
    assert d.estimated and d.from_issue
    d = explain.build_deadline(NoticeExtraction(form="ASMT-10", reply_due_date="2027-02-01"), False)
    assert not d.estimated and d.from_issue
    d = explain.build_deadline(NoticeExtraction(form="DRC-01", reply_due_date="2027-02-01"), False)
    assert not d.estimated and not d.from_issue


def test_drc07_in_other_languages_is_fixed_text_with_the_ca_note():
    n = NoticeExtraction(form="DRC-07", issue_date="2027-01-31", amounts=Amounts(tax=5_00_000))
    for lang in ("kn", "ta", "te", "mr", "gu", "bn"):
        e = explain.explain(n, lang, use_cache=False)
        assert e.model == "rules" and e.lang == lang
        assert any("2027" in s for s in e.steps)
        assert any("CA" in s for s in e.steps)
