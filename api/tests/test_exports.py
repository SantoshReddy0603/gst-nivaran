"""Accounting exports and the full GSTR-2B portal workbook. Headers follow the real layouts; every row is made up."""
import io
from datetime import date

import pytest
from openpyxl import Workbook

from app.parsing import parse_gstr2b, parse_register, period_of
from app.reconcile import reconcile

MH, KA, DL = "27AAACX1234B1Z2", "29AAACX1234B1ZY", "07BBBCY5678D1Z3"


def book(sheets: dict[str, list[list]]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title)
        for r in rows:
            ws.append(r)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


TALLY = ["Date", "Particulars", "Voucher Type", "Voucher No.", "Supplier Invoice No.", "Supplier Invoice Date", "GSTIN/UIN",
         "Gross Total", "Purchase IGST 18%", "Input IGST 18%", "Purchase Local CGST SGST", "Input CGST 9% Local",
         "Input SGST 9% Local", "Input CGST 2.5%", "Input SGST 2.5%", "Round Off"]


def test_tally_columnar_register_uses_the_tax_ledgers():
    rows = parse_register("tally.xlsx", book({"Purchase Register": [
        ["Demo Traders"], ["Purchase Register"], ["1-Apr-25 to 30-Apr-25"], TALLY,
        ["10-04-2025", "Alpha Supply", "Purchase", "101", "AS/7", "04-04-2025", MH, 19824, 16800, 3024, None, None, None, None, None, None],
        ["12-04-2025", "Beta Stores", "Purchase", "102", "B-9", "11-04-2025", KA, 22300, None, None, 20000, 900, 900, 250, 250, None],
        ["Grand Total", None, None, None, None, None, None, 42124, 16800, 3024, 20000, 900, 900, 250, 250, None]]}))
    a, b = rows
    assert (a.inv_no, a.inv_date, a.igst, a.taxable) == ("AS/7", date(2025, 4, 4), 3024, 16800)
    assert (b.igst, b.cgst, b.sgst, b.taxable) == (0, 1150, 1150, 20000)


def test_tally_gst_voucher_register():
    rows = parse_register("t.csv", (
        "Date,Particulars,GSTIN/UIN,Vch Type,Vch No.,Taxable Amount,Integrated Tax Amount,Central Tax Amount,"
        "State Tax Amount,Cess Amount,Total Tax Amount,Invoice Amount\n"
        f"05-06-2025,Alpha Supply,{MH},Purchase,55,1000,0,90,90,0,180,1180\n").encode())
    assert (rows[0].inv_no, rows[0].taxable, rows[0].cgst, rows[0].sgst, rows[0].igst) == ("55", 1000, 90, 90, 0)


def test_busy_register():
    rows = parse_register("busy.csv", (
        "Date,Vch/Bill No,Particulars,GSTIN,Taxable Amt,IGST Amt,CGST Amt,SGST Amt,Cess Amt,Total Amount\n"
        f"05-06-2025,BL-3,Alpha Supply,{MH},1000,180,0,0,0,1180\n").encode())
    assert (rows[0].gstin, rows[0].inv_no, rows[0].name, rows[0].taxable, rows[0].igst) == (MH, "BL-3", "Alpha Supply", 1000, 180)


def test_zoho_bills_join_item_rows_and_skip_rates():
    rows = parse_register("Bill.csv", (
        "Bill Date,Bill Number,Vendor Name,GST Identification Number (GSTIN),Item Name,Item Total,SubTotal,Total,"
        "CGST Rate %,SGST Rate %,IGST Rate %,CGST,SGST,IGST\n"
        f"2025-06-05,Z-1,Alpha Supply,{MH},Pens,100,300,354,9,9,0,9,9,0\n"
        f"2025-06-05,Z-1,Alpha Supply,{MH},Paper,200,300,354,9,9,0,18,18,0\n"
        f"2025-06-06,Z-2,Alpha Supply,{MH},Ink,50,50,59,0,0,18,0,0,9\n").encode())
    assert [(r.inv_no, r.taxable, r.cgst, r.sgst, r.igst) for r in rows] == [("Z-1", 300, 27, 27, 0), ("Z-2", 50, 0, 0, 9)]


def test_repeated_invoice_without_items_stays_a_duplicate():
    line = f"2025-06-05,D-1,{MH},100,18,0,0\n"
    rows = parse_register("r.csv", ("Invoice Date,Invoice No,GSTIN,Taxable Value,IGST,CGST,SGST\n" + line * 2).encode())
    assert len(rows) == 2


def test_total_tax_column_counts_only_without_its_parts():
    head = "Invoice Date,Invoice No,GSTIN,Taxable Value,"
    one = parse_register("r.csv", (head + f"Total IGST\n2025-06-05,T-1,{MH},100,18\n").encode())
    two = parse_register("r.csv", (head + f"Total IGST,Input IGST 5%,Input IGST 18%\n2025-06-05,T-1,{MH},200,23,5,18\n").encode())
    assert one[0].igst == 18 and two[0].igst == 23


