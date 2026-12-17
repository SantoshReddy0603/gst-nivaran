"""Signs that a notice may not be genuine: GSTIN checksum, form code, DIN/RFN, payment route, threats."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlsplit

from . import kb
from .gstin import is_valid
from .models import NoticeExtraction

# words a genuine notice of each form uses; none of them present means the code and content disagree
FORM_WORDS = {
    "ASMT-10": ("scrutiny", "section 61", "discrepanc"),
    "DRC-01A": ("142(1a)", "section 73", "section 74", "ascertained"),
    "DRC-01": ("show cause", "142(1)"),
    "DRC-01B": ("88c", "gstr-1"),
    "DRC-01C": ("88d", "gstr-2b"),
    "REG-17": ("cancel", "section 29", "rule 22"),
}
DIN_RE = re.compile(r"\bDIN\b\s*[:\-]?\s*(?:CBIC[\s\-]*)?([A-Z0-9]{20})\b")
DIN_START = "2019-11"  # DINs began on 8 Nov 2019 (Circular 122/41/2019-GST)
IST = timezone(timedelta(hours=5, minutes=30))
DIN_ANY_RE = re.compile(r"\bDIN\b\s*[:\-]?\s*([A-Z0-9]{4,})", re.I)
RFN_RE = re.compile(r"\bRFN\b|reference\s*(?:no|number)", re.I)
PAY_RE = re.compile(
    r"\bUPI\b|\bQR\b|scan (?:the |this )?code|\b[\w.\-]{2,}@(?!gmail|yahoo|outlook|hotmail)[a-z]{2,}\b(?!\.)"
    r"|account\s*(?:no|number|#)|\ba/c\b|\bIFSC\b|\bNEFT\b|\bRTGS\b|\bIMPS\b|bank transfer"
    r"|paytm|phonepe|gpay|google pay|\bBHIM\b", re.I)
LINK_RE = re.compile(r"(?:https?://|www\.)[^\s,;)]+", re.I)
THREAT_RE = re.compile(
    r"\barrest(?:ed)?\b|\b\d{1,2}\s*hours\b|call (?:this|the following) number|call us (?:now|immediately)"
    r"|whats\s?app|\bpolice\b|\bFIR\b|account will be (?:frozen|blocked)", re.I)
RANK = {"green": 0, "amber": 1, "red": 2}


def _hits(rx: re.Pattern, text: str, limit: int = 4, pad: int = 40) -> list[dict]:
    """Matches with a little text around each, cut on word boundaries; a match that falls inside the previous
    snippet is skipped so the same line is not shown twice."""
    out = []
    seen_to = 0
    for m in rx.finditer(text):
        if m.start() < seen_to:
            continue
        a, b = max(m.start() - pad, 0), min(m.end() + pad, len(text))
        while 0 < a < m.start() and text[a - 1].strip():  # do not start or end in the middle of a word
            a += 1
        while b > m.end() and b < len(text) and text[b].strip():
            b -= 1
        seen_to = b
        out.append({"word": m.group(0), "context": " ".join(text[a:b].split())})
        if len(out) == limit:
            break
    return out


def _official(link: str) -> bool:
    """True when the host itself is under gov.in or nic.in; paths, userinfo and look-alike hosts do not count."""
    link = link.rstrip(".,;:!?)]}'\"")
    try:
        host = (urlsplit(link if "://" in link else "//" + link).hostname or "").rstrip(".").lower()
    except ValueError:
        return False
    return bool(re.fullmatch(r"[a-z0-9.-]+\.(?:gov|nic)\.in", host))


def _link_hits(text: str) -> list[dict]:
    return [h for h in _hits(LINK_RE, text) if not _official(h["word"])]


def _din_hits(text: str) -> list[dict]:
    """A DIN of 20 letters and digits with at least one of each; anything else counts as malformed."""
    out = []
    for m in DIN_RE.finditer(text):
        code = m.group(1)
        if re.search(r"\d", code) and re.search(r"[A-Z]", code):
            out += _hits(re.compile(re.escape(m.group(0))), text, 1)
            break
    return out


def _din_date_ok(code: str, issued: Optional[str]) -> bool:
    """Central tax DINs start with the year and month of generation, which cannot be after the notice date or today."""
    ym = f"{code[:4]}-{code[4:6]}"
    latest = min((issued or "9999")[:7], datetime.now(IST).strftime("%Y-%m"))
    return bool(re.fullmatch(r"20\d\d-(?:0[1-9]|1[0-2])", ym)) and DIN_START <= ym <= latest


def _check(cid: str, level: str, evidence: Optional[list[dict]] = None) -> dict:
    return {"id": cid, "level": level, "evidence": evidence or []}


def _overall(checks: list[dict]) -> dict:
    level = max((c["level"] for c in checks), key=RANK.get, default="green")
    f = kb.fact("din")
    return {"level": level, "checks": checks,
            "portal_path": "Services > User Services > View Notices and Orders",
            "verify_rfn_url": f["verify_url"],
            "citations": [{"label": "GST Circular 249/06/2025 (DIN and RFN)", "url": f["source_url"]},
                          {"label": "GST Circular 122/41/2019 (DIN layout)", "url": f["layout_url"]},
                          {"label": "Rule 87(2), CGST Rules (PMT-06)", "url": kb.fact("pmt-06")["source_url"]}]}


def check(text: str, n: NoticeExtraction) -> dict:
    checks = []
    if not n.gstin:
        checks.append(_check("gstin_valid", "amber"))
    else:
        checks.append(_check("gstin_valid", "green" if is_valid(n.gstin) else "red", [{"word": n.gstin, "context": ""}]))
    words = FORM_WORDS.get(n.form or "")
    low = text.lower()
    if not n.form:
        checks.append(_check("form_content", "amber"))
    elif words and not any(w in low for w in words):
        checks.append(_check("form_content", "amber", [{"word": n.form, "context": ""}]))
    else:
        checks.append(_check("form_content", "green"))
    din = _din_hits(text)
    if din or n.reference_no or RFN_RE.search(text):
        checks.append(_check("din_rfn", "green", din))
    elif DIN_ANY_RE.search(text):
        checks.append(_check("din_rfn", "amber", _hits(DIN_ANY_RE, text, 1)))
    else:
        checks.append(_check("din_rfn", "amber"))
    if din:  # amber at most: state offices may number their DINs another way
        code = DIN_RE.search(din[0]["word"]).group(1)
        checks.append(_check("din_date", "green" if _din_date_ok(code, n.issue_date) else "amber", din))
    pay = _hits(PAY_RE, text)
    links = _link_hits(text)
    checks.append(_check("payment", "red" if pay else "amber" if links else "green", pay or links))
    threats = _hits(THREAT_RE, text)
    checks.append(_check("threats", "red" if threats else "green", threats))
    return _overall(checks)


def with_profile(auth: dict, notice_gstin: Optional[str], my_gstin: Optional[str]) -> dict:
    """Add the match with the GSTIN the user saved; a notice for another GSTIN is amber."""
    mine = (my_gstin or "").strip().upper()
    if not (mine and notice_gstin) or any(c["id"] == "gstin_mine" for c in auth["checks"]):
        return auth
    same = mine == notice_gstin.upper()
    checks = auth["checks"] + [_check("gstin_mine", "green" if same else "amber",
                                      [] if same else [{"word": notice_gstin, "context": ""}])]
    return _overall(checks)
