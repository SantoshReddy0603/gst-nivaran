from app import llm
from app.explain import _llm_rewrite, template_en
from app.grounding import grounded
from app.models import NoticeExtraction

N = NoticeExtraction(form="ASMT-10", severity="scrutiny", reference_no="ZD0000000000001", reply_due_date="2027-01-03",
                     reply_form="ASMT-11", sections=["61"], amounts={"total": 66006.0})


def fake(text):
    return lambda *a, **k: text


def rewrite(monkeypatch, **parts):
    base = {"headline": "Notice", "what_it_means": "Tax of Rs 66,006 is in question.", "if_ignored": "An order may follow.",
            "steps": ["Reply by 3 Jan 2027."], "documents_needed": ["Notice"], **parts}
    import json
    monkeypatch.setenv("ADAPTION_API_KEY", "x")
    monkeypatch.setattr(llm, "complete", fake(json.dumps(base)))
    return _llm_rewrite(N, template_en(N), "en")


def test_correct_numbers_pass_in_any_grouping():
    assert grounded("Rs 66,006 and 3 Jan 2027", {"total": 66006.0, "date": "2027-01-03"})
    assert grounded("Rs 12,34,567", {"v": 1234567})
    assert grounded("Rs 1,234,567.00", {"v": 1234567})


def test_invented_number_or_section_is_blocked():
    assert not grounded("Section 129 applies", {"sections": ["61"]})
    assert not grounded("Pay Rs 99,999", {"total": 66006.0})
    assert not grounded("Section 74A applies", {"x": "Section 74 applies"})


def test_devanagari_and_other_script_digits_are_read_as_numbers():
    assert grounded("कुल राशि ₹६६,००६ है", {"total": 66006.0})
    assert not grounded("कुल राशि ₹९९,९९९ है", {"total": 66006.0})
    assert grounded("தொகை ௬௬,௦௦௬", {"total": 66006})


def test_scripted_model_inventing_section_129_and_amount_is_blocked(monkeypatch):
    assert rewrite(monkeypatch) is not None  # a correct answer passes
    assert rewrite(monkeypatch, what_it_means="Section 129 allows seizure of your goods.") is None
    assert rewrite(monkeypatch, if_ignored="You will pay Rs 99,999 as penalty.") is None
