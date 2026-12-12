"""GSTR-1 vs GSTR-3B outward tax comparison, month by month and tax head by tax head."""
from __future__ import annotations

import io
import json
import re
from collections import defaultdict
from datetime import date
from typing import Any, Optional

from openpyxl import load_workbook

from . import kb
from .errors import ApiError
from .parsing import _decode, _match_field, _norm_header, _sheet_rows, period_of, read_csv, to_float

HEADS = ("igst", "cgst", "sgst", "cess")
TOLERANCE = 1.0  # rupees; below this a month counts as matching (rounding)
_PERIOD_NAMES = ("period", "month", "taxperiod", "returnperiod", "retperiod", "rtnprd", "fp")
TEMPLATE_CSV = (
    "Period,Taxable value,IGST,CGST,SGST,Cess\n"
    "2025-04,500000,0,45000,45000,0\n"
    "2025-05,520000,36000,28800,28800,0\n"
)


def _period(v: Any) -> Optional[date]:
    s = str(v or "").strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})(-\d{1,2})?", s)
    if m and 1 <= int(m.group(2)) <= 12:
        return date(int(m.group(1)), int(m.group(2)), 1)
    return period_of(v if not isinstance(v, str) else s)


def _row_from_cells(headers: dict[str, int], r: list[Any]) -> Optional[dict]:
    p = _period(r[headers["period"]]) if headers["period"] < len(r) else None
    if p is None:
        return None
    vals = {h: to_float(r[headers[h]]) if h in headers and headers[h] < len(r) else 0.0
            for h in ("taxable",) + HEADS}
    return {"period": p, **vals}


def _from_table(rows: list[list[Any]]) -> list[dict]:
    for i, row in enumerate(rows[:40]):
        headers: dict[str, int] = {}
        for j, cell in enumerate(row):
            h = _norm_header(cell)
            f = "period" if h in _PERIOD_NAMES else _match_field(h)
            if f in ("period", "taxable") + HEADS and f not in headers:
                headers[f] = j
        if "period" in headers and set(headers) & set(HEADS):
            out = [_row_from_cells(headers, r) for r in rows[i + 1:]]
            return [x for x in out if x]
    raise ApiError("bad_columns", "Could not find a Period column and tax columns (IGST, CGST, SGST, Cess). "
                   "Use the CSV template: Period, Taxable value, IGST, CGST, SGST, Cess.", 422)


def rows_from_json(data: Any) -> list[dict]:
    if isinstance(data, dict):
        data = data.get("rows") or data.get("months") or []
    out = []
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict):
            continue
        low = {_norm_header(k): v for k, v in item.items()}
        p = _period(next((low[k] for k in _PERIOD_NAMES if k in low), None))
        if p is None:
            continue
        out.append({"period": p, "taxable": to_float(low.get("taxable") or low.get("taxablevalue") or low.get("txval")),
                    **{h: to_float(low.get(h)) for h in HEADS}})
    if not out:
        raise ApiError("bad_outward", "No monthly rows found. Send a list of {period, igst, cgst, sgst, cess}.", 422)
    return out


def parse_summary(filename: str, data: bytes) -> list[dict]:
    """Read one monthly summary file (.csv, .xlsx or .json) into rows of period and amounts."""
    name = (filename or "").lower()
    if not data.strip():
        raise ApiError("empty_file", f"{filename or 'The file'} is empty.", 422)
    try:
        if name.endswith(".json") or data.lstrip()[:1] in (b"{", b"["):
            return rows_from_json(json.loads(_decode(data)))
        if name.endswith((".xlsx", ".xlsm")):
            wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
            err: Optional[ApiError] = None
            for ws in wb.worksheets:
                try:
                    return _from_table(_sheet_rows(ws))
                except ApiError as e:
                    err = err or e
            raise err or ApiError("bad_outward", "Workbook has no sheets.", 422)
        return _from_table(read_csv(data))
    except ApiError:
        raise
    except Exception:
        raise ApiError("bad_outward", "Could not read the file. Upload a .csv, .xlsx or .json summary.", 422)


def _by_month(rows: list[dict]) -> dict[date, dict[str, float]]:
    out: dict[date, dict[str, float]] = defaultdict(lambda: dict.fromkeys(("taxable",) + HEADS, 0.0))
    for r in rows:
        for k in ("taxable",) + HEADS:
            out[r["period"]][k] += r[k]
    return out


