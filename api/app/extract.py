"""Rule-based notice extraction (no API key needed) and the extraction pipeline."""
from __future__ import annotations

import io
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional

import pdfplumber

from . import authentic, kb, ladder, limits
from .errors import ApiError
from .gstin import GSTIN_RE
from .models import Amounts, ByHead, Discrepancy, NoticeExtraction, TaxPeriod
from .parsing import to_date, to_float

# form -> (title, severity, reply form, default sections, reply days or None, working days?)
FORMS: dict[str, dict] = {
    "ASMT-10": dict(title="Notice for intimating discrepancies in the return after scrutiny",
                    severity="scrutiny", reply="ASMT-11", sections=["Section 61", "Rule 99"], days=30),
    "DRC-01A": dict(title="Intimation of tax ascertained as being payable (pre-show-cause notice)",
                    severity="pre_demand", reply="DRC-01A Part B", sections=["Rule 142(1A)"], days=None),
    "DRC-01": dict(title="Show cause notice for demand of tax", severity="demand", reply="DRC-06",
                   sections=["Rule 142(1)"], days=None),
    "DRC-01B": dict(title="Intimation of difference in liability reported in GSTR-1 and GSTR-3B",
                    severity="pre_demand", reply="DRC-01B Part B", sections=["Rule 88C"], days=7),
    "DRC-01C": dict(title="Intimation of difference in ITC claimed in GSTR-3B and available in GSTR-2B",
                    severity="pre_demand", reply="DRC-01C Part B", sections=["Rule 88D"], days=7),
    "DRC-07": dict(title="Summary of the order", severity="demand", reply="APL-01 (appeal)",
                   sections=["Section 107", "Section 161"], days=None),
    "REG-17": dict(title="Show cause notice for cancellation of registration", severity="cancellation",
                   reply="REG-18", sections=["Section 29(2)", "Rule 22"], days=7, working=True),
    "REG-03": dict(title="Notice for seeking clarification in respect of the registration application",
                   severity="compliance", reply="REG-04", sections=["Rule 9(2)"], days=7, working=True),
    "REG-31": dict(title="Intimation of suspension of registration", severity="cancellation",
                   reply="Portal reply to REG-31", sections=["Rule 21A"], days=30),
    "GSTR-3A": dict(title="Notice to return defaulter", severity="compliance",
                    reply="File the pending return", sections=["Section 46"], days=15),
    "CMP-05": dict(title="Show cause notice for denial of composition option", severity="compliance",
                   reply="CMP-06", sections=["Rule 6(4)"], days=15),
}
FORM_RE = re.compile(r"\b(ASMT|DRC|REG|GSTR|CMP|ADT|RFD|MOV|PMT|ITC)\s*[-‐-–]?\s*(\d{1,2}[A-D]?)\b", re.I)
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
DATE_RE = (r"(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{4}-\d{2}-\d{2}|"
           r"\d{1,2}[ -](?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[ -,]*\d{2,4})")
NUM = r"\d[\d,]*(?:\.\d+)?"


def pdf_text(data: bytes) -> str:
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            return "\n".join((p.extract_text() or "") for p in pdf.pages)
    except Exception:
        raise ApiError("bad_pdf", "Could not read the PDF. Upload a text PDF or a clear photo.", 422)


def detect_form(text: str) -> Optional[str]:
    # a line that starts "FORM GST" names the notice itself; other lines may only mention other forms
    for line in text.splitlines():
        if re.match(r"\s*FORM\s+GST\b", line, re.I):
            m = FORM_RE.search(line)
            if m:
                code = f"{m.group(1).upper()}-{m.group(2).upper()}"
                if code in FORMS:
                    return code
    cands = [f"{a.upper()}-{n.upper()}" for a, n in FORM_RE.findall(text)]
    for c in cands:
        if c in FORMS:
            return c
    return cands[0] if cands else None


def _first(pattern: str, text: str, flags: int = re.I | re.M) -> Optional[str]:
    m = re.search(pattern, text, flags)
    return m.group(1).strip() if m else None


