"""Generate the three sample cases (fake data, watermarked SAMPLE).

Run from the api folder:  python samples/generate.py
"""
from __future__ import annotations

import io
import json
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import reportlab  # noqa: E402

from app import gstin as G  # noqa: E402
from app.parsing import parse_gstr2b_json, parse_register  # noqa: E402
from app.reconcile import reconcile  # noqa: E402

WATERMARK = "SAMPLE - FOR DEMONSTRATION ONLY"
VERA = Path(reportlab.__file__).parent / "fonts" / "VeraBd.ttf"

TAXPAYER = {"name": "SAMPLE TRADERS", "gstin": G.make("29", "ABCDE1234F"),
            "address": "No. 14, Sample Market Road, Sampleville, Karnataka - 560001"}

SUPPLIERS = [  # name, state, PAN
    ("SAMPLE AGRO FOODS PVT LTD", "29", "AAACS1111A"), ("DEMO STEEL TRADING CO", "27", "AAACD2222B"),
    ("FICTIONAL PACKAGING LLP", "29", "AAAFF3333C"), ("EXAMPLE ELECTRICALS", "33", "AAAFE4444D"),
    ("SAMPLE STATIONERS", "29", "AAAPS5555E"), ("DEMO CHEMICALS PVT LTD", "24", "AAACD6666F"),
    ("TEST PLASTICS", "29", "AAATT7777G"), ("FICTIONAL TEXTILES", "36", "AAAFT8888H"),
    ("EXAMPLE HARDWARE MART", "29", "AAAEH9999J"), ("SAMPLE LOGISTICS", "27", "AAASL1212K"),
    ("DEMO PAPER MILLS", "33", "AAADP3434L"), ("TEST OFFICE SUPPLIES", "29", "AAATO5656M"),
]
FORMATS = ["INV/24-25/{:04d}", "SI-{:05d}", "{}/{:03d}", "B{:06d}", "2425/{:04d}", "TI{:04d}", "INV{:05d}",
           "GST/{:04d}", "A-{:04d}", "SL/24/{:04d}", "DP{:04d}", "TO/{:04d}"]


def fmt_inv(si: int, n: int) -> str:
    f = FORMATS[si]
    return f.format("INV", n) if f.startswith("{}") else f.format(n)


def money(v: float) -> float:
    return round(v + 1e-9, 2)


def build_invoices(rng: random.Random):
    """Return (books, b2b) as lists of dicts with the designed mismatches."""
    gst = [G.make(s, p) for _, s, p in SUPPLIERS]
    counters = [rng.randint(10, 200) for _ in SUPPLIERS]
    base: list[dict] = []
    for k in range(99):
        si = k % len(SUPPLIERS)
        counters[si] += rng.randint(1, 9)
        name, state, _ = SUPPLIERS[si]
        taxable = float(rng.randrange(4000, 70000, 250))
        rate = rng.choice([5, 12, 18, 18, 18, 28])
        tax = money(taxable * rate / 100)
        d = date(2024, 4, 1) + timedelta(days=rng.randint(0, 364))
        intra = state == "29"
        base.append({
            "si": si, "gstin": gst[si], "name": name, "inv": fmt_inv(si, counters[si]), "date": d,
            "taxable": taxable, "igst": 0.0 if intra else tax, "cgst": money(tax / 2) if intra else 0.0,
            "sgst": money(tax / 2) if intra else 0.0, "cess": 0.0,
        })
    rng.shuffle(base)
    # plan: 9 missing in 2B (suppliers 1,5,7 mostly), 3 amount, 1 gstin, 2 period, rest matched
    plan = ["missing_in_2b"] * 9 + ["amount_mismatch"] * 3 + ["gstin_mismatch"] + ["period_mismatch"] * 2
    plan += ["matched"] * (len(base) - len(plan))
    bad_sup = {1, 2, 4, 6}
    base.sort(key=lambda r: 0 if r["si"] in bad_sup else 1)  # missing ones come from the non-filers first
    books, b2b = [], []
    for rec, kind in zip(base, plan):
        b, g = dict(rec), dict(rec)
        if kind == "missing_in_2b":
            g = None
        elif kind == "amount_mismatch":
            b["taxable"] = money(rec["taxable"] * 1.2)
            for h in ("igst", "cgst", "sgst"):
                b[h] = money(rec[h] * 1.2)
        elif kind == "gstin_mismatch":
            b["gstin"] = G.make(SUPPLIERS[rec["si"]][1], SUPPLIERS[rec["si"]][2], "2")
        elif kind == "period_mismatch":
            b["date"] = g["date"] = date(2025, 4, rng.randint(2, 9))
        books.append(b)
        if g:
            b2b.append(g)
    # a few matched invoices written differently in the books
    for b in books[-30:][::6]:
        b["inv"] = b["inv"].replace("/", "-").lower() if rng.random() < .5 else b["inv"].replace("/", " / ")
    # 2B-only invoices
    for _ in range(3):
        si = rng.choice([0, 2, 8])
        counters[si] += 11
        extra = float(rng.randrange(5000, 40000, 500))
        t = money(extra * .18)
        b2b.append({"si": si, "gstin": gst[si], "name": SUPPLIERS[si][0], "inv": fmt_inv(si, counters[si]),
                    "date": date(2024, 4, 1) + timedelta(days=rng.randint(0, 364)), "taxable": extra,
                    "igst": 0.0, "cgst": money(t / 2), "sgst": money(t / 2), "cess": 0.0})
    rng.shuffle(books)
    books.sort(key=lambda r: r["date"])
    b2b.sort(key=lambda r: (r["gstin"], r["date"]))
    return books, b2b


