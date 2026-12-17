"""Reply letter drafting (ASMT-11, DRC-01A Part B, DRC-06, REG-18) and the PDF renderer."""
from __future__ import annotations

import io
import re
from datetime import date
from typing import Any, Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

from . import kb, limits
from .errors import ApiError
from .explain import CITES, indian, money
from .reconcile import rupee_sum
from .models import Citation, NoticeExtraction, ReplyDraft, ReplyPdfRequest, Taxpayer

DISCLAIMER = "Draft for review with your CA before filing."
BANNER = "DRAFT - review with your CA before filing"
FORM_LABEL = {"ASMT-10": "ASMT-11", "DRC-01A": "DRC-01A Part B", "DRC-01": "DRC-06", "REG-17": "REG-18",
              "DRC-01B": "DRC-01B Part B", "DRC-01C": "DRC-01C Part B"}
STATUS_LABEL = {"matched": "Matched", "missing_in_2b": "Not in GSTR-2B", "missing_in_books": "Not in books",
                "amount_mismatch": "Amount mismatch", "gstin_mismatch": "GSTIN mismatch",
                "period_mismatch": "Period mismatch"}


def inr(v: float) -> str:
    return money(float(v))


def _num(v: float) -> str:
    return indian(float(v), 2)


def _fmt_date(iso: Optional[str]) -> str:
    try:
        d = date.fromisoformat(iso) if iso else None
        return f"{d.day} {d.strftime('%b %Y')}" if d else "-"
    except ValueError:
        return iso or "-"


def _tax(b: Optional[dict]) -> float:
    return rupee_sum(float((b or {}).get(h, 0) or 0) for h in ("igst", "cgst", "sgst", "cess"))


def _group(rows: list[dict]) -> dict[str, list[dict]]:
    g: dict[str, list[dict]] = {}
    for r in rows:
        g.setdefault(r.get("status", ""), []).append(r)
    return g


def _recon_points(rec: dict, notice: NoticeExtraction, confirmed: set[str]) -> tuple[list[str], float]:
    """Point-wise submissions from the reconciliation; returns (points, ITC at risk)."""
    rows = rec.get("rows", [])
    s = rec.get("summary", {})
    g = _group(rows)
    risk = float(s.get("excess_itc", 0) or 0)
    pts: list[str] = []
    n_match = len(g.get("matched", []))
    pts.append(f"(a) The taxpayer reconciled its purchase register ({s.get('books_count', len(rows))} invoices) "
               f"with GSTR-2B ({s.get('gstr2b_count', 0)} invoices) invoice by invoice. {n_match} invoices "
               "match in supplier GSTIN, invoice number and tax amount, and no objection arises on them.")
    k = g.get("missing_in_2b", [])
    if k:
        sup = len({r.get("supplier_gstin") for r in k})
        amt = rupee_sum(float(r.get("itc_at_risk", 0)) for r in k)
        goods = ("The goods were received and the invoices are genuine." if "goods_received" in confirmed else
                 "The taxpayer is verifying receipt of the goods and the invoices and will furnish proof.")
        sent = ("The taxpayer has written to each supplier asking them to file or amend their return, and will "
                "furnish the acknowledgements." if "suppliers_written" in confirmed else
                "The taxpayer is verifying this with each supplier and will furnish proof.")
        late = s.get("late_claims", {}).get("count") or any("late_claim" in r for r in rows)
        reavail = ("Any later re-availment will be as permitted under section 16(4)." if late else
                   "re-avail it when the invoices appear in GSTR-2B, within the time allowed by section 16(4).")
        pts.append(f"(b) {len(k)} invoices from {sup} suppliers (ITC {inr(amt)}) are not reflected in GSTR-2B, "
                   f"which depends on the supplier reporting them in GSTR-1/IFF. {goods} {sent} Without "
                   "prejudice, if the department so directs, the taxpayer is ready to reverse this ITC with "
                   "interest under section 50 through FORM GST DRC-03"
                   + (". " if late else " and ") + reavail)
    k = g.get("amount_mismatch", [])
    if k:
        amt = rupee_sum(float(r.get("itc_at_risk", 0)) for r in k)
        pts.append(f"(c) In {len(k)} invoices the tax recorded in the books differs from GSTR-2B, resulting in "
                   f"excess ITC of {inr(amt)}. The taxpayer is verifying these entries against the invoices and "
                   "will correct the books and reverse the excess, if any, with interest.")
    k = g.get("gstin_mismatch", [])
    if k:
        amt = rupee_sum(float(r.get("itc_at_risk", 0)) for r in k)
        pts.append(f"(d) {len(k)} invoice(s) (ITC {inr(amt)}) are recorded in the books under a different "
                   "GSTIN than the one in GSTR-2B, with the same invoice number and tax amount. The taxpayer is "
                   "verifying the GSTIN against the invoice and will correct the books if it was entered wrongly.")
    k = g.get("period_mismatch", [])
    if k:
        amt = rupee_sum(float(r.get("itc_at_risk", 0)) for r in k)
        pts.append(f"(e) {len(k)} invoice(s) (ITC {inr(amt)}) fall in a different period from the notice period. "
                   "They match GSTR-2B and the ITC will be accounted for in the correct period.")
    k = g.get("missing_in_books", [])
    if k:
        pts.append(f"(f) {len(k)} invoice(s) appear in GSTR-2B but not in the books. The taxpayer has not "
                   "claimed ITC on these, so they cause no excess claim.")
    na = s.get("notice_amount")
    expl = s.get("explained_amount")
    if na is not None:
        pts.append(f"(g) Of the amount of {inr(float(na))} mentioned in the notice, {inr(float(expl or 0))} is "
                   f"explained by the items above (ITC at risk {inr(risk)}).")
    else:
        pts.append(f"(g) The ITC at risk on the items above is {inr(risk)}.")
    return pts, risk