def _iso(s: Optional[str]) -> Optional[str]:
    d = to_date(s)
    if d is None and s:
        m = re.match(r"(\d{1,2})[ -]([A-Za-z]{3})[a-z]*[ -,]*(\d{2,4})", s)
        if m:
            y = int(m.group(3))
            d = date(y + 2000 if y < 100 else y, MONTHS.index(m.group(2).lower()) + 1, int(m.group(1)))
    return d.isoformat() if d else None


def add_working_days(d: date, n: int) -> date:
    while n:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def _month_range(text: str) -> Optional[tuple[date, date]]:
    mm = "|".join(m for m in ("january february march april may june july august september october "
                              "november december").split())
    m = re.search(rf"\b({mm})\s+(\d{{4}})\s*(?:to|-|till)\s*({mm})\s+(\d{{4}})", text, re.I)
    if not m:
        return None
    full = "january february march april may june july august september october november december".split()
    a, b = full.index(m.group(1).lower()) + 1, full.index(m.group(3).lower()) + 1
    y2 = int(m.group(4))
    nxt = date(y2 + (b == 12), b % 12 + 1, 1)
    return date(int(m.group(2)), a, 1), nxt - timedelta(days=1)


def _tax_period(text: str) -> Optional[TaxPeriod]:
    fy = re.search(r"\b(?:FY|F\.Y\.|financial year)\s*[:\-]?\s*(\d{4})\s*[-–/]\s*(\d{2,4})", text, re.I)
    rng = re.search(rf"{DATE_RE}\s*(?:to|-|till)\s*{DATE_RE}", text, re.I)
    if fy:
        y = int(fy.group(1))
        return TaxPeriod(**{"from": f"{y}-04-01", "to": f"{y + 1}-03-31",
                            "label": f"FY {y}-{str(y + 1)[-2:]}"})
    mr = _month_range(text)
    if mr:
        label = f"{mr[0].strftime('%b %Y')} to {mr[1].strftime('%b %Y')}"
        return TaxPeriod(**{"from": mr[0].isoformat(), "to": mr[1].isoformat(), "label": label})
    if rng:
        a, b = _iso(rng.group(1)), _iso(rng.group(2))
        if a and b:
            return TaxPeriod(**{"from": a, "to": b, "label": f"{a} to {b}"})
    return None


def _nums(line: str) -> list[float]:
    return [to_float(x) for x in re.findall(NUM, line)]


def _inline_amounts(text: str) -> Optional[Amounts]:
    """Head amounts written in running text: 'CGST Rs 21,450 SGST Rs 21,450 IGST Rs 8,200 Total Rs 51,100'."""
    heads = {}
    for h, v in re.findall(rf"\b(igst|cgst|sgst|cess)\b\s*[:\-]?\s*(?:Rs\.?|INR|₹)\s*({NUM})", text, re.I):
        heads.setdefault(h.lower(), to_float(v))
    if len(heads) < 2:
        return None
    total = _first(rf"\btotal\b[^\n\d]{{0,12}}?(?:Rs\.?|INR|₹)\s*({NUM})", text)
    t = to_float(total) if total else round(sum(heads.values()), 2)
    i = _first(rf"\binterest\b\s*(?:of|:)?\s*(?:Rs\.?|INR|₹)\s*({NUM})", text)
    p = _first(rf"\bpenalty\b\s*(?:of|:)?\s*(?:Rs\.?|INR|₹)\s*({NUM})", text)
    return Amounts(tax=t, interest=to_float(i) if i else None, penalty=to_float(p) if p else None, total=t,
                   by_head=ByHead(**heads))


