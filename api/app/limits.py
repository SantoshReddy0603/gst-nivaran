"""Time limit for a demand notice or order under Sections 73, 74 and 74A, from the verified facts in kb."""
from __future__ import annotations

import calendar
import re
from datetime import date
from typing import Optional

from . import kb
from .models import NoticeExtraction

SECTION_RE = re.compile(r"\bsection\s*(74A|73|74)\b(?!\d)", re.I)
FIRST_74A_YEAR = 2024  # Section 74A covers financial year 2024-25 onward
# years whose annual return due date was extended by notifications we have not verified
UNVERIFIED_YEARS = range(2017, 2021)


def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def fy_start(d: date) -> int:
    return d.year if d.month >= 4 else d.year - 1


def _section(n: NoticeExtraction) -> Optional[str]:
    for text in (" ".join(n.sections), n.raw_text or ""):
        m = SECTION_RE.search(text)
        if m:
            return m.group(1).upper()
    return None


def _year(section: str, fy: int, issued: date) -> dict:
    """Verdict for one financial year."""
    label = f"{fy}-{str(fy + 1)[-2:]}"
    out: dict = {"fy": label, "status": "ask_ca", "reason": "extension_unverified", "extended": False,
                 "order_deadline": None, "notice_deadline": None}
    if (section == "74A") != (fy >= FIRST_74A_YEAR):
        out["reason"] = "section_year"
        return out
    ar_due = date(fy + 1, 12, 31)  # Section 44: 31 December after the year end
    if section == "74A":
        notice_by = add_months(ar_due, 42)
        out["notice_deadline"] = notice_by
        out["order_deadline"] = add_months(issued, 12)
        out["order_extendable_to"] = add_months(issued, 18)
    else:
        if fy in UNVERIFIED_YEARS:
            ext = kb.fact("168A-extensions")["values"].get(label) if section == "73" else None
            if not ext:
                return out
            order_by, out["extended"] = date.fromisoformat(ext), True
        else:
            order_by = date(fy + 1 + (3 if section == "73" else 5), 12, 31)
        notice_by = add_months(order_by, -(3 if section == "73" else 6))
        out["order_deadline"], out["notice_deadline"] = order_by, notice_by
    out["status"] = "ok" if issued <= notice_by else "barred"
    out["reason"] = "within" if out["status"] == "ok" else "late_notice"
    return out


def check(n: NoticeExtraction) -> Optional[dict]:
    """Time-limit card for a DRC-01 or DRC-01A notice; None for other forms."""
    if n.form not in ("DRC-01", "DRC-01A"):
        return None
    section = _section(n)
    tp = n.tax_period
    try:
        issued = date.fromisoformat(n.issue_date) if n.issue_date else None
        a = date.fromisoformat(tp.from_) if tp and tp.from_ else None
        b = date.fromisoformat(tp.to) if tp and tp.to else a
    except ValueError:
        issued = a = b = None
    base = {"status": "ask_ca", "section": section, "fy": None, "order_deadline": None, "notice_deadline": None,
            "issue_date": n.issue_date, "extended": False, "citation": None}
    if not (section and issued and a and b):
        return {**base, "reason": "missing_input"}
    years = [_year(section, fy, issued) for fy in range(fy_start(a), fy_start(b) + 1)]
    worst = next((y for y in years if y["status"] == "barred"), None) or \
        next((y for y in years if y["status"] == "ask_ca"), None) or min(years, key=lambda y: y["order_deadline"])
    key = {"73": "73-limits", "74": "74-limits", "74A": "74A-limits"}[section]
    f = kb.fact(key)
    out = {**base, **worst, "citation": {"label": f"Section {section}, CGST Act", "url": f["source_url"]}}
    for k in ("order_deadline", "notice_deadline", "order_extendable_to"):
        if out.get(k):
            out[k] = out[k].isoformat()
    if len(years) > 1:
        out["years"] = len(years)
    if worst["status"] == "barred":
        out["ground"] = _ground(section, out)
    return out


def _fmt(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B %Y')}"


def _ground(section: str, c: dict) -> str:
    gap = "within 42 months of the due date of the annual return" if section == "74A" else \
        f"at least {3 if section == '73' else 6} months before the time limit for the order"
    return (f"The notice was issued on {_fmt(c['issue_date'])} for financial year {c['fy']}. Under Section "
            f"{section} of the CGST Act, 2017 a notice has to be issued {gap}, that is, by "
            f"{_fmt(c['notice_deadline'])}. It was issued after that date, so the proceedings may be "
            "time-barred. The taxpayer reserves this objection.")