def _cite_ids(form: Optional[str], with_itc: bool) -> list[tuple[str, str]]:
    ids = list(CITES.get(form or "", []))
    if with_itc:
        ids += [("16(2)(aa)", "Section 16(2)(aa), CGST Act"), ("16(4)", "Section 16(4), CGST Act"),
                ("50", "Section 50, CGST Act")]
    seen: set[str] = set()
    return [(i, lab) for i, lab in ids if kb.section(i) and not (lab in seen or seen.add(lab))]


def _is_itc(rec: Optional[dict]) -> bool:
    """True for a purchase-register reconciliation (an outward GSTR-1 vs GSTR-3B result has no excess_itc)."""
    return bool(rec) and "excess_itc" in (rec.get("summary") or {})


def _outward_points(out: Optional[dict]) -> list[str]:
    """Part B points for DRC-01B, from an outward (GSTR-1 vs GSTR-3B) comparison when one is sent."""
    pts = ["(a) Part B states the reasons for the difference between the tax declared in GSTR-1 and the tax "
           "paid in GSTR-3B, for example timing of payment or invoices amended later. The supporting "
           "documents are annexed."]
    short = [r for r in (out or {}).get("rows", []) if r.get("status") == "short_paid"]
    if short:
        total = float(((out or {}).get("summary") or {}).get("short_paid_total", 0) or 0)
        months = ", ".join(r["period"] for r in short)
        pts.append(f"(b) The taxpayer's month-wise comparison shows GSTR-1 above GSTR-3B in {months}, a total of "
                   f"{inr(total)}.")
    pts.append("(c) The taxpayer pays through FORM GST DRC-03, with interest, any real shortfall and gives the "
               "payment details in Part B.")
    return pts


