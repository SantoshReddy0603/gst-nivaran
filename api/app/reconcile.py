"""Reconcile a purchase register against GSTR-2B and size the ITC at risk."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

from . import kb
from .explain import indian
from .gstin import pan_of
from .parsing import Invoice

TOL = 1.0  # rupees
FUZZY_INVOICE = 90
FUZZY_GSTIN = 85
DATE_SLACK = 3  # days
HEADS = ("igst", "cgst", "sgst", "cess")
UNCHECKED = ("isd", "impg")  # parsed from GSTR-2B but not matched against the register
FLAGGED = ("missing_in_2b", "amount_mismatch", "period_mismatch", "gstin_mismatch", "late_claim")
INTEREST_RATE = float(kb.fact("50(3)-rate")["value"])  # Section 50(3), percent a year
PAY_LATER_DAYS = 30
IST = timezone(timedelta(hours=5, minutes=30))
INTEREST_NOTE = ("Estimate for planning. Section 50(3) charges {rate} percent a year on ITC wrongly availed and also "
                 "used to pay tax; interest applies only if this ITC was used to pay tax. Rule 88B(3) counts it from "
                 "the date of utilisation, so this estimate starts at the GSTR-3B due date (the 20th of the next "
                 "month) of the {basis}.")
BASIS_TEXT = {"claim_period": "month the register shows the ITC was claimed",
              "invoice_month": "invoice month, because the register has no claim period",
              "mixed": "month the register shows the ITC was claimed, or the invoice month where it has none"}


IMS_RULES = {  # status -> (action, reason); IMS acts only on records the supplier reported in GSTR-1/IFF
    "matched": ("accept", "Matches your purchase register."),
    "amount_mismatch": ("pending", "The tax amount differs from your books. Keep it pending and ask the supplier "
                                   "to correct it."),
    "gstin_mismatch": ("pending", "Reported under a different GSTIN than your books show. Keep it pending and ask "
                                  "the supplier to correct it."),
    "period_mismatch": ("pending", "Reported in a different period than your books. Keep it pending until you "
                                   "have checked the period."),
    "missing_in_books": ("reject_or_pending", "Not in your books. Reject it if the supplier is not yours or you "
                                              "did not receive the goods; keep it pending if you expect to book "
                                              "it, and ask the supplier."),
    "late_claim": ("accept", "Matches GSTR-2B, but it was claimed after the Section 16(4) last date. The IMS action "
                             "does not cure that; ask your CA before relying on this ITC."),
    "missing_in_2b": ("none", "The supplier has not reported it, so there is nothing to act on in IMS. Ask the "
                              "supplier to file it in GSTR-1/IFF."),
}
IMS_CN_NOTE = (" A credit note can be kept pending for one tax period only (from the October 2025 tax period, "
               "GSTN advisory of 23 Sep 2025).")


def paise(v: float) -> int:
    """Rupees to integer paise; every sum below is made in paise so screen, PDF and CSV agree to the paisa."""
    return int(round(v * 100))


def rupees(p: int) -> float:
    return round(p / 100, 2)


def rupee_sum(values) -> float:
    return rupees(sum(paise(v) for v in values))


def _tax_p(i: Invoice) -> int:
    return sum(paise(getattr(i, h)) for h in HEADS)


def norm_invoice(s: str) -> str:
    """Upper-case, drop separators and leading zeros of numeric runs."""
    toks = re.findall(r"[A-Z]+|\d+", re.sub(r"[\s/\\\-_.,:]+", " ", s.upper()))
    return "".join(t.lstrip("0") or "0" if t.isdigit() else t for t in toks)


def _heads_close(a: Invoice, b: Invoice) -> bool:
    return all(abs(paise(getattr(a, h)) - paise(getattr(b, h))) <= paise(TOL) for h in HEADS)


def _amt(i: Invoice) -> dict:
    return {"taxable": round(i.taxable, 2), "igst": round(i.igst, 2), "cgst": round(i.cgst, 2),
            "sgst": round(i.sgst, 2), "cess": round(i.cess, 2)}


def _iso(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d else None


def _risk(books: Invoice, b2b: Optional[Invoice], full: bool) -> dict:
    """ITC at risk by head in paise: whole claim if full, else the excess over 2B."""
    out = {}
    for h in HEADS:
        v = paise(getattr(books, h))
        out[h] = v if full or b2b is None else max(v - paise(getattr(b2b, h)), 0)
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
    """Section 16(4): ITC claimed after the October return of the year after the invoice's financial year
    (the last return that can be filed before the 30 November cut-off)."""
    if not b or not b.period or not b.inv_date:
        return None
    fy = b.inv_date.year if b.inv_date.month >= 4 else b.inv_date.year - 1
    last = date(fy + 1, 10, 1)
    if b.period <= last:
        return None
    return {"claimed_in": b.period.strftime("%Y-%m"), "last_period": last.strftime("%Y-%m")}


def _gstr3b_due(d: date) -> date:
    return date(d.year + (d.month == 12), d.month % 12 + 1, 20)


def _interest_p(itc_p: int, days: int) -> int:
    return int(round(itc_p * INTEREST_RATE / 100 * days / 365))


def interest_block(rows: list[dict], as_of: date) -> dict:
    """Section 50(3) interest on each flagged invoice, from the GSTR-3B due date of the claim month in the
    register, or of the invoice month when the register has none."""
    lines = []
    for r in rows:
        if r["status"] not in FLAGGED or r["itc_at_risk"] <= 0 or not r["invoice_date"]:
            continue
        claim = r.get("claim_period")
        start = date.fromisoformat(claim + "-01") if claim else date.fromisoformat(r["invoice_date"])
        due = _gstr3b_due(start)
        days = max((as_of - due).days, 0)
        later = max((as_of + timedelta(days=PAY_LATER_DAYS) - due).days, 0)
        itc = r["itc_at_risk"]
        itc_p = paise(itc)
        lines.append({"supplier_gstin": r["supplier_gstin"], "invoice_no": r["invoice_no"],
                      "invoice_date": r["invoice_date"], "itc_at_risk": itc, "due_date": due.isoformat(),
                      "days": days, "basis": "claim_period" if claim else "invoice_month",
                      "interest": rupees(_interest_p(itc_p, days)),
                      "_later": _interest_p(itc_p, later)})
    itc_sum = rupee_sum(x["itc_at_risk"] for x in lines)
    total = rupee_sum(x["interest"] for x in lines)
    later = sum(x["_later"] for x in lines)
    for x in lines:
        del x["_later"]
    bases = {x["basis"] for x in lines}
    basis = bases.pop() if len(bases) == 1 else "mixed" if bases else "invoice_month"
    return {"as_of": as_of.isoformat(), "rate": INTEREST_RATE, "basis": basis, "lines": lines,
            "totals": {"itc_at_risk": itc_sum, "interest": total},
            "pay_later": {"days": PAY_LATER_DAYS, "extra": rupees(later - paise(total))},
            "note": INTEREST_NOTE.format(rate=f"{INTEREST_RATE:g}", basis=BASIS_TEXT[basis]),
            "citation": kb.cite("50", "Section 50, CGST Act")}


def _split(total: int, parts: list[int]) -> list[int]:
    """Share total paise over parts in proportion, by largest remainder, so the shares add up to total."""
    whole = sum(parts)
    if not whole:
        return [0] * len(parts)
    shares = [total * x // whole for x in parts]
    order = sorted(range(len(parts)), key=lambda i: (-(total * parts[i] % whole), i))
    for i in order[: total - sum(shares)]:
        shares[i] += 1
    return shares


def pay_now(rows: list[dict], interest: dict) -> dict:
    """What to enter in DRC-03 to pay the flagged ITC back: tax and interest per head, with the cost of waiting."""
    due = {(x["supplier_gstin"], x["invoice_no"]): paise(x["interest"]) for x in interest["lines"]}
    tax = dict.fromkeys(HEADS, 0)
    intr = dict.fromkeys(HEADS, 0)
    for r in rows:
        key = (r["supplier_gstin"], r["invoice_no"])
        if r["status"] not in FLAGGED or r["itc_at_risk"] <= 0 or key not in due:
            continue
        parts = [paise(r["risk_heads"][h]) for h in HEADS]
        for h, t, i in zip(HEADS, parts, _split(due[key], parts)):
            tax[h] += t
            intr[h] += i
    heads = [{"head": h, "tax": rupees(tax[h]), "interest": rupees(intr[h]), "total": rupees(tax[h] + intr[h])} for h in HEADS]
    return {"heads": heads, "tax": rupees(sum(tax.values())), "interest": rupees(sum(intr.values())),
            "total": rupees(sum(tax.values()) + sum(intr.values())),
            "wait_days": interest["pay_later"]["days"], "wait_extra": interest["pay_later"]["extra"],
            "form": "DRC-03", "as_of": interest["as_of"]}


def reconcile(books: list[Invoice], gstr2b: list[Invoice], notice_amount: Optional[float] = None,
              period: Optional[tuple[date, date]] = None, today: Optional[date] = None,
              before_notice: bool = False) -> dict:
    start, end = period or infer_period(books)
    # lines marked "ITC not available" in 2B give no credit, so they are treated as absent
    not_checked = [g for g in gstr2b if g.kind in UNCHECKED]
    gstr2b = [g for g in gstr2b if g.kind not in UNCHECKED]
    b2b_all = [g for g in gstr2b if g.itc_available]
    na_idx = {(g.gstin, norm_invoice(g.inv_no)): g for g in gstr2b if not g.itc_available}

    pairs: list[tuple[Invoice, Invoice]] = []
    lb, lg = _pair(books, b2b_all, lambda x: (x.gstin, norm_invoice(x.inv_no)),
                   lambda x: (x.gstin, norm_invoice(x.inv_no)), pairs)

    # free 2B rows are indexed by GSTIN and PAN, so matching does not scan every row for every book line
    free: dict[int, Invoice] = {id(g): g for g in lg}
    norm = {id(g): norm_invoice(g.inv_no) for g in lg}
    by_gstin: dict[str, list[Invoice]] = defaultdict(list)
    by_pan: dict[str, list[Invoice]] = defaultdict(list)
    for g in lg:
        by_gstin[g.gstin].append(g)
        if pan_of(g.gstin):
            by_pan[pan_of(g.gstin)].append(g)

    # near-miss invoice numbers under the same GSTIN
    fuzzy: list[tuple[Invoice, Invoice]] = []
    rest_b: list[Invoice] = []
    for b in lb:
        nb = norm_invoice(b.inv_no)
        best, score = None, 0.0
        for g in by_gstin.get(b.gstin, ()):
            if id(g) not in free:
                continue
            ng = norm[id(g)]
            s = fuzz.ratio(nb, ng)
            # a near-miss number must also carry a close invoice date, so a recurring bill of the same amount
            # a month later stays apart; short numbers may differ by one keyed-wrong character on the same date
            if b.inv_date and g.inv_date and abs((b.inv_date - g.inv_date).days) > DATE_SLACK:
                continue
            typo = b.inv_date is not None and b.inv_date == g.inv_date and Levenshtein.distance(nb, ng) <= 1
            if (s >= FUZZY_INVOICE or typo) and _heads_close(b, g) and s > score:
                best, score = g, s
        if best:
            del free[id(best)]
            fuzzy.append((b, best))
        else:
            rest_b.append(b)
    pairs += fuzzy

    # same invoice and amounts under a different (same PAN or near) GSTIN
    gmis: list[tuple[Invoice, Invoice]] = []
    still_b: list[Invoice] = []
    order_of = {id(g): n for n, g in enumerate(lg)}
    for b in rest_b:
        nb = norm_invoice(b.inv_no)
        pool = {id(g): g for g in by_pan.get(pan_of(b.gstin), ())} if pan_of(b.gstin) else {}
        for ctin, gs in by_gstin.items():  # a mistyped GSTIN may not share the PAN
            if ctin != b.gstin and fuzz.ratio(b.gstin, ctin) >= FUZZY_GSTIN:
                pool.update({id(g): g for g in gs})
        best = None
        for g in sorted(pool.values(), key=lambda x: order_of[id(x)]):
            if id(g) in free and g.gstin != b.gstin and _heads_close(b, g) \
                    and fuzz.ratio(nb, norm[id(g)]) >= FUZZY_INVOICE:
                best = g
                break
        if best:
            del free[id(best)]
            gmis.append((b, best))
        else:
            still_b.append(b)
    free_g = list(free.values())

    rows: list[dict] = []
    risk_total = dict.fromkeys(HEADS, 0)

    def add(status: str, b: Optional[Invoice], g: Optional[Invoice], risk: dict, note: str, code: str = "",
            args: Optional[dict] = None) -> None:
        ref = b or g
        if status != "late_claim":  # the notice difference is about GSTR-2B; a late claim is extra exposure
            for h in HEADS:
                risk_total[h] += risk[h]
        row = {
            "status": status, "supplier_gstin": ref.gstin, "supplier_name": ref.name or (g.name if g else ""),
            "invoice_no": ref.inv_no, "invoice_date": _iso(ref.inv_date),
            "books": _amt(b) if b else None, "gstr2b": _amt(g) if g else None,
            "itc_at_risk": rupees(sum(risk.values())), "risk_heads": {h: rupees(risk[h]) for h in HEADS}, "note": note,
            "note_code": code, "note_args": args or {},
        }
        kind = (g or ref).kind
        if kind in ("cn", "dn"):
            row["doc_type"] = kind
        act, why = IMS_RULES[status]
        if kind == "cn" and "pending" in act:
            why += IMS_CN_NOTE
        row["ims"] = {"action": act, "reason": why}
        if status == "gstin_mismatch":
            row["gstr2b_gstin"] = g.gstin
        if b and b.period:
            row["claim_period"] = b.period.strftime("%Y-%m")
        late = _late_claim(b)
        if late:
            row["late_claim"] = late
        rows.append(row)

    zero = dict.fromkeys(HEADS, 0)
    for b, g in pairs:
        if not _heads_close(b, g):
            diff = _risk(b, g, False)
            bt, gt = indian(_tax_p(b) / 100, 2), indian(_tax_p(g) / 100, 2)
            add("amount_mismatch", b, g, diff, f"Tax in books Rs {bt} vs Rs {gt} in GSTR-2B", "amount", {"b": bt, "g": gt})
        elif _out_of_period(b, start, end, False) or _out_of_period(g, start, end, True):
            add("period_mismatch", b, g, _risk(b, g, True),
                "Invoice or its GSTR-2B return period falls outside the notice period", "period")
        elif _late_claim(b):
            add("late_claim", b, g, _risk(b, g, True), "Matches GSTR-2B but was claimed after the Section 16(4) "
                "last date", "late_claim")
        else:
            same_no = norm_invoice(b.inv_no) == norm_invoice(g.inv_no)
            add("matched", b, g, zero, "" if same_no else f"GSTR-2B shows invoice number {g.inv_no}",
                "" if same_no else "inv_no", {"n": g.inv_no})
    for b, g in gmis:
        add("gstin_mismatch", b, g, _risk(b, g, True),
            f"Books show supplier GSTIN {b.gstin}; GSTR-2B has this invoice under {g.gstin}", "gstin",
            {"b": b.gstin, "g": g.gstin})
    for b in still_b:
        note, code, args = "Supplier has not reported this invoice in GSTR-1", "not_reported", {}
        g = na_idx.get((b.gstin, norm_invoice(b.inv_no)))
        if g:
            note = f"GSTR-2B shows ITC not available ({g.reason or 'reason not stated'})"
            code, args = ("itc_na", {"r": g.reason}) if g.reason else ("itc_na_none", {})
        add("missing_in_2b", b, None, _risk(b, None, True), note, code, args)
    for g in free_g:
        code = {"cn": "cn_not_in_books", "dn": "dn_not_in_books"}.get(g.kind, "not_in_books")
        note = {"cn": "Credit note in GSTR-2B that is not in the purchase register; it reduces your ITC, "
                      "ask your CA how to record it",
                "dn": "Debit note in GSTR-2B that is not in the purchase register"}.get(
            g.kind, "In GSTR-2B but not recorded in the purchase register")
        add("missing_in_books", None, g, zero, note, code)

    order = {"missing_in_2b": 0, "amount_mismatch": 1, "gstin_mismatch": 2, "period_mismatch": 3,
             "late_claim": 4, "missing_in_books": 5, "matched": 6}
    rows.sort(key=lambda r: (order[r["status"]], -r["itc_at_risk"], r["supplier_gstin"], r["invoice_no"]))

    counts = {k: 0 for k in order}
    for r in rows:
        counts[r["status"]] += 1
    excess = rupees(sum(risk_total.values()))
    summary = {
        "books_count": len(books), "gstr2b_count": len(gstr2b), "counts": counts,
        "itc_books": _totals(books), "itc_2b": _totals(b2b_all),
        "excess_itc": excess,
        "excess_by_head": {**{h: rupees(risk_total[h]) for h in HEADS}, "total": excess},
        "notice_amount": notice_amount,
        "explained_amount": round(min(excess, notice_amount), 2) if notice_amount is not None else excess,
        "period": {"from": start.isoformat(), "to": end.isoformat()},
    }
    if any(b.period for b in books):  # the register says when each claim was made
        late = [r for r in rows if "late_claim" in r]
        summary["late_claims"] = {"count": len(late), "itc": rupees(sum(_tax(r["books"]) for r in late))}
    interest = interest_block(rows, today or datetime.now(IST).date())
    return {"summary": summary, "rows": rows, "not_checked": _not_checked(not_checked), "ims": ims_block(rows),
            "suppliers": suppliers(rows, before_notice),
            "interest": interest, "pay_now": pay_now(rows, interest)}


def ims_block(rows: list[dict]) -> dict:
    n = {a: sum(r["ims"]["action"] == a for r in rows) for a in ("accept", "pending", "reject_or_pending", "none")}
    f = kb.fact("ims")
    line = (f"Before you file GSTR-3B, open Invoice Management System (IMS) on the GST portal: accept {n['accept']} "
            f"matched records, keep {n['pending']} pending and decide on {n['reject_or_pending']} that are not in "
            "your books. A record with no action is deemed accepted when GSTR-2B is generated.")
    return {"counts": n, "line": line, "note": f["fact"], "citation": {"label": "GST portal IMS FAQs",
                                                                       "url": f["source_url"]}}


def _not_checked(invs: list[Invoice]) -> list[dict]:
    """ISD and import lines of GSTR-2B: shown to the user, not matched."""
    return [{"section": g.kind, "gstin": g.gstin, "doc_no": g.inv_no, "doc_date": _iso(g.inv_date),
             "tax": rupees(_tax_p(g))} for g in invs]


def _totals(invs: list[Invoice]) -> dict:
    t = {h: rupees(sum(paise(getattr(i, h)) for i in invs)) for h in HEADS}
    t["total"] = rupee_sum(t.values())
    return t


def _tax(b: dict) -> float:
    return sum(paise(b[h]) for h in HEADS)


def suppliers(rows: list[dict], before_notice: bool = False) -> list[dict]:
    """One card per supplier PAN, so a wrong-GSTIN row joins its supplier. Risk is the share of the supplier's
    claimed tax (in rupees) that is at risk, not the share of invoices."""
    groups: dict[str, list[dict]] = defaultdict(list)
    claimed: dict[str, int] = defaultdict(int)
    count: dict[str, int] = defaultdict(int)
    for r in rows:
        key = pan_of(r["supplier_gstin"]) or r["supplier_gstin"]
        if r["books"]:
            claimed[key] += _tax(r["books"])
            count[key] += 1
        if r["status"] in FLAGGED and r["status"] != "late_claim":  # a late claim is not the supplier's to fix
            groups[key].append(r)
    out = []
    for key, rs in groups.items():
        gstins = sorted({r["supplier_gstin"] for r in rs}, key=lambda g: (-sum(r["supplier_gstin"] == g for r in rs), g))
        name = next((r["supplier_name"] for r in rs if r["supplier_name"]), "")
        at_risk = sum(paise(r["itc_at_risk"]) for r in rs)
        share = round(min(at_risk / claimed[key], 1.0), 2) if claimed[key] else 1.0
        out.append({"gstin": gstins[0], "gstins": gstins, "name": name, "invoices": len(rs),
                    "invoices_total": count[key], "risk_share": share,
                    "risk": "high" if share >= .5 else "medium" if share >= .2 else "low",
                    "itc_at_risk": rupees(at_risk),
                    "message": supplier_message(name, gstins, rs, before_notice=before_notice),
                    "messages": {lang: {tone: supplier_message(name, gstins, rs, tone, lang, before_notice)
                                        for tone in TONES} for lang in ("en", "hi")}})
    out.sort(key=lambda s: -s["itc_at_risk"])
    return out


def _fmt_date(iso: Optional[str]) -> str:
    return date.fromisoformat(iso).strftime("%d-%m-%Y") if iso else "-"


TONES = ("polite", "firm")
WHY = {
    "en": {"missing_in_2b": "not reported in your GSTR-1/IFF",
           "amount_mismatch": "tax amount differs from what you reported",
           "period_mismatch": "reported in a different return period",
           "gstin_mismatch": "reported under a different GSTIN"},
    "hi": {"missing_in_2b": "आपके GSTR-1/IFF में नहीं दिखा",
           "amount_mismatch": "कर की राशि आपकी रिपोर्ट से अलग है",
           "period_mismatch": "दूसरे रिटर्न अवधि में दिखा",
           "gstin_mismatch": "दूसरे GSTIN के नाम से दिखा"},
}
TEXT = {
    "en": {
        "hello": "Namaste {name},",
        "intro": "We are reviewing our GST input tax credit for GSTIN {gstin} and the following invoices issued "
                 "by you are not showing correctly in our GSTR-2B:",
        "line": "- Invoice {no} dated {date}, tax Rs {tax} ({why})",
        "polite": "Kindly file or amend your GSTR-1 / IFF so that these invoices reflect in our GSTR-2B, and "
                  "share the filing acknowledgement. We have a GST notice reply pending, so an early response "
                  "will be very helpful.",
        "firm": "Please file or amend your GSTR-1 / IFF for these invoices within 7 days and send us the filing "
                "acknowledgement. Our input tax credit on them is at risk and a GST notice is pending. Until "
                "they reflect in our GSTR-2B we may have to hold back payment of the related tax amount.",
        "thanks": "Thank you.", "anon": "Sir/Madam"},
    "hi": {
        "hello": "नमस्ते {name},",
        "intro": "हम अपने GSTIN {gstin} का GST इनपुट टैक्स क्रेडिट जाँच रहे हैं। आपके द्वारा जारी ये चालान हमारे "
                 "GSTR-2B में सही नहीं दिख रहे हैं:",
        "line": "- चालान {no}, दिनांक {date}, कर Rs {tax} ({why})",
        "polite": "कृपया अपना GSTR-1 / IFF दाखिल या संशोधित करें ताकि ये चालान हमारे GSTR-2B में दिखें, और दाखिल "
                  "करने की पावती हमें भेजें। हमारा एक GST नोटिस का जवाब बाकी है, इसलिए जल्दी जवाब से बहुत मदद होगी।",
        "firm": "कृपया इन चालानों के लिए अपना GSTR-1 / IFF 7 दिन के भीतर दाखिल या संशोधित करें और पावती हमें भेजें। "
                "इन पर हमारा इनपुट टैक्स क्रेडिट जोखिम में है और GST नोटिस लंबित है। जब तक ये हमारे GSTR-2B में "
                "नहीं दिखते, हमें संबंधित कर राशि का भुगतान रोकना पड़ सकता है।",
        "thanks": "धन्यवाद।", "anon": "महोदय/महोदया"},
}


# Sentences about a pending notice, with what to say when the check is made before any notice.
NOTICE_TEXT = {
    "en": {"We have a GST notice reply pending, so an early response": "An early response",
           " is at risk and a GST notice is pending.": " is at risk."},
    "hi": {"हमारा एक GST नोटिस का जवाब बाकी है, इसलिए जल्दी जवाब": "जल्दी जवाब",
           " जोखिम में है और GST नोटिस लंबित है।": " जोखिम में है।"},
}


def supplier_message(name: str, gstin, rs: list[dict], tone: str = "polite", lang: str = "en",
                     before_notice: bool = False) -> str:
    t = TEXT[lang]
    ids = gstin if isinstance(gstin, str) else ", ".join(gstin)
    lines = [t["hello"].format(name=name or t["anon"]), "", t["intro"].format(gstin=ids)]
    for r in rs:
        b = r["books"]
        lines.append(t["line"].format(no=r["invoice_no"], date=_fmt_date(r["invoice_date"]),
                                      tax=indian(_tax(b) / 100, 2), why=WHY[lang][r["status"]]))
    ask = t[tone]
    for old, new in NOTICE_TEXT[lang].items() if before_notice else ():
        ask = ask.replace(old, new)
    return "\n".join(lines + ["", ask, "", t["thanks"]])
