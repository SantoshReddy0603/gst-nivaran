"""Reconcile a purchase register against GSTR-2B and size the ITC at risk."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

from . import kb
from .gstin import pan_of
from .parsing import Invoice

TOL = 1.0  # rupees
FUZZY_INVOICE = 90
FUZZY_GSTIN = 85
DATE_SLACK = 3  # days
HEADS = ("igst", "cgst", "sgst", "cess")
FLAGGED = ("missing_in_2b", "amount_mismatch", "period_mismatch", "gstin_mismatch")
RATE_LOW, RATE_HIGH = 18.0, 24.0  # Section 50(1) and 50(3), Notification 13/2017-CT
PAY_LATER_DAYS = 30
IST = timezone(timedelta(hours=5, minutes=30))
INTEREST_NOTE = ("Estimate for planning. Interest runs from the GSTR-3B due date of the invoice month (the 20th of "
                 "the next month). Section 50(1) charges 18 percent; Section 50(3) charges 24 percent on ITC wrongly "
                 "availed and also utilised. A lower 50(3) rate was proposed but no notification was found, so both "
                 "rates are shown. Rule 88B explains how the utilisation date is counted.")


def norm_invoice(s: str) -> str:
    """Upper-case, drop separators and leading zeros of numeric runs."""
    toks = re.findall(r"[A-Z]+|\d+", re.sub(r"[\s/\\\-_.,:]+", " ", s.upper()))
    return "".join(t.lstrip("0") or "0" if t.isdigit() else t for t in toks)


def _heads_close(a: Invoice, b: Invoice) -> bool:
    return all(abs(getattr(a, h) - getattr(b, h)) <= TOL for h in HEADS)


def _amt(i: Invoice) -> dict:
    return {"taxable": round(i.taxable, 2), "igst": round(i.igst, 2), "cgst": round(i.cgst, 2),
            "sgst": round(i.sgst, 2), "cess": round(i.cess, 2)}


def _iso(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d else None


def _risk(books: Invoice, b2b: Optional[Invoice], full: bool) -> dict:
    """ITC at risk by head: whole claim if full, else the excess over 2B."""
    out = {}
    for h in HEADS:
        v = getattr(books, h) if full or b2b is None else max(getattr(books, h) - getattr(b2b, h), 0.0)
        out[h] = round(v, 2)
    return out


def _pair(books: list[Invoice], b2b: list[Invoice], key_b, key_g, pairs: list[tuple[Invoice, Invoice]],
          ok=lambda x, y: True) -> tuple[list[Invoice], list[Invoice]]:
    """Pair records sharing a key, preferring the closest total tax."""
    idx: dict = defaultdict(list)
    for g in b2b:
        idx[key_g(g)].append(g)
    left_b: list[Invoice] = []
    used: set[int] = set()
    for b in books:
        cands = [g for g in idx.get(key_b(b), []) if id(g) not in used and ok(b, g)]
        if cands:
            g = min(cands, key=lambda c: abs(c.tax_total - b.tax_total))
            used.add(id(g))
            pairs.append((b, g))
        else:
            left_b.append(b)
    return left_b, [g for g in b2b if id(g) not in used]


def infer_period(books: list[Invoice]) -> tuple[date, date]:
    """Financial year holding most of the register's invoice dates."""
    counts: dict[int, int] = defaultdict(int)
    for b in books:
        if b.inv_date:
            counts[b.inv_date.year if b.inv_date.month >= 4 else b.inv_date.year - 1] += 1
    fy = max(counts, key=counts.get) if counts else date.today().year - 1
    return date(fy, 4, 1), date(fy + 1, 3, 31)


def _out_of_period(i: Invoice, start: date, end: date, check_return: bool) -> bool:
    if i.inv_date and not (start <= i.inv_date <= end):
        return True
    # ITC reported in a 2B return period after the period end
    return bool(check_return and i.period and i.period > end.replace(day=1))