def _tax(d: dict[str, float]) -> dict[str, float]:
    t = {h: round(d[h], 2) for h in HEADS}
    return {"taxable": round(d["taxable"], 2), **t, "total": round(sum(t.values()), 2)}


def _next_steps(periods: list[date]) -> tuple[list[str], list[dict]]:
    if not periods:
        return (["No month shows less tax paid in GSTR-3B than declared in GSTR-1. Keep both returns with this "
                 "comparison in case an officer asks."], [])
    last_old = max(periods) <= date(2024, 3, 1)
    steps = [
        "Check each month below. Common reasons are invoices amended after filing, credit notes, or an invoice "
        "reported in GSTR-1 but left out of the GSTR-3B liability.",
        "If the shortfall is real, pay it with interest through DRC-03. Interest under Section 50(1) is 18 percent "
        "a year on tax paid late.",
        "Paying before any notice is allowed: Section 73(5) for periods up to FY 2023-24 and Section 74A for "
        "FY 2024-25 onward (no notice or penalty for non-fraud cases when tax and interest are paid before the notice).",
        "If a notice already came (ASMT-10, DRC-01A, DRC-01 or DRC-01B), reply with this month-wise table, "
        "proof of the explained differences and the DRC-03 details for any amount you accept.",
        "The system alert DRC-01B (Rule 88C) asks for the GSTR-1 against GSTR-3B difference to be paid or explained; "
        "the 7 day period reported in secondary sources is unverified, so follow the date on the intimation.",
    ]
    if last_old:
        steps[2] = ("Paying before any notice is allowed under Section 73(5) for periods up to FY 2023-24 "
                    "(tax with interest, no penalty).")
    return steps, [c for c in (kb.cite("50", "Section 50 interest"), kb.cite("73", "Section 73"),
                               kb.cite("74A", "Section 74A"), kb.cite("61", "Section 61 scrutiny")) if c]


def compare(gstr1_rows: list[dict], gstr3b_rows: list[dict]) -> dict:
    g1, g3 = _by_month(gstr1_rows), _by_month(gstr3b_rows)
    zero = dict.fromkeys(("taxable",) + HEADS, 0.0)
    rows, short_by, short_periods = [], dict.fromkeys(HEADS, 0.0), []
    for p in sorted(set(g1) | set(g3)):
        a, b = _tax(g1.get(p, zero)), _tax(g3.get(p, zero))
        diff = {h: round(a[h] - b[h], 2) for h in HEADS}
        diff["total"] = round(sum(diff.values()), 2)
        status = "short_paid" if diff["total"] > TOLERANCE else "excess_paid" if diff["total"] < -TOLERANCE else "matched"
        if status == "short_paid":
            short_periods.append(p)
            for h in HEADS:
                short_by[h] += max(diff[h], 0.0)
        note = {"short_paid": "Tax declared in GSTR-1 is more than tax paid in GSTR-3B.",
                "excess_paid": "Tax paid in GSTR-3B is more than declared in GSTR-1.",
                "matched": "Matches within Rs 1."}[status]
        if p not in g1 or p not in g3:
            note += " The month is missing from the " + ("GSTR-1" if p not in g1 else "GSTR-3B") + " file."
        rows.append({"period": p.strftime("%Y-%m"), "gstr1": a, "gstr3b": b, "difference": diff,
                     "status": status, "note": note})
    short_rows = [r for r in rows if r["status"] == "short_paid"]
    short_total = round(sum(r["difference"]["total"] for r in short_rows), 2)
    steps, cites = _next_steps(short_periods)
    return {
        "summary": {
            "months": len(rows), "short_paid_months": len(short_rows),
            "short_paid_total": short_total,
            "short_paid_by_head": {h: round(v, 2) for h, v in short_by.items()},
            "excess_paid_total": round(-sum(r["difference"]["total"] for r in rows if r["status"] == "excess_paid"), 2),
            "gstr1_total": round(sum(r["gstr1"]["total"] for r in rows), 2),
            "gstr3b_total": round(sum(r["gstr3b"]["total"] for r in rows), 2),
        },
        "rows": rows, "next_steps": steps, "citations": cites,
    }