def _amounts(text: str) -> Optional[Amounts]:
    # OCR output may draw tables as | a | b |; drop the pipes and separator rows
    lines = [re.sub(r"\s*\|\s*", "  ", ln).strip() for ln in text.splitlines()
             if not re.fullmatch(r"[\s|:\-]+", ln)]
    heads = ("igst", "cgst", "sgst", "cess")
    diff = next((ln for ln in lines if re.match(r"(?:total\s+)?(?:difference|excess)\b", ln, re.I)
                 and len(_nums(ln)) >= 4), None)
    if diff:
        n = _nums(diff)
        by = ByHead(**dict(zip(heads, n[:4])))
        total = n[4] if len(n) >= 5 else sum(n[:4])
        return Amounts(tax=total, total=total, by_head=by)
    # tax / interest / penalty / total table (DRC style)
    tot = next((ln for ln in lines if re.match(r"total\b", ln, re.I) and len(_nums(ln)) >= 4), None)
    if tot:
        n = _nums(tot)
        by = {}
        for h in heads:
            row = next((ln for ln in lines if re.match(h + r"\b", ln, re.I) and _nums(ln)), None)
            by[h] = _nums(row)[0] if row else 0.0
        return Amounts(tax=n[0], interest=n[1], penalty=n[2], total=n[3], by_head=ByHead(**by))
    tot_diff = _first(rf"total\s+difference[^:\n]*:\s*Rs\.?\s*({NUM})", text)
    if tot_diff:
        t = to_float(tot_diff)
        return Amounts(tax=t, total=t)
    inline = _inline_amounts(text)
    if inline:
        return inline
    tax = _first(rf"\btax\s*(?:amount)?\s*(?:of|:)?\s*Rs\.?\s*({NUM})", text)
    if tax:
        i = _first(rf"interest\s*(?:of|:)?\s*Rs\.?\s*({NUM})", text)
        p = _first(rf"penalty\s*(?:of|:)?\s*Rs\.?\s*({NUM})", text)
        t = to_float(tax)
        i2, p2 = (to_float(i) if i else None), (to_float(p) if p else None)
        return Amounts(tax=t, interest=i2, penalty=p2, total=t + (i2 or 0.0) + (p2 or 0.0))
    return None


def _discrepancies(text: str, form: Optional[str], amounts: Optional[Amounts]) -> list[Discrepancy]:
    low = text.lower()
    amt = amounts.tax if amounts else None
    if "gstr-3b" in low and "gstr-2b" in low:
        return [Discrepancy(description="ITC claimed in GSTR-3B exceeds ITC available in GSTR-2B",
                            amount=amt)]
    if form == "DRC-01B":
        return [Discrepancy(description="Tax declared in GSTR-1 is more than tax paid in GSTR-3B", amount=amt)]
    if form == "REG-17" or "not filed returns" in low:
        return [Discrepancy(description="Returns not filed for a continuous period of six months",
                            amount=None)]
    return []


def _sections(text: str, default: list[str]) -> list[str]:
    found: list[str] = []
    sec = r"(\d{1,3}[A-Z]?(?:\s?\(\w{1,3}\))*)"
    for m in re.finditer(rf"\bsection[s]?\s+{sec}(?:\s*(?:/|,|and)\s*{sec})*", text, re.I):
        for g in re.findall(sec, m.group(0)):
            found.append("Section " + g.replace(" ", ""))
    for m in re.finditer(r"\brule[s]?\s+(\d{1,3}[A-Z]?(?:\s?\(\w{1,3}\))*)", text, re.I):
        found.append("Rule " + m.group(1).replace(" ", ""))
    out: list[str] = []
    for s in found + default:
        if s not in out:
            out.append(s)
    # drop a bare section when a more specific clause of the same section is listed
    return [s for s in out if not any(o != s and o.startswith(s + "(") for o in out)]


def confidence(found: list[bool], has_form: bool) -> float:
    """Share of expected fields found; below 1.0 whenever any is missing.
    No form found: 0.2. Form found: 0.3 floor plus up to 0.69, so a partial read tops out at 0.99
    and only a complete read reaches 1.0."""
    if not has_form:
        return 0.2
    return round(0.3 + 0.69 * sum(found) / len(found), 2) if not all(found) else 1.0