def _late_claim(b: Optional[Invoice]) -> Optional[dict]:
    """Section 16(4): ITC claimed after the November return that follows the invoice's financial year."""
    if not b or not b.period or not b.inv_date:
        return None
    fy = b.inv_date.year if b.inv_date.month >= 4 else b.inv_date.year - 1
    last = date(fy + 1, 11, 1)
    if b.period <= last:
        return None
    return {"claimed_in": b.period.strftime("%Y-%m"), "last_period": last.strftime("%Y-%m")}


def _gstr3b_due(d: date) -> date:
    return date(d.year + (d.month == 12), d.month % 12 + 1, 20)


def interest_block(rows: list[dict], as_of: date) -> dict:
    """Section 50 interest on each flagged invoice from its GSTR-3B due date, at 18 and 24 percent."""
    lines = []
    for r in rows:
        if r["status"] not in FLAGGED or r["itc_at_risk"] <= 0 or not r["invoice_date"]:
            continue
        due = _gstr3b_due(date.fromisoformat(r["invoice_date"]))
        days = max((as_of - due).days, 0)
        later = max((as_of + timedelta(days=PAY_LATER_DAYS) - due).days, 0)
        itc = r["itc_at_risk"]
        lines.append({"supplier_gstin": r["supplier_gstin"], "invoice_no": r["invoice_no"],
                      "invoice_date": r["invoice_date"], "itc_at_risk": itc, "due_date": due.isoformat(),
                      "days": days, "interest_18": round(itc * RATE_LOW / 100 * days / 365, 2),
                      "interest_24": round(itc * RATE_HIGH / 100 * days / 365, 2),
                      "_later": later})
    itc_sum = round(sum(x["itc_at_risk"] for x in lines), 2)
    t18, t24 = (round(sum(x[k] for x in lines), 2) for k in ("interest_18", "interest_24"))
    l18 = sum(x["itc_at_risk"] * RATE_LOW / 100 * x["_later"] / 365 for x in lines)
    l24 = sum(x["itc_at_risk"] * RATE_HIGH / 100 * x["_later"] / 365 for x in lines)
    for x in lines:
        del x["_later"]
    return {"as_of": as_of.isoformat(), "rates": {"low": RATE_LOW, "high": RATE_HIGH}, "lines": lines,
            "totals": {"itc_at_risk": itc_sum, "interest_18": t18, "interest_24": t24},
            "pay_later": {"days": PAY_LATER_DAYS, "extra_18": round(l18 - t18, 2), "extra_24": round(l24 - t24, 2)},
            "note": INTEREST_NOTE, "citation": kb.cite("50", "Section 50, CGST Act")}