@pytest.mark.parametrize("text", ["May'25", "May\u201925", "May-25", "052025", "2025-05"])
def test_period_formats(text):
    assert period_of(text) == date(2025, 5, 1)


TAIL = ["GSTR-1/IFF/GSTR-5 Period", "GSTR-1/IFF/GSTR-5 Filing Date", "ITC Availability", "Reason",
        "Applicable % of Tax Rate", "Source", "IRN", "IRN Date"]
TAX = ["Taxable Value (₹)", "Integrated Tax(₹)", "Central Tax(₹)", "State/UT Tax(₹)", "Cess(₹)"]
TITLE = [["Goods and Services Tax  - GSTR-2B"], [], ["Taxable inward supplies received from registered persons"], []]


def portal() -> bytes:
    who = ["GSTIN of supplier", "Trade/Legal name"]
    b2b = TITLE + [who + ["Invoice Details", None, None, None, "Place of supply", "Supply Attract Reverse Charge",
                          "Taxable Value (₹)", "Tax Amount", None, None, None] + TAIL,
                   [None, None, "Invoice number", "Invoice type", "Invoice Date", "Invoice Value(₹)", None, None, None] + TAX[1:]]
    note = TITLE + [who + ["Credit note/Debit note details", None, None, None, None, "Place of supply",
                           "Supply Attract Reverse Charge", "Taxable Value (₹)", "Tax Amount", None, None, None] + TAIL,
                    [None, None, "Note number", "Note type", "Note Supply type", "Note date", "Note Value (₹)", None, None, None] + TAX[1:]]
    eco = TITLE + [["GSTIN of ECO", "Trade/Legal name", "Document Details", None, None, None, "Place of supply",
                    "Taxable Value (₹)", "Tax Amount", None, None, None] + TAIL,
                   [None, None, "Document number", "Document type", "Document date", "Document Value(₹)", None, None] + TAX[1:]]
    end = ["May'25", "11/06/2025", "Yes", None, None, "E-Invoice", None, None]
    row = [MH, "Alpha Supply", "A-1", "Regular", "05/05/2025", 1180, "Maharashtra", "No", 1000, 180, 0, 0, 0] + end
    return book({
        "Read me": [["Goods and Services Tax  - GSTR-2B"]],
        "ITC Available": [["FORM SUMMARY"]],
        "B2B": b2b + [row, [KA, "Beta", "B-1", "Regular", "06/05/2025", 2360, "Karnataka", "No", 2000, 0, 180, 180, 0] + end],
        "B2B-CDNR": note + [[MH, "Alpha Supply", "CN-1", "Credit Note", "Regular", "20/05/2025", 118, "Maharashtra", "No", 100, 18, 0, 0, 0] + end],
        "ECO": eco + [[DL, "Ride App", "E-1", "Regular", "07/05/2025", 105, "Delhi", 100, 5, 0, 0, 0] + end],
        "B2B(Rejected)": b2b + [[MH, "Alpha Supply", "REJ-1"] + row[3:]],
        "B2B (ITC Reversal)": b2b + [[MH, "Alpha Supply", "REV-1"] + row[3:]]})


def test_full_portal_workbook():
    rows = {r.inv_no: r for r in parse_gstr2b("2b.xlsx", portal())}
    assert set(rows) == {"A-1", "B-1", "CN-1", "E-1"}
    assert all(r.period == date(2025, 5, 1) and r.itc_available for r in rows.values())
    assert rows["A-1"].inv_date == date(2025, 5, 5) and rows["A-1"].igst == 180 and rows["A-1"].taxable == 1000
    assert (rows["B-1"].cgst, rows["B-1"].sgst) == (180, 180)
    assert rows["CN-1"].igst == -18 and rows["CN-1"].inv_date == date(2025, 5, 20)
    assert (rows["E-1"].gstin, rows["E-1"].igst) == (DL, 5)


def test_same_invoice_number_from_two_states_stays_apart():
    head = "Invoice Date,Invoice No,GSTIN,Taxable Value,IGST,CGST,SGST\n"
    a, b, c = (f"2025-05-05,INV-1,{MH},1000,180,0,0\n", f"2025-05-05,INV-1,{KA},1000,0,90,90\n", f"2025-05-05,INV-1,{DL},500,90,0,0\n")
    out = reconcile(parse_register("r.csv", (head + a + b + c).encode()), parse_register("g.csv", (head + a + b).encode()))
    status = {r["supplier_gstin"]: r["status"] for r in out["rows"]}
    assert status[MH] == status[KA] == "matched" and status[DL] != "matched"
    assert out["summary"]["excess_itc"] == 90


def test_branch_gstin_of_the_same_supplier_is_flagged():
    head = "Invoice Date,Invoice No,GSTIN,Taxable Value,IGST,CGST,SGST\n"
    out = reconcile(parse_register("r.csv", (head + f"2025-05-05,INV-88,{MH},1000,180,0,0\n").encode()),
                    parse_register("g.csv", (head + f"2025-05-05,INV-88,{KA},1000,180,0,0\n").encode()))
    assert [r["status"] for r in out["rows"]] == ["gstin_mismatch"]