def draft_reply(notice: NoticeExtraction, recon: Optional[dict], taxpayer: Taxpayer,
                confirmations: Optional[list[str]] = None) -> ReplyDraft:
    confirmed = set(confirmations or [])
    form = FORM_LABEL.get(notice.form or "", notice.reply_form or "Reply")
    name = taxpayer.name or notice.legal_name or "the taxpayer"
    gstin = taxpayer.gstin or notice.gstin or ""
    ref, issued = notice.reference_no or "", _fmt_date(notice.issue_date) if notice.issue_date else ""
    on = (f" {ref}" if ref else "") + (f" dated {issued}" if issued else "")  # " ZD123 dated 3 Jan 2027", parts optional
    period = notice.tax_period.label if notice.tax_period and notice.tax_period.label else "the period in the notice"
    nform = notice.form or "notice"
    amt = notice.amounts.total if notice.amounts and notice.amounts.total is not None else None
    itc_case = notice.form in ("ASMT-10", "DRC-01A", "DRC-01", "DRC-01C") or bool(recon)

    subject = {"ASMT-10": f"Reply in FORM GST ASMT-11 to notice{on} (FORM GST ASMT-10), {period}",
               "DRC-01A": f"Reply in Part B of FORM GST DRC-01A to intimation{on}, {period}",
               "DRC-01": f"Reply in FORM GST DRC-06 to show cause notice{on}, {period}",
               "DRC-01C": f"Reply in Part B of FORM GST DRC-01C to intimation{on}, {period}",
               "DRC-01B": f"Reply in Part B of FORM GST DRC-01B to intimation{on}, {period}",
               "REG-17": f"Reply in FORM GST REG-18 to show cause notice{on} for cancellation "
                         f"of registration"}.get(notice.form or "",
                                                 f"Reply to {nform}{on}")
    who = [f"{k}: {v}" for k, v in (("Taxpayer", taxpayer.name or notice.legal_name), ("GSTIN", gstin),
                                    ("Address", taxpayer.address)) if v]
    head = ("To,\nThe Proper Officer\nOffice of the State Tax / Central Tax Officer having jurisdiction\n\n"
            + "".join(x + "\n" for x in who) + ("\n" if who else "")
            + f"Reference: {nform}" + (f" no. {ref}" if ref else "") + (f" dated {issued}" if issued else ""))
    paras = [head, "Respected Sir/Madam,", f"Subject: {subject}", "1. Facts"]
    fact = (f"The taxpayer, {name}" + (f" (GSTIN {gstin})" if gstin else "") + f", received the above {nform}"
            + (f" for {period}" if notice.tax_period else "") + ".")
    if amt:
        fact += f" The notice refers to an amount of {inr(amt)}."
    if notice.reply_due_date:
        fact += f" This reply is submitted within the time allowed, that is, on or before {_fmt_date(notice.reply_due_date)}."
    paras.append(fact)
    for d in notice.discrepancies:
        paras.append(f"The notice states: {d.description}" + (f" ({inr(d.amount)})." if d.amount else "."))
    risk = 0.0
    paras.append("2. Submissions")
    if notice.form == "REG-17":
        why = ("The default was unintentional" if "default_unintentional" in confirmed else
               "The taxpayer is verifying the reasons for the default and will furnish an explanation")
        paras += [f"(a) The notice is based on non-filing of returns for a continuous period. {why}, and the "
                  "taxpayer wishes to continue the registration.",
                  "(b) The taxpayer will file all pending returns with tax, interest and late fee, and "
                  "furnish the acknowledgements before the date of hearing.",
                  "(c) No tax liability remains unpaid once the returns are filed, and the revenue is protected."]
    elif notice.form == "DRC-01B":
        paras += _outward_points(recon)
    elif _is_itc(recon):
        pts, risk = _recon_points(recon, notice, confirmed)
        paras += pts
        if notice.form == "DRC-01C":
            paras.append("(h) Part B states these reasons. The taxpayer pays through FORM GST DRC-03, with "
                         "interest under section 50, the ITC that cannot be justified, and gives the payment "
                         "details in Part B.")
        if notice.form == "DRC-01A":
            paras.append("(h) The taxpayer pays the amount it accepts through FORM GST DRC-03 and disputes the "
                         "balance for the reasons above. Payment of the accepted part is made without "
                         "prejudice to the taxpayer's rights.")
    elif notice.form == "DRC-01C":
        paras += ["(a) Part B states the reasons for the difference between the ITC availed in GSTR-3B and the "
                  "ITC available in GSTR-2B, for example ITC of an earlier month not availed earlier, or import "
                  "or SEZ credit that does not appear in GSTR-2B. The supporting documents are annexed.",
                  "(b) The taxpayer pays through FORM GST DRC-03, with interest under section 50, the ITC that "
                  "cannot be justified, and gives the payment details in Part B."]
    else:
        paras.append("(a) The taxpayer disputes the allegations in the notice and will furnish documents and "
                     "an invoice-wise reconciliation in support.")
    ids = _cite_ids(notice.form, itc_case and notice.form != "REG-17")
    cites = [Citation(**kb.cite(i, lab)) for i, lab in ids]
    paras.append("3. Legal grounds")
    grounds = [f"{lab}: {kb.section(i)['summary']}" for i, lab in ids]
    paras += grounds or [f"The taxpayer relies on the provisions of the CGST Act, 2017 and the rules under it "
                         f"applicable to {nform}."]
    late = (limits.check(notice) or {}).get("ground")
    if late:
        paras.append(late)
    paras.append("4. Prayer")
    if notice.form == "REG-17":
        prayer = ("It is prayed that the show cause notice be dropped and the registration be allowed to "
                  "continue.")
    else:
        prayer = ("It is prayed that the explanation above be accepted and the proceedings be dropped to the "
                  "extent explained.")
    prayer += (" The taxpayer also requests a personal hearing under section 75(4) of the CGST Act, 2017, "
               "before any adverse decision is taken.")
    legal = taxpayer.name or notice.legal_name
    sign = [taxpayer.signatory or legal or "", "Authorised signatory" + (f", {legal}" if legal else "")]
    if gstin:
        sign.append(f"GSTIN: {gstin}")
    paras += [prayer, "Yours faithfully,\n\n" + "\n".join(x for x in sign if x)]
    annex = (["Annexure A: invoice-wise reconciliation (purchase register vs GSTR-2B)"] if _is_itc(recon) else [])
    annex.append("Annexure B: copy of the notice")
    return ReplyDraft(form=form, subject=subject, body="\n\n".join(paras), annexures=annex,
                      citations=cites, disclaimer=DISCLAIMER)