def reconcile(books: list[Invoice], gstr2b: list[Invoice], notice_amount: Optional[float] = None,
              period: Optional[tuple[date, date]] = None, today: Optional[date] = None) -> dict:
    start, end = period or infer_period(books)
    # lines marked "ITC not available" in 2B give no credit, so they are treated as absent
    b2b_all = [g for g in gstr2b if g.itc_available]
    na = {id(g): g for g in gstr2b if not g.itc_available}

    pairs: list[tuple[Invoice, Invoice]] = []
    lb, lg = _pair(books, b2b_all, lambda x: (x.gstin, norm_invoice(x.inv_no)),
                   lambda x: (x.gstin, norm_invoice(x.inv_no)), pairs)

    # near-miss invoice numbers under the same GSTIN
    fuzzy: list[tuple[Invoice, Invoice]] = []
    rest_b: list[Invoice] = []
    free_g = list(lg)
    for b in lb:
        nb = norm_invoice(b.inv_no)
        best, score = None, 0.0
        for g in free_g:
            if g.gstin != b.gstin:
                continue
            ng = norm_invoice(g.inv_no)
            s = fuzz.ratio(nb, ng)
            # a near-miss number must also carry a close invoice date, so a recurring bill of the same amount
            # a month later stays apart; short numbers may differ by one keyed-wrong character on the same date
            if b.inv_date and g.inv_date and abs((b.inv_date - g.inv_date).days) > DATE_SLACK:
                continue
            typo = b.inv_date is not None and b.inv_date == g.inv_date and Levenshtein.distance(nb, ng) <= 1
            if (s >= FUZZY_INVOICE or typo) and _heads_close(b, g) and s > score:
                best, score = g, s
        if best:
            free_g.remove(best)
            fuzzy.append((b, best))
        else:
            rest_b.append(b)
    pairs += fuzzy

    # same invoice and amounts under a different (same PAN or near) GSTIN
    gmis: list[tuple[Invoice, Invoice]] = []
    still_b: list[Invoice] = []
    for b in rest_b:
        nb = norm_invoice(b.inv_no)
        best = None
        for g in free_g:
            if g.gstin == b.gstin or not _heads_close(b, g):
                continue
            same_sup = (pan_of(b.gstin) and pan_of(b.gstin) == pan_of(g.gstin)) or \
                fuzz.ratio(b.gstin, g.gstin) >= FUZZY_GSTIN
            if same_sup and fuzz.ratio(nb, norm_invoice(g.inv_no)) >= FUZZY_INVOICE:
                best = g
                break
        if best:
            free_g.remove(best)
            gmis.append((b, best))
        else:
            still_b.append(b)

    rows: list[dict] = []
    risk_total = dict.fromkeys(HEADS, 0.0)

    def add(status: str, b: Optional[Invoice], g: Optional[Invoice], risk: dict, note: str) -> None:
        ref = b or g
        for h in HEADS:
            risk_total[h] += risk[h]
        row = {
            "status": status, "supplier_gstin": ref.gstin, "supplier_name": ref.name or (g.name if g else ""),
            "invoice_no": ref.inv_no, "invoice_date": _iso(ref.inv_date),
            "books": _amt(b) if b else None, "gstr2b": _amt(g) if g else None,
            "itc_at_risk": round(sum(risk.values()), 2), "note": note,
        }
        if status == "gstin_mismatch":
            row["gstr2b_gstin"] = g.gstin
        late = _late_claim(b)
        if late:
            row["late_claim"] = late
        rows.append(row)

    zero = dict.fromkeys(HEADS, 0.0)
    for b, g in pairs:
        if not _heads_close(b, g):
            diff = _risk(b, g, False)
            add("amount_mismatch", b, g, diff,
                f"Tax in books Rs {b.tax_total:,.2f} vs Rs {g.tax_total:,.2f} in GSTR-2B")
        elif _out_of_period(b, start, end, False) or _out_of_period(g, start, end, True):
            add("period_mismatch", b, g, _risk(b, g, True),
                "Invoice or its GSTR-2B return period falls outside the notice period")
        else:
            same_no = norm_invoice(b.inv_no) == norm_invoice(g.inv_no)
            add("matched", b, g, zero, "" if same_no else f"GSTR-2B shows invoice number {g.inv_no}")
    for b, g in gmis:
        add("gstin_mismatch", b, g, _risk(b, g, True),
            f"Books show supplier GSTIN {b.gstin}; GSTR-2B has this invoice under {g.gstin}")
    for b in still_b:
        note = "Supplier has not reported this invoice in GSTR-1"
        for g in na.values():
            if g.gstin == b.gstin and norm_invoice(g.inv_no) == norm_invoice(b.inv_no):
                note = f"GSTR-2B shows ITC not available ({g.reason or 'reason not stated'})"
        add("missing_in_2b", b, None, _risk(b, None, True), note)
    for g in free_g:
        add("missing_in_books", None, g, zero, "In GSTR-2B but not recorded in the purchase register")

    order = {"missing_in_2b": 0, "amount_mismatch": 1, "gstin_mismatch": 2, "period_mismatch": 3,
             "missing_in_books": 4, "matched": 5}
    rows.sort(key=lambda r: (order[r["status"]], -r["itc_at_risk"], r["supplier_gstin"], r["invoice_no"]))

    counts = {k: 0 for k in order}
    for r in rows:
        counts[r["status"]] += 1
    excess = round(sum(risk_total.values()), 2)
    summary = {
        "books_count": len(books), "gstr2b_count": len(gstr2b), "counts": counts,
        "itc_books": _totals(books), "itc_2b": _totals(b2b_all),
        "excess_itc": excess,
        "excess_by_head": {**{h: round(risk_total[h], 2) for h in HEADS}, "total": excess},
        "notice_amount": notice_amount,
        "explained_amount": round(min(excess, notice_amount), 2) if notice_amount is not None else excess,
        "period": {"from": start.isoformat(), "to": end.isoformat()},
    }
    if any(b.period for b in books):  # the register says when each claim was made
        late = [r for r in rows if "late_claim" in r]
        summary["late_claims"] = {"count": len(late), "itc": round(sum(_tax(r["books"]) for r in late), 2)}
    return {"summary": summary, "rows": rows, "suppliers": suppliers(rows),
            "interest": interest_block(rows, today or datetime.now(IST).date())}