def extract_rules(text: str) -> NoticeExtraction:
    form = detect_form(text)
    info = FORMS.get(form or "", {})
    gstin = None
    m = re.search(r"GSTIN[^\n:]*[:\-]?\s*(\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z])", text, re.I)
    if m:
        gstin = m.group(1).upper()
    else:
        m = GSTIN_RE.search(text)
        gstin = m.group(0) if m else None
    name = _first(r"^\s*(?:legal\s+name|name(?:\s+of\s+(?:the\s+)?(?:taxpayer|person))?|trade\s+name)\s*[:\-]\s*(.+)$", text)
    ref = _first(r"(?:reference\s*no\.?|ref\.?\s*no\.?|notice\s*no\.?)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{5,})", text)
    issue = _iso(_first(rf"(?<!due )(?<!last )\b(?:date(?:\s+of\s+issue)?)\s*[:\-]\s*{DATE_RE}", text)
                 or _first(rf"\b(?:dated|issued\s+on)\s*[:\-]?\s*{DATE_RE}", text))
    due = _iso(_first(rf"(?:last\s+date[^:\n]*|due\s+date|reply\s+(?:on\s+or\s+)?before|on\s+or\s+before)\s*[:\-]?\s*{DATE_RE}", text))
    if not due and issue and info.get("days"):
        d0 = date.fromisoformat(issue)
        due = (add_working_days(d0, info["days"]) if info.get("working")
               else d0 + timedelta(days=info["days"])).isoformat()
    if form == "DRC-07" and issue and not due:
        due = ladder.appeal_by(date.fromisoformat(issue)).isoformat()  # appeal date, counted from the order date
    amounts = _amounts(text)
    period = _tax_period(text)
    found = [bool(form), bool(gstin), bool(ref), bool(issue), bool(due), bool(period), bool(name)]
    if info.get("severity") in ("scrutiny", "pre_demand", "demand"):
        found.append(amounts is not None)  # money notices must carry amounts
    note = NoticeExtraction(
        form=form, form_title=info.get("title"), severity=info.get("severity"), gstin=gstin,
        legal_name=name, reference_no=ref, issue_date=issue, reply_due_date=due, tax_period=period,
        sections=_sections(text, info.get("sections", [])) if form else [], amounts=amounts,
        discrepancies=_discrepancies(text, form, amounts), reply_form=info.get("reply"),
        confidence=confidence(found, bool(form)), extracted_by="rules", raw_text=text[:4000])
    return note


# ---- pipeline ----------------------------------------------------------------

LLM_INSTRUCTIONS = (
    "You extract fields from an Indian GST notice. Reply with one JSON object only, no prose. Keys: "
    "form (e.g. ASMT-10), form_title, severity (scrutiny|pre_demand|demand|cancellation|compliance), "
    "gstin, legal_name, reference_no, issue_date (YYYY-MM-DD), reply_due_date (YYYY-MM-DD), "
    "tax_period {from, to, label}, sections (list like 'Section 61'), "
    "amounts {tax, interest, penalty, total, by_head {igst, cgst, sgst, cess}} in rupees as numbers, "
    "discrepancies [{description, amount}], reply_form. Use null for anything not in the text. "
    "Never invent values."
)


def _checked_amounts(a: Optional[Amounts]) -> Optional[Amounts]:
    """Cross-check money fields: total = tax + interest + penalty, heads add up to the tax."""
    if a is None:
        return None
    a = a.model_copy(deep=True)
    heads = sum(a.by_head.model_dump().values()) if a.by_head else 0.0
    if a.tax is None and heads:
        a.tax = round(heads, 2)
    if a.tax is None:
        return None
    calc = round(a.tax + (a.interest or 0.0) + (a.penalty or 0.0), 2)
    if a.total is None:
        a.total = calc
    elif abs(a.total - calc) > 1:
        return None  # figures contradict each other; do not trust them
    if a.by_head and abs(heads - a.tax) > 1:
        a.by_head = None
    return a