# ---- PDF -----------------------------------------------------------------------

RUPEE = re.compile(r"\u20b9\s*")  # the PDF font has no rupee sign


def _drawable(s: Any) -> bool:
    """True when the built-in PDF font (Windows-1252: Latin letters, dashes, curly quotes) can draw every character."""
    try:
        str(s or "").encode("cp1252")
        return True
    except UnicodeEncodeError:
        return False


def _check_script(req: ReplyPdfRequest) -> None:
    """The PDF font cannot draw Hindi or other scripts; say so instead of printing empty boxes."""
    texts = [req.form, req.subject, req.body, req.disclaimer, *req.annexures]
    texts += [x for c in req.citations for x in (c.label, c.url)]
    if _is_itc(req.reconciliation):
        texts += [r.get(k) for r in req.reconciliation.get("rows", []) for k in ("invoice_no", "supplier_gstin")]
    if not all(_drawable(t) for t in texts):
        raise ApiError("unsupported_script", "The PDF can only print English letters and digits. "
                       "Write the subject and the reply in English, then download the PDF again.", 422)


def _styles() -> dict[str, ParagraphStyle]:
    ss = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=ss["Normal"], fontName="Helvetica", fontSize=10, leading=14.5,
                          alignment=TA_JUSTIFY, spaceAfter=6)
    return {
        "body": body,
        "head": ParagraphStyle("head", parent=body, fontName="Helvetica-Bold", fontSize=10.5, spaceBefore=6,
                               textColor=colors.HexColor("#1f3a5f")),
        "sub": ParagraphStyle("sub", parent=body, leftIndent=14),
        "subject": ParagraphStyle("subject", parent=body, fontName="Helvetica-Bold"),
        "title": ParagraphStyle("title", parent=body, fontName="Helvetica-Bold", fontSize=13, alignment=1,
                                spaceAfter=10),
        "small": ParagraphStyle("small", parent=body, fontSize=8, leading=10, alignment=0),
    }