def _totals(invs: list[Invoice]) -> dict:
    t = {h: round(sum(getattr(i, h) for i in invs), 2) for h in HEADS}
    t["total"] = round(sum(t.values()), 2)
    return t


def _tax(b: dict) -> float:
    return sum(b[h] for h in HEADS)


def suppliers(rows: list[dict]) -> list[dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    total: dict[str, int] = defaultdict(int)
    for r in rows:
        if r["books"]:
            total[r["supplier_gstin"]] += 1
        if r["status"] in FLAGGED:
            groups[r["supplier_gstin"]].append(r)
    out = []
    for gstin, rs in groups.items():
        name = next((r["supplier_name"] for r in rs if r["supplier_name"]), "")
        share = round(len(rs) / total[gstin], 2) if total[gstin] else 1.0
        out.append({"gstin": gstin, "name": name, "invoices": len(rs), "invoices_total": total[gstin],
                    "risk_share": share, "risk": "high" if share >= .5 else "medium" if share >= .2 else "low",
                    "itc_at_risk": round(sum(r["itc_at_risk"] for r in rs), 2),
                    "message": supplier_message(name, gstin, rs)})
    out.sort(key=lambda s: -s["itc_at_risk"])
    return out


def _fmt_date(iso: Optional[str]) -> str:
    return date.fromisoformat(iso).strftime("%d-%m-%Y") if iso else "-"


def supplier_message(name: str, gstin: str, rs: list[dict]) -> str:
    lines = [f"Namaste {name or 'Sir/Madam'},", "",
             f"We are reviewing our GST input tax credit for GSTIN {gstin} and the following "
             "invoices issued by you are not showing correctly in our GSTR-2B:"]
    for r in rs:
        b = r["books"]
        tax = b["igst"] + b["cgst"] + b["sgst"] + b["cess"]
        why = {"missing_in_2b": "not reported in your GSTR-1/IFF",
               "amount_mismatch": "tax amount differs from what you reported",
               "period_mismatch": "reported in a different return period",
               "gstin_mismatch": "reported under a different GSTIN"}[r["status"]]
        lines.append(f"- Invoice {r['invoice_no']} dated {_fmt_date(r['invoice_date'])}, "
                     f"tax Rs {tax:,.2f} ({why})")
    lines += ["", "Kindly file or amend your GSTR-1 / IFF so that these invoices reflect in our GSTR-2B, "
              "and share the filing acknowledgement. We have a GST notice reply pending, so an early "
              "response will be very helpful.", "", "Thank you."]
    return "\n".join(lines)
