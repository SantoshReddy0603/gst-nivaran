from datetime import date

import pytest

from app import kb, limits
from app.extract import extract_from_text
from app.models import NoticeExtraction, TaxPeriod


def notice(section, fy, issued, form="DRC-01"):
    return NoticeExtraction(form=form, sections=[f"Section {section}"], issue_date=issued,
                            tax_period=TaxPeriod(**{"from": f"{fy}-04-01", "to": f"{fy + 1}-03-31"}))


def test_section_73_inside_the_limit():
    c = limits.check(notice("73", 2022, "2025-06-01"))  # annual return due 31 Dec 2023, order by 31 Dec 2026
    assert c["status"] == "ok" and c["order_deadline"] == "2026-12-31" and c["notice_deadline"] == "2026-09-30"


def test_section_73_notice_too_late_is_flagged_with_a_ground():
    c = limits.check(notice("73", 2022, "2026-10-15"))  # after 30 Sep 2026, three months before the order limit
    assert c["status"] == "barred" and "may be time-barred" in c["ground"] and "30 September 2026" in c["ground"]


def test_section_74_needs_six_months():
    # annual return due 31 Dec 2023, order by 31 Dec 2028, notice by 30 Jun 2028
    ok = limits.check(notice("74", 2022, "2028-06-30"))
    assert ok["status"] == "ok" and ok["order_deadline"] == "2028-12-31" and ok["notice_deadline"] == "2028-06-30"
    assert limits.check(notice("74", 2022, "2028-07-01"))["status"] == "barred"


def test_section_74a_notice_within_42_months():
    c = limits.check(notice("74A", 2024, "2026-12-09"))  # annual return due 31 Dec 2025, notice by 30 Jun 2029
    assert c["status"] == "ok" and c["notice_deadline"] == "2029-06-30" and c["order_deadline"] == "2027-12-09"
    assert limits.check(notice("74A", 2024, "2029-07-01"))["status"] == "barred"


def test_168a_dates_come_from_the_facts_and_stay_cautious():
    values = kb.fact("168A-extensions")["values"]
    c = limits.check(notice("73", 2017, "2023-09-30"))
    assert c["extended"] and c["order_deadline"] == values["2017-18"] == "2023-12-31" and c["status"] == "ok"
    assert limits.check(notice("73", 2017, "2023-10-01"))["status"] == "barred"
    assert limits.check(notice("73", 2019, "2024-05-30"))["order_deadline"] == "2024-08-31"


@pytest.mark.parametrize("section,fy", [("73", 2020), ("74", 2017), ("74", 2020)])
def test_unverified_extension_years_give_no_date(section, fy):
    c = limits.check(notice(section, fy, "2022-01-01"))
    assert c["status"] == "ask_ca" and c["order_deadline"] is None and c["reason"] == "extension_unverified"


def test_wrong_section_for_the_year_and_missing_input():
    assert limits.check(notice("73", 2024, "2026-01-01"))["reason"] == "section_year"
    assert limits.check(notice("74A", 2022, "2026-01-01"))["reason"] == "section_year"
    n = notice("73", 2022, None)
    assert limits.check(n)["reason"] == "missing_input"
    assert limits.check(notice("73", 2022, "2025-01-01", form="ASMT-10")) is None


def test_time_limit_added_by_extraction():
    n = extract_from_text(
        "FORM GST DRC-01\nShow cause notice under Section 74A\nGSTIN: 36AAKFS1234H1Z9\n"
        "Date: 09-12-2026\nFinancial Year: 2024-25\nTax Rs 1000\nTotal Rs 1000\n", use_model=False)
    assert n.time_limit and n.time_limit["section"] == "74A" and n.time_limit["status"] == "ok"


def test_reply_carries_the_limitation_ground_only_when_barred():
    from app.models import Taxpayer
    from app.reply import draft_reply
    late = draft_reply(notice("73", 2022, "2026-10-15"), None, Taxpayer())
    assert "may be time-barred" in late.body
    fine = draft_reply(notice("73", 2022, "2025-06-01"), None, Taxpayer())
    assert "time-barred" not in fine.body