def merge(rules: NoticeExtraction, model: NoticeExtraction, model_id: str) -> NoticeExtraction:
    """Rules win on exact fields, the model fills gaps, amounts are cross-checked."""
    from .gstin import is_valid
    r, m = rules.model_dump(by_alias=True), model.model_dump(by_alias=True)
    out = dict(r)
    used = False  # True when the model supplied at least one value
    for k, v in m.items():
        if k in ("raw_text", "extracted_by", "confidence", "amounts", "discrepancies"):
            continue
        if r.get(k) in (None, "", []) and v not in (None, "", []):
            if k == "gstin" and not is_valid(str(v)):
                continue
            out[k], used = v, True
    if r.get("gstin") and not is_valid(r["gstin"]) and m.get("gstin") and is_valid(m["gstin"]):
        out["gstin"], used = m["gstin"], True
    mine = _checked_amounts(rules.amounts)
    if mine is None or mine.by_head is None:
        theirs = _checked_amounts(model.amounts)
        if theirs and (mine is None or theirs.tax == mine.tax):
            mine, used = theirs, True
    out["amounts"] = mine.model_dump() if mine else None
    discs = [d.model_dump() for d in (rules.discrepancies or model.discrepancies)]
    if not rules.discrepancies and model.discrepancies:
        used = True
    for d in discs:
        if d["amount"] is None and mine and len(discs) == 1 and rules.form != "REG-17":
            d["amount"] = mine.tax
    out["discrepancies"] = discs
    note = NoticeExtraction.model_validate(out)
    info = FORMS.get(note.form or "", {})
    found = [bool(note.form), bool(note.gstin), bool(note.reference_no), bool(note.issue_date),
             bool(note.reply_due_date), bool(note.tax_period), bool(note.legal_name)]
    if info.get("severity") in ("scrutiny", "pre_demand", "demand"):
        found.append(note.amounts is not None)
    note.confidence = confidence(found, bool(note.form))
    note.extracted_by = model_id  # the model output was parsed and cross-checked against the rules
    return note


_CTRL = re.compile(r"[\x00-\x1f\x7f]")
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")


def _s(v: Any, n: int) -> Optional[str]:
    return _CTRL.sub(" ", v).strip()[:n] or None if isinstance(v, str) else None


def _n(v: Any) -> Optional[float]:
    """A number from a model value (number or text like '1,200'); anything else is None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str) and re.fullmatch(r"\s*(?:Rs\.?|INR|₹)?\s*-?\d[\d,]*(?:\.\d+)?\s*", v, re.I):
        return to_float(re.sub(r"[^\d.\-]", "", v))
    return None


def _clean_amounts(a: Any) -> Optional[dict]:
    if not isinstance(a, dict):
        return None
    out = {k: _n(a.get(k)) for k in ("tax", "interest", "penalty", "total")}
    bh = a.get("by_head")
    out["by_head"] = {h: _n(bh.get(h)) or 0.0 for h in ("igst", "cgst", "sgst", "cess")} if isinstance(bh, dict) else None
    return out


def clean_model_fields(data: dict) -> dict:
    """Keep only well-formed model values; the notice text is untrusted and can steer the model."""
    out: dict = {}
    form = _s(data.get("form"), 20)
    fm = FORM_RE.fullmatch(re.sub(r"(?i)^(?:form\s+)?(?:gst\s+)?", "", form or "").strip())
    form = f"{fm.group(1).upper()}-{fm.group(2).upper()}" if fm else form
    out["form"] = form if form in FORMS or (form and (kb.notice_entry(form) or fm)) else None
    for k, n in (("form_title", 120), ("legal_name", 150), ("reference_no", 60), ("reply_form", 80), ("gstin", 15)):
        out[k] = _s(data.get(k), n)
    if data.get("severity") in ("scrutiny", "pre_demand", "demand", "cancellation", "compliance"):
        out["severity"] = data["severity"]
    for k in ("issue_date", "reply_due_date"):
        v = _s(data.get(k), 10)
        out[k] = v if v and _ISO.fullmatch(v) else None
    tp = data.get("tax_period")
    if isinstance(tp, dict):
        out["tax_period"] = {"from": _s(tp.get("from"), 10), "to": _s(tp.get("to"), 10), "label": _s(tp.get("label"), 40)}
    secs = data.get("sections")
    out["sections"] = [x for x in (_s(v, 40) for v in secs[:10]) if x] if isinstance(secs, list) else []
    out["amounts"] = _clean_amounts(data.get("amounts"))
    ds = data.get("discrepancies")
    out["discrepancies"] = [{"description": _s(d.get("description"), 300) or "", "amount": _n(d.get("amount"))}
                            for d in ds[:20] if isinstance(d, dict)] if isinstance(ds, list) else []
    return out


def model_text(text: str, head: int = 4500, tail: int = 1500) -> str:
    # the order, amounts and signature sit at the end of long notices, so keep both ends
    return text if len(text) <= head + tail else text[:head] + "\n...\n" + text[-tail:]


SHOTS_FILE = Path(__file__).parent / "shots.json"


def shots_for(form: Optional[str]) -> str:
    """Two worked examples for the form the rules detected, from ml/build_shots.py. Empty when the form is unknown."""
    if not form or not SHOTS_FILE.exists():
        return ""
    shots = json.loads(SHOTS_FILE.read_text(encoding="utf-8")).get(form, [])
    return "".join(f"\n\nExample notice:\n{s['text']}\nExample JSON:\n{json.dumps(s['fields'], ensure_ascii=False, separators=(',', ':'))}"
                   for s in shots)


def _llm_extract(text: str, timeout: float = 12, form: Optional[str] = None) -> Optional[tuple[NoticeExtraction, str]]:
    from . import llm
    model_id = llm.extract_model()
    out = llm.complete(LLM_INSTRUCTIONS + shots_for(form), model_text(text), model=model_id, timeout=timeout)
    m = re.search(r"\{.*\}", out or "", re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
        return NoticeExtraction.model_validate(clean_model_fields(data)), model_id
    except Exception:
        return None


SAMPLE_CACHE = Path(__file__).parent / "cache" / "extract.json"


def recorded_model_read(sample_id: str) -> Optional[tuple[NoticeExtraction, str]]:
    """The model's real output for a built-in sample, recorded by samples/build_extract_cache.py."""
    if not SAMPLE_CACHE.exists():
        return None
    hit = json.loads(SAMPLE_CACHE.read_text(encoding="utf-8")).get(sample_id)
    return (NoticeExtraction.model_validate(hit["fields"]), hit["model"]) if hit else None