def _decorate(canvas, doc) -> None:
    canvas.saveState()
    w, h = A4
    canvas.setFillColor(colors.HexColor("#fdecea"))
    canvas.rect(0, h - 22, w, 22, stroke=0, fill=1)
    canvas.setFillColor(colors.HexColor("#b00020"))
    canvas.setFont("Helvetica-Bold", 9)
    canvas.drawCentredString(w / 2, h - 15, BANNER)
    canvas.setFillColor(colors.grey)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(20 * mm, 10 * mm, "Prepared with GST Nivaran. Not legal advice.")
    canvas.drawRightString(w - 20 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _paragraphs(text: str, st: dict) -> list:
    out: list = []
    for block in text.split("\n\n"):
        b = block.strip()
        if not b:
            continue
        html = escape(b).replace("\n", "<br/>")
        first = b.split("\n")[0]
        if len(b) < 40 and first[:2].rstrip(".").isdigit() and "\n" not in b:
            out.append(Paragraph(html, st["head"]))
        elif b.startswith("Subject:"):
            out.append(Paragraph(html, st["subject"]))
        elif b.startswith("(") and b[2:3] == ")":
            out.append(Paragraph(html, st["sub"]))
        else:
            out.append(Paragraph(html, st["body"]))
    return out


def _annexure(rec: dict, st: dict) -> list:
    rows = rec.get("rows", [])
    s = rec.get("summary", {})
    story: list = [PageBreak(), Paragraph("Annexure A: invoice-wise reconciliation", st["title"])]
    c = s.get("counts", {})
    story.append(Paragraph(
        "Purchase register vs GSTR-2B. " + ", ".join(f"{STATUS_LABEL.get(k, k)}: {v}" for k, v in c.items() if v)
        + f". ITC at risk: {inr(float(s.get('excess_itc', 0) or 0))}.", st["small"]))
    story.append(Spacer(1, 6))
    data = [["#", "Supplier", "Invoice no", "Date", "Status", "Books tax", "2B tax", "At risk"]]
    sp = ParagraphStyle("cell", parent=st["small"], fontSize=7, leading=8.5)
    for i, r in enumerate(rows, 1):
        name = str(r.get("supplier_name") or "")
        name = name if _drawable(name) else ""  # a name in another script is left out, the GSTIN still identifies it
        sup = f"{escape(name)[:28]}<br/>{escape(str(r.get('supplier_gstin') or ''))}"
        data.append([str(i), Paragraph(sup, sp), Paragraph(escape(str(r.get("invoice_no", ""))), sp),
                     _fmt_date(r.get("invoice_date")), STATUS_LABEL.get(r.get("status", ""), r.get("status", "")),
                     f"{_num(_tax(r.get('books')))}", f"{_num(_tax(r.get('gstr2b')))}",
                     f"{_num(r.get('itc_at_risk', 0) or 0)}"])
    data.append(["", "Total", "", "", "", _num(rupee_sum(_tax(r.get('books')) for r in rows)),
                 _num(rupee_sum(_tax(r.get('gstr2b')) for r in rows)),
                 _num(rupee_sum(float(r.get('itc_at_risk', 0) or 0) for r in rows))])
    t = Table(data, repeatRows=1, colWidths=[8 * mm, 42 * mm, 28 * mm, 18 * mm, 26 * mm, 18 * mm, 18 * mm, 18 * mm])
    style = [("FONTSIZE", (0, 0), (-1, -1), 7), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
             ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef6")),
             ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#999999")),
             ("ALIGN", (5, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")]
    for i, r in enumerate(rows, 1):
        if r.get("status") not in ("matched", "missing_in_books"):
            style.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#fff4e5")))
    t.setStyle(TableStyle(style))
    story.append(t)
    return story


def render_pdf(req: ReplyPdfRequest) -> bytes:
    req = req.model_copy(update={"subject": RUPEE.sub("Rs ", req.subject), "body": RUPEE.sub("Rs ", req.body)})
    _check_script(req)
    st = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm,
                            bottomMargin=18 * mm, title=req.subject, author="GST Nivaran")
    story: list = [Paragraph(f"Reply in {escape(req.form or 'reply')}", st["title"])]
    story += _paragraphs(req.body, st)
    if req.citations:
        story.append(Paragraph("Provisions relied on", st["head"]))
        for c in req.citations:
            story.append(Paragraph(escape(c.label) + (f" - {escape(c.url)}" if c.url else ""), st["small"]))
    if req.annexures:
        story.append(Paragraph("Enclosures", st["head"]))
        for a in req.annexures:
            story.append(Paragraph(escape(a), st["body"]))
    story.append(Paragraph(escape(req.disclaimer or DISCLAIMER), st["small"]))
    if _is_itc(req.reconciliation) and req.reconciliation.get("rows"):
        story += _annexure(req.reconciliation, st)
    doc.build(story, onFirstPage=_decorate, onLaterPages=_decorate)
    return buf.getvalue()