# two invoices whose ITC was claimed after the 16(4) cut-off (the October 2025 return is the last one in time)
LATE_CLAIMS = {"A-0125": "2025-11", "SI-00166": "2026-01"}


def claim_month(inv: str, d: date) -> str:
    """Return period in which the ITC was claimed: the month after the invoice, unless it was late."""
    if inv in LATE_CLAIMS:
        return LATE_CLAIMS[inv]
    return f"{d.year + (d.month == 12)}-{d.month % 12 + 1:02d}"


def write_register(path: Path, books: list[dict]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Purchase Register"
    ws.append(["Supplier GSTIN", "Supplier Name", "Invoice No", "Invoice Date", "Taxable Value",
               "IGST", "CGST", "SGST", "Cess", "ITC Claimed Period"])
    for b in books:
        ws.append([b["gstin"], b["name"], b["inv"], datetime.combine(b["date"], datetime.min.time()),
                   b["taxable"], b["igst"], b["cgst"], b["sgst"], b["cess"], claim_month(b["inv"], b["date"])])
    for row in ws.iter_rows(min_row=2, min_col=4, max_col=4):
        row[0].number_format = "DD-MM-YYYY"
    for col, w in zip("ABCDEFGHIJ", (18, 30, 18, 13, 14, 11, 11, 11, 8, 15)):
        ws.column_dimensions[col].width = w
    wb.save(path)


def write_2b(path: Path, b2b: list[dict]) -> None:
    sup: dict[str, dict] = {}
    for r in b2b:
        s = sup.setdefault(r["gstin"], {"ctin": r["gstin"], "trdnm": r["name"], "supfildt": "11-05-2025",
                                        "supprd": "042025", "inv": []})
        tax = r["igst"] + r["cgst"] + r["sgst"]
        s["inv"].append({
            "inum": r["inv"], "typ": "R", "dt": r["date"].strftime("%d-%m-%Y"),
            "val": money(r["taxable"] + tax), "pos": TAXPAYER["gstin"][:2],
            "rev": "N", "itcavl": "Y", "rsn": "", "diffprcnt": 1, "srctyp": "GSTR1",
            "items": [{"num": 1, "rt": round(tax / r["taxable"] * 100), "txval": r["taxable"],
                       "igst": r["igst"], "cgst": r["cgst"], "sgst": r["sgst"], "cess": r["cess"]}]})
    doc = {"data": {"gstin": TAXPAYER["gstin"], "rtnprd": "032025", "version": "1.0", "gendt": "14-04-2025",
                    "docdata": {"b2b": list(sup.values())}},
           "note": WATERMARK}
    path.write_text(json.dumps(doc, indent=1))


# ---- PDF notices ----------------------------------------------------------

def watermark_image() -> ImageReader:
    w, h = 1400, 1400
    img = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    font = ImageFont.truetype(str(VERA), 70)
    txt = Image.new("RGBA", (1300, 120), (255, 255, 255, 0))
    ImageDraw.Draw(txt).text((10, 20), WATERMARK, font=font, fill=(200, 40, 40, 115))
    txt = txt.rotate(40, expand=True)
    img.paste(txt, ((w - txt.width) // 2, (h - txt.height) // 2), txt)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    return ImageReader(buf)


def inr(v: float) -> str:
    s = f"{abs(v):,.2f}"
    whole, dec = s.split(".")
    whole = whole.replace(",", "")
    out = whole[-3:]
    whole = whole[:-3]
    while whole:
        out = whole[-2:] + "," + out
        whole = whole[:-2]
    return out + "." + dec


class Page:
    """Tiny text-flow helper over a reportlab canvas."""

    def __init__(self, path: Path, form: str, rule: str, title: str) -> None:
        self.c = canvas.Canvas(str(path), pagesize=A4)
        self.c.setTitle(f"{form} - {WATERMARK}")
        self.wm = watermark_image()
        self.y = 0
        self.form, self.rule, self.title = form, rule, title
        self.new_page()

    def new_page(self) -> None:
        c = self.c
        c.drawImage(self.wm, 0, 140, 595, 595, mask="auto")
        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(colors.HexColor("#b00020"))
        c.drawCentredString(297, 818, WATERMARK)
        c.setFillColor(colors.black)
        self.y = 795

    def head(self) -> None:
        c = self.c
        c.setFont("Helvetica-Bold", 14)
        c.drawCentredString(297, self.y, f"FORM GST {self.form}")
        c.setFont("Helvetica", 10)
        c.drawCentredString(297, self.y - 15, self.rule)
        c.setFont("Helvetica-Bold", 11)
        c.drawCentredString(297, self.y - 33, self.title)
        c.line(50, self.y - 42, 545, self.y - 42)
        self.y -= 62

    def line(self, text: str, bold: bool = False, size: int = 10, indent: int = 0, gap: int = 14) -> None:
        self.c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        self.c.drawString(50 + indent, self.y, text)
        self.y -= gap

    def para(self, text: str, width: int = 98, indent: int = 0) -> None:
        import textwrap
        for ln in textwrap.wrap(text, width):
            self.line(ln, indent=indent)
        self.y -= 4

    def table(self, data: list[list[str]], widths: list[int], bold_last: bool = False) -> None:
        t = Table(data, colWidths=widths)
        style = [("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("FONTSIZE", (0, 0), (-1, -1), 9),
                 ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                 ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee")),
                 ("ALIGN", (1, 1), (-1, -1), "RIGHT")]
        if bold_last:
            style.append(("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"))
        t.setStyle(TableStyle(style))
        _, h = t.wrapOn(self.c, 500, 400)
        t.drawOn(self.c, 50, self.y - h)
        self.y -= h + 14

    def save(self) -> None:
        self.c.showPage()
        self.c.save()


def addressee(p: Page, ref: str, issued: str) -> None:
    p.line(f"Reference No.: {ref}", bold=True)
    p.line(f"Date: {issued}")
    p.y -= 4
    p.line("To,")
    p.line(f"GSTIN: {TAXPAYER['gstin']}", indent=12)
    p.line(f"Name: {TAXPAYER['name']}", indent=12)
    p.line(f"Address: {TAXPAYER['address']}", indent=12)
    p.y -= 6


def sign(p: Page, place: str) -> None:
    p.y -= 14
    p.line("Signature (digitally signed - sample)")
    p.line("Name: Proper Officer, State Tax")
    p.line("Designation: Proper Officer, State Tax")
    p.line(f"Jurisdiction: {place}")
    p.y -= 8
    p.line("This is a computer generated sample notice and does not require a physical signature.", size=8)


def dmy(d: date) -> str:
    return d.strftime("%d-%m-%Y")


def make_asmt10(path: Path, rec: dict, issued: date, due: date) -> None:
    p = Page(path, "ASMT-10", "[See rule 99(1)]", "Notice for intimating discrepancies in the return after scrutiny")
    p.head()
    addressee(p, rec["ref"], dmy(issued))
    p.line("Tax period: FY 2024-25 (01-04-2024 to 31-03-2025)", bold=True)
    p.line("Financial year: 2024-25")
    p.y -= 4
    p.para("Subject: Notice for intimating discrepancies in the return filed for the above period after "
           "scrutiny under section 61 of the Central Goods and Services Tax Act, 2017 and the Karnataka "
           "Goods and Services Tax Act, 2017 read with rule 99 of the rules.")
    p.para("On scrutiny of the returns filed by you for the above tax period, the following discrepancies "
           "have been noticed. Input tax credit claimed in FORM GSTR-3B is more than the input tax credit "
           "available as per FORM GSTR-2B.")
    d = rec["diff"]
    c3, c2 = rec["itc_3b"], rec["itc_2b"]
    rows = [["Particulars (Rs)", "IGST", "CGST", "SGST", "Cess", "Total"],
            ["ITC claimed in GSTR-3B"] + [inr(c3[h]) for h in ("igst", "cgst", "sgst", "cess")] + [inr(c3["total"])],
            ["ITC as per GSTR-2B"] + [inr(c2[h]) for h in ("igst", "cgst", "sgst", "cess")] + [inr(c2["total"])],
            ["Difference"] + [inr(d[h]) for h in ("igst", "cgst", "sgst", "cess")] + [inr(d["total"])]]
    p.table(rows, [150, 70, 70, 70, 55, 80], bold_last=True)
    p.para(f"Total difference in input tax credit: Rs {inr(d['total'])}. Interest under section 50 and "
           "penalty may apply if the difference is not explained or paid.")
    p.para("You are requested to explain the reasons for the discrepancy, with supporting documents, in "
           "FORM GST ASMT-11 within a period of 30 days from the date of service of this notice, or pay "
           "the tax, interest and any other amount payable and inform the proper officer.")
    p.line(f"Last date to reply: {dmy(due)}", bold=True)
    sign(p, "Circle - Sample, State Tax Ward 99")
    p.save()


def make_drc01a(path: Path, rec: dict, issued: date, due: date) -> None:
    p = Page(path, "DRC-01A", "[See rule 142(1A)]",
             "Intimation of tax ascertained as being payable under section 74A(8)")
    p.head()
    addressee(p, rec["ref"], dmy(issued))
    p.line("Tax period: FY 2024-25 (01-04-2024 to 31-03-2025)", bold=True)
    p.y -= 4
    p.para("Subject: Intimation of tax ascertained as being payable under section 74A(8) of the Central Goods "
           "and Services Tax Act, 2017 and the Karnataka Goods and Services Tax Act, 2017.")
    p.para("On examination of your returns for the above period, it is ascertained that the tax mentioned "
           "below is payable by you on account of excess input tax credit claimed in FORM GSTR-3B over the "
           "credit available in FORM GSTR-2B.")
    a = rec["by_head"]
    rows = [["Particulars (Rs)", "Tax", "Interest", "Penalty", "Total"],
            ["IGST", inr(a["igst"]), "0.00", "0.00", inr(a["igst"])],
            ["CGST", inr(a["cgst"]), inr(rec["interest"] / 2), "0.00", inr(a["cgst"] + rec["interest"] / 2)],
            ["SGST", inr(a["sgst"]), inr(rec["interest"] / 2), "0.00", inr(a["sgst"] + rec["interest"] / 2)],
            ["Total", inr(rec["tax"]), inr(rec["interest"]), "0.00", inr(rec["tax"] + rec["interest"])]]
    p.table(rows, [150, 90, 90, 80, 90], bold_last=True)
    p.para(f"Total amount ascertained: Rs {inr(rec['tax'] + rec['interest'])} "
           f"(tax Rs {inr(rec['tax'])} and interest Rs {inr(rec['interest'])}).")
    p.para("You may pay the amount shown above through FORM GST DRC-03 and intimate the proper officer. If "
           "you do not agree with the amount, you may furnish your reply in Part B of this form, with "
           "supporting documents, on or before the date given below. If the amount is paid, "
           "no show cause notice will be issued in respect of the tax paid.")
    p.line(f"Last date to pay or reply in Part B: {dmy(due)}", bold=True)
    sign(p, "Circle - Sample, State Tax Ward 99")
    p.save()


def make_drc01(path: Path, rec: dict, issued: date, due: date) -> None:
    p = Page(path, "DRC-01", "[See rule 142(1)(a)]", "Summary of the show cause notice")
    p.head()
    addressee(p, rec["ref"], dmy(issued))
    p.line("Tax period: FY 2024-25 (01-04-2024 to 31-03-2025)", bold=True)
    p.y -= 4
    p.para("Subject: Show cause notice under section 74A(1) of the Central Goods and Services Tax Act, 2017 "
           "and the Karnataka Goods and Services Tax Act, 2017.")
    p.para("Whereas it appears that you have availed input tax credit in FORM GSTR-3B in excess of the credit "
           "available in FORM GSTR-2B and that the tax, interest and penalty mentioned below are payable by "
           "you. You are hereby required to show cause as to why the said amounts should not be demanded "
           "from you.")
    a = rec["by_head"]
    rows = [["Particulars (Rs)", "Tax", "Interest", "Penalty", "Total"]]
    for h in ("igst", "cgst", "sgst"):
        rows.append([h.upper(), inr(a[h]), inr(rec["interest"] / 3), inr(rec["penalty"] / 3),
                     inr(a[h] + (rec["interest"] + rec["penalty"]) / 3)])
    total = rec["tax"] + rec["interest"] + rec["penalty"]
    rows.append(["Total", inr(rec["tax"]), inr(rec["interest"]), inr(rec["penalty"]), inr(total)])
    p.table(rows, [150, 90, 90, 80, 90], bold_last=True)
    p.para("You may pay the amount you accept through FORM GST DRC-03 and intimate the proper officer. "
           "Otherwise, furnish your reply in FORM GST DRC-06 with supporting documents on or before the date "
           "given below. If you fail to reply, the matter will be decided ex parte on the basis of the "
           "available records.")
    p.line(f"Last date to reply in FORM GST DRC-06: {dmy(due)}", bold=True)
    sign(p, "Circle - Sample, State Tax Ward 99")
    p.save()


def make_drc01c(path: Path, rec: dict, issued: date, due: date) -> None:
    p = Page(path, "DRC-01C", "[See rule 88D(2)]",
             "Intimation of difference in input tax credit availed in GSTR-3B and available in GSTR-2B")
    p.head()
    addressee(p, rec["ref"], dmy(issued))
    p.line("Tax period: FY 2024-25 (01-04-2024 to 31-03-2025)", bold=True)
    p.y -= 4
    p.para("Part A. Subject: Intimation of difference between the input tax credit availed in FORM GSTR-3B "
           "and the input tax credit available in FORM GSTR-2B, under rule 88D of the Central Goods and "
           "Services Tax Rules, 2017.")
    p.para("The input tax credit availed in FORM GSTR-3B for the above period is more than the credit "
           "available in FORM GSTR-2B, as shown below.")
    d = rec["diff"]
    c3, c2 = rec["itc_3b"], rec["itc_2b"]
    rows = [["Particulars (Rs)", "IGST", "CGST", "SGST", "Cess", "Total"],
            ["ITC availed in GSTR-3B"] + [inr(c3[h]) for h in ("igst", "cgst", "sgst", "cess")] + [inr(c3["total"])],
            ["ITC available in GSTR-2B"] + [inr(c2[h]) for h in ("igst", "cgst", "sgst", "cess")] + [inr(c2["total"])],
            ["Difference"] + [inr(d[h]) for h in ("igst", "cgst", "sgst", "cess")] + [inr(d["total"])]]
    p.table(rows, [150, 70, 70, 70, 55, 80], bold_last=True)
    p.para(f"Total difference in input tax credit: Rs {inr(d['total'])}.")
    p.para("You are requested to pay the excess input tax credit with interest under section 50 through "
           "FORM GST DRC-03, or to state your reasons for the difference in Part B of this form, within "
           "seven days of this intimation. If you do neither, the proper officer may proceed to determine "
           "the amount under the Act.")
    p.line(f"Last date to reply in Part B: {dmy(due)}", bold=True)
    sign(p, "Circle - Sample, State Tax Ward 99")
    p.save()


def make_drc01b(path: Path, rec: dict, issued: date, due: date) -> None:
    p = Page(path, "DRC-01B", "[See rule 88C(2)]",
             "Intimation of difference in liability reported in GSTR-1 and GSTR-3B")
    p.head()
    addressee(p, rec["ref"], dmy(issued))
    p.line("Tax period: April 2025 to September 2025", bold=True)
    p.y -= 4
    p.para("Part A. Subject: Intimation of difference between the liability reported in FORM GSTR-1 and "
           "the liability paid in FORM GSTR-3B, under rule 88C of the Central Goods and Services Tax Rules, 2017.")
    p.para("The tax declared in FORM GSTR-1 is more than the tax paid in FORM GSTR-3B for the months "
           f"{rec['months']}, as shown below.")
    o1, o3, d = rec["gstr1"], rec["gstr3b"], rec["diff"]
    rows = [["Particulars (Rs)", "IGST", "CGST", "SGST", "Cess", "Total"],
            ["Tax declared in GSTR-1"] + [inr(o1[h]) for h in ("igst", "cgst", "sgst", "cess")] + [inr(o1["total"])],
            ["Tax paid in GSTR-3B"] + [inr(o3[h]) for h in ("igst", "cgst", "sgst", "cess")] + [inr(o3["total"])],
            ["Difference"] + [inr(d[h]) for h in ("igst", "cgst", "sgst", "cess")] + [inr(d["total"])]]
    p.table(rows, [150, 70, 70, 70, 55, 80], bold_last=True)
    p.para(f"Total difference in tax liability: Rs {inr(d['total'])}.")
    p.para("You are requested to pay the difference with interest through FORM GST DRC-03, or to state your "
           "reasons for the difference in Part B of this form, within seven days of this intimation. If you "
           "do neither, your GSTR-1 for a later period may be blocked and the amount may be recovered.")
    p.line(f"Last date to reply in Part B: {dmy(due)}", bold=True)
    sign(p, "Circle - Sample, State Tax Ward 99")
    p.save()


def make_reg17(path: Path, rec: dict, issued: date, due: date, hearing: date) -> None:
    p = Page(path, "REG-17", "[See rule 22(1)]", "Show cause notice for cancellation of registration")
    p.head()
    addressee(p, rec["ref"], dmy(issued))
    p.line("Tax period: 01-04-2026 to 30-09-2026 (April 2026 to September 2026)", bold=True)
    p.y -= 4
    p.para("Subject: Show cause notice for cancellation of registration under section 29(2) of the Central "
           "Goods and Services Tax Act, 2017 and the Karnataka Goods and Services Tax Act, 2017 read with "
           "rule 22.")
    p.para("Whereas on examination of records it is noticed that you have not filed returns for a continuous "
           "period of six months, as detailed below, which is a ground for cancellation of registration "
           "under section 29(2)(c).")
    rows = [["Return", "Period", "Status"],
            ["FORM GSTR-3B", "April 2026 to September 2026", "Not filed"],
            ["FORM GSTR-1", "April 2026 to September 2026", "Not filed"]]
    p.table(rows, [120, 220, 100])
    p.para("You are hereby directed to show cause in FORM GST REG-18 within seven working days from the date "
           "of service of this notice, as to why your registration should not be cancelled. If you fail to "
           "furnish a reply within the stipulated time, or do not appear for the hearing, the case will be "
           "decided ex parte on the basis of the available records.")
    p.line(f"Last date to reply in FORM GST REG-18: {dmy(due)}", bold=True)
    p.line(f"Date of hearing: {dmy(hearing)}, 11:00 AM, office of the proper officer")
    sign(p, "Circle - Sample, State Tax Ward 99")
    p.save()


def photo_from_pdf(pdf: Path, out: Path, seed: int = 7) -> None:
    import numpy as np
    import pypdfium2 as pdfium
    page = pdfium.PdfDocument(str(pdf))[0]
    img = page.render(scale=2.2).to_pil().convert("RGB")
    rng = np.random.default_rng(seed)
    bg = Image.new("RGB", (img.width + 200, img.height + 200), (92, 84, 76))
    bg.paste(img, (100, 100))
    bg = bg.rotate(-1.8, resample=Image.BICUBIC, fillcolor=(92, 84, 76))
    arr = np.asarray(bg).astype(np.float32)
    yy = np.linspace(0.82, 1.05, arr.shape[0])[:, None, None]  # uneven lighting
    arr = arr * yy + rng.normal(0, 7, arr.shape)
    img2 = Image.fromarray(np.clip(arr, 0, 255).astype("uint8")).filter(ImageFilter.GaussianBlur(0.8))
    img2.thumbnail((1400, 1900))
    img2.save(out, "JPEG", quality=72)


def main() -> None:
    rng = random.Random(2412)
    books, b2b = build_invoices(rng)
    d1 = HERE / "asmt10-itc"
    d2 = HERE / "drc01a-itc"
    d3 = HERE / "reg17-nonfiling"
    d4 = HERE / "drc01-scn"
    for d in (d1, d2, d3, d4):
        d.mkdir(exist_ok=True)
    write_register(d1 / "purchase_register.xlsx", books)
    write_2b(d1 / "gstr2b.json", b2b)

    # the notice difference is the engine's excess ITC on the generated files
    rec = reconcile(parse_register("r.xlsx", (d1 / "purchase_register.xlsx").read_bytes()),
                    parse_gstr2b_json((d1 / "gstr2b.json").read_bytes()))
    cnt = rec["summary"]["counts"]
    assert all(cnt[k] > 0 for k in cnt), cnt
    ex = rec["summary"]["excess_by_head"]
    itc_3b = rec["summary"]["itc_books"]
    itc_2b = {h: money(itc_3b[h] - ex[h]) for h in ("igst", "cgst", "sgst", "cess")}
    itc_2b["total"] = money(sum(itc_2b.values()))
    diff = {**{h: ex[h] for h in ("igst", "cgst", "sgst", "cess")}, "total": ex["total"]}

    issued, due = date(2026, 12, 4), date(2027, 1, 3)
    make_asmt10(d1 / "notice.pdf", {"ref": "ZD2912260004821", "diff": diff, "itc_3b": itc_3b, "itc_2b": itc_2b},
                issued, due)
    photo_from_pdf(d1 / "notice.pdf", d1 / "notice_photo.jpg")

    tax = {"igst": 0.0, "cgst": 59000.0, "sgst": 59000.0}
    make_drc01a(d2 / "notice.pdf", {"ref": "ZD2912260007316", "by_head": tax, "tax": 118000.0,
                                    "interest": 14160.0}, date(2026, 12, 7), date(2026, 12, 22))
    make_reg17(d3 / "notice.pdf", {"ref": "ZA2912260000954"}, date(2026, 12, 8), date(2026, 12, 17),
               date(2026, 12, 24))
    make_drc01(d4 / "notice.pdf", {"ref": "ZD2912260009152", "by_head": {"igst": 40000.0, "cgst": 40000.0,
               "sgst": 40000.0}, "tax": 120000.0, "interest": 15600.0, "penalty": 12000.0},
               date(2026, 12, 9), date(2027, 1, 8))
    print("excess ITC (= notice difference):", diff, rec["summary"]["counts"])
    (HERE / "meta.json").write_text(json.dumps({
        "asmt10-itc": {"notice_amount": diff["total"], "period": ["2024-04-01", "2025-03-31"]}}, indent=1))


def extra() -> None:
    """Add the DRC-01C and DRC-01B samples without touching the existing sample files."""
    import shutil

    from app.outward import compare, parse_summary
    d1, d5, d6, o = HERE / "asmt10-itc", HERE / "drc01c-itc", HERE / "drc01b-outward", HERE / "outward-short"
    d5.mkdir(exist_ok=True)
    d6.mkdir(exist_ok=True)
    for f in ("gstr2b.json", "purchase_register.xlsx"):  # the reconciliation files are the ASMT-10 ones
        shutil.copyfile(d1 / f, d5 / f)
    rec = reconcile(parse_register("r.xlsx", (d1 / "purchase_register.xlsx").read_bytes()),
                    parse_gstr2b_json((d1 / "gstr2b.json").read_bytes()))
    ex, itc_3b = rec["summary"]["excess_by_head"], rec["summary"]["itc_books"]
    itc_2b = {h: money(itc_3b[h] - ex[h]) for h in ("igst", "cgst", "sgst", "cess")}
    itc_2b["total"] = money(sum(itc_2b.values()))
    make_drc01c(d5 / "notice.pdf", {"ref": "ZD2912260010238", "diff": ex, "itc_3b": itc_3b, "itc_2b": itc_2b},
                date(2026, 12, 10), date(2026, 12, 17))

    out = compare(parse_summary("gstr1.csv", (o / "gstr1.csv").read_bytes()),
                  parse_summary("gstr3b.xlsx", (o / "gstr3b.xlsx").read_bytes()))
    short = [r for r in out["rows"] if r["status"] == "short_paid"]

    def tot(key: str) -> dict:
        t = {h: money(sum(r[key][h] for r in short)) for h in ("igst", "cgst", "sgst", "cess")}
        t["total"] = money(sum(t.values()))
        return t

    months = " and ".join(date.fromisoformat(r["period"] + "-01").strftime("%B %Y") for r in short)
    make_drc01b(d6 / "notice.pdf", {"ref": "ZD2912260010491", "months": months, "gstr1": tot("gstr1"),
                                    "gstr3b": tot("gstr3b"), "diff": tot("difference")},
                date(2026, 12, 10), date(2026, 12, 17))
    meta = json.loads((HERE / "meta.json").read_text())
    meta["drc01c-itc"] = meta["asmt10-itc"]
    (HERE / "meta.json").write_text(json.dumps(meta, indent=1))


def fake() -> None:
    """A synthetic fake notice for the 'is this notice real?' check: no DIN or reference number, a GSTIN with a
    wrong check character, payment to a UPI id and bank account, and threats."""
    d = HERE / "fake-notice"
    d.mkdir(exist_ok=True)
    p = Page(d / "notice.pdf", "DRC-01", "[See rule 142(1)(a)]", "Show cause notice for demand of tax")
    p.c.setFillColor(colors.HexColor("#b00020"))
    p.c.setFont("Helvetica-Bold", 9)
    p.c.drawCentredString(297, 806, "SYNTHETIC EXAMPLE OF A FAKE NOTICE - NOT FROM ANY TAX OFFICE")
    p.c.setFillColor(colors.black)
    p.head()
    p.line("Date: 09-12-2026")
    p.y -= 4
    p.line("To,")
    p.line("GSTIN: 29ABCDE1234F1Z0", indent=12)
    p.line(f"Name: {TAXPAYER['name']}", indent=12)
    p.y -= 6
    p.line("Tax period: FY 2024-25 (01-04-2024 to 31-03-2025)", bold=True)
    p.y -= 4
    p.para("Subject: Show cause notice under section 74A(1) for unpaid tax. Tax Rs 85,000.00 is due from you.")
    p.para("You must pay Rs 85,000 within 24 hours by UPI to gst.recovery@okaxis or by bank transfer to account "
           "number 000000000000, IFSC SAMP0000000. Do not use the GST portal. Call this number 00000 00000 now.")
    p.para("If you do not pay, you will be arrested and your bank account will be frozen. "
           "Pay at http://gst-recovery.example.com/pay today.")
    p.line("Last date to pay: 10-12-2026", bold=True)
    p.y -= 8
    p.line("Name: Recovery Officer")
    p.save()


if __name__ == "__main__":
    {"extra": extra, "fake": fake}.get((sys.argv[1:] or [""])[0], main)()