def extract_from_text(text: str, use_model: bool = True, timeout: float = 12,
                      recorded: Optional[tuple[NoticeExtraction, str]] = None) -> NoticeExtraction:
    """recorded is a stored model read to merge instead of calling the model (built-in samples)."""
    from . import llm
    base = extract_rules(text)
    if recorded:
        base = merge(base, recorded[0], recorded[1])
    elif use_model and llm.enabled() and timeout >= MIN_MODEL_SECONDS:
        got = _llm_extract(text, timeout, base.form)
        if got:
            base = merge(base, got[0], got[1])
    base.time_limit = limits.check(base)
    base.ladder = ladder.check(base)
    base.authenticity = authentic.check(text, base)
    return base


BUDGET_SECONDS = 22  # a photo request must finish well inside the 30 s function limit
MIN_MODEL_SECONDS = 4
OCR_SECONDS = 24  # a page takes 9 to 27 s; after a slow one the rules read the text, with no second model call


MAX_SCAN_PAGES = 2  # measured: two pages at once take about 16 s, four push the notice page past 30 s
MAX_SCAN_TOTAL = 8  # the web app asks for the pages after the first two in further calls, up to this many
MAX_SCAN_TEXT = 20_000
MAX_SCAN_SIDE = 1650  # pixels on the long side, about A4 at 140 dpi; phone scans often declare far larger pages


def render_pages(data: bytes, limit: int = MAX_SCAN_PAGES, skip: int = 0) -> tuple[list[bytes], int]:
    """JPEGs of `limit` pages after the first `skip`, rendered one after another (pdfium is not thread safe), and the page count."""
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            total = len(pdf.pages)
            images = []
            for page in pdf.pages[skip:skip + limit]:
                try:
                    buf = io.BytesIO()
                    dpi = min(150, MAX_SCAN_SIDE * 72 / float(max(page.width, page.height)))
                    page.to_image(resolution=dpi).original.convert("RGB").save(buf, format="JPEG", quality=85)
                    images.append(buf.getvalue())
                except Exception:
                    continue  # one bad page does not lose the others
    except Exception:
        images, total = [], 0
    if not images:
        raise ApiError("bad_pdf", "Could not read the PDF. Upload a text PDF or a clear photo.", 422)
    return images, total


def _ocr(images: list[bytes], mime: str) -> list[str]:
    """The text of each image that could be read, in page order."""
    from concurrent.futures import ThreadPoolExecutor, wait

    from . import llm
    if not llm.enabled():
        raise ApiError("ocr_unavailable",
                       "Reading photos needs the OCR model, which is not configured on this server. "
                       "Upload the PDF or paste the notice text instead.", 503)

    def ocr(img: bytes) -> Optional[str]:
        return llm.complete("Transcribe all text in this image exactly, line by line. Output only the text.",
                            "Transcribe this GST notice.", image=(img, mime), max_tokens=3000, timeout=OCR_SECONDS)

    # the SDK timeout is per network read, so the wall clock is enforced here; a page still running is left out
    pool = ThreadPoolExecutor(max_workers=len(images))
    jobs = [pool.submit(ocr, img) for img in images]
    done, _ = wait(jobs, timeout=OCR_SECONDS)
    pool.shutdown(wait=False, cancel_futures=True)
    texts = [t for t in (j.result() for j in jobs if j in done) if t]  # page order
    if not texts:
        raise ApiError("ocr_unavailable", "The OCR model could not read this image.", 503)
    return texts


def _read_images(images: list[bytes], mime: str) -> tuple[NoticeExtraction, int]:
    """OCR the images in parallel and extract from the joined text; also returns how many were read."""
    import time
    start = time.monotonic()
    texts = _ocr(images, mime)
    # the second model call gets what is left of the budget; with too little left, rules on the OCR text answer
    left = BUDGET_SECONDS - (time.monotonic() - start)
    text = tidy_ocr("\n\n".join(texts))
    res = extract_from_text(text, timeout=min(12, left))
    res.raw_text = text[:MAX_SCAN_TEXT]  # whole, so the client can add the text of further pages to it
    return res, len(texts)


def scan_text(data: bytes, start: int) -> dict:
    """Text of the next MAX_SCAN_PAGES pages of a scanned PDF, from page `start` (counted from 1)."""
    if len(data) > MAX_BYTES:
        raise ApiError("file_too_large", "File is larger than 4 MB.", 413)
    if data[:5] != b"%PDF-":
        raise ApiError("unsupported_file", "Only a PDF has further pages.", 415)
    images, total = render_pages(data, min(MAX_SCAN_PAGES, MAX_SCAN_TOTAL - start + 1), start - 1)
    texts = _ocr(images, "image/jpeg")
    return {"text": tidy_ocr("\n\n".join(texts)), "pages_read": len(texts), "pages_total": total}


def tidy_ocr(text: str) -> str:
    """Undo two habits of the vision model: one table cell per line, and stray marks or spaces inside a GSTIN."""
    out: list[str] = []
    for ln in text.splitlines():
        if out and re.fullmatch(r"\s*(?:Rs\.?\s*)?[\d,]+\.\d{2}\s*", ln):
            out[-1] += "  " + ln.strip()
        else:
            out.append(ln)

    def join(m: re.Match) -> str:
        code = re.sub(r"[^0-9A-Za-z]", "", m.group(2))
        return m.group(1) + code if len(code) == 15 else m.group(0)

    return re.sub(r"(?im)(GSTIN[^\n:]*:\s*)([0-9A-Z][0-9A-Z /.\-]{14,24})$", join, "\n".join(out))


def extract_from_image(data: bytes, mime: str) -> NoticeExtraction:
    return _read_images([data], mime)[0]


MAX_BYTES = 4 * 1024 * 1024


def extract_from_file(name: str, ctype: str, data: bytes, use_model: bool = True) -> NoticeExtraction:
    from . import llm
    if not data:
        raise ApiError("empty_file", "The uploaded file is empty.", 400)
    if len(data) > MAX_BYTES:
        raise ApiError("file_too_large", "File is larger than 4 MB.", 413)
    n = (name or "").lower()
    if data[:5] == b"%PDF-" or n.endswith(".pdf"):
        text = pdf_text(data)
        if len(text.strip()) < 40:  # scanned PDF with no text layer: read the first pages as images
            images, total = render_pages(data)
            res, read = _read_images(images, "image/jpeg")
            res.pages_read, res.pages_total = read, total
            return res
        res = extract_from_text(text, use_model=use_model)
        res.model_pending = not use_model and llm.enabled()
        return res
    if data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n":
        return extract_from_image(data, "image/png" if data[:2] == b"\x89P" else "image/jpeg")
    raise ApiError("unsupported_file", "Upload a PDF, JPG or PNG file (not Word, HEIC or a zip).", 415)
