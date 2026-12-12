import io
import json
from datetime import date
from pathlib import Path

import pytest
from openpyxl import Workbook

from app.parsing import (Invoice, parse_gstr2b, parse_gstr2b_json, parse_many_2b, parse_register,
                         to_date, to_float)
from app.reconcile import norm_invoice, reconcile

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
G1, G2 = "27AAACX1234B1Z2", "29AAACY5678C1ZA"


def inv(no, gstin=G1, d=date(2024, 8, 14), igst=18000.0, cgst=0.0, sgst=0.0, name="SUP", period=None):
    return Invoice(gstin, name, no, d, 100000.0, igst, cgst, sgst, 0.0, period)


def statuses(rec):
    return {r["invoice_no"]: r["status"] for r in rec["rows"]}


@pytest.mark.parametrize("a,b", [
    ("INV/24-25/0091", "inv-24-25-91"), (" INV 0091 ", "INV91"), ("A_001", "a/1"),
    ("INV/24-25/0091", "INV / 24 - 25 / 91"), ("000123", "123"),
])
def test_norm_invoice_equal(a, b):
    assert norm_invoice(a) == norm_invoice(b)


def test_norm_invoice_different():
    assert norm_invoice("INV/10") != norm_invoice("INV/100")


def test_matched_within_tolerance():
    rec = reconcile([inv("INV-1")], [inv("inv/001", igst=18000.5)])
    assert rec["rows"][0]["status"] == "matched"
    assert rec["summary"]["excess_itc"] == 0


def test_missing_in_2b():
    rec = reconcile([inv("A1")], [])
    r = rec["rows"][0]
    assert r["status"] == "missing_in_2b" and r["itc_at_risk"] == 18000 and r["gstr2b"] is None
    assert rec["suppliers"][0]["invoices"] == 1
    assert "A1" in rec["suppliers"][0]["message"] and "GSTR-1" in rec["suppliers"][0]["message"]


def test_missing_in_books():
    rec = reconcile([], [inv("B1")])
    r = rec["rows"][0]
    assert r["status"] == "missing_in_books" and r["itc_at_risk"] == 0 and r["books"] is None
    assert rec["summary"]["excess_itc"] == 0


def test_amount_mismatch_risk_is_excess_only():
    rec = reconcile([inv("C1", igst=21600.0)], [inv("C1", igst=18000.0)])
    r = rec["rows"][0]
    assert r["status"] == "amount_mismatch" and r["itc_at_risk"] == 3600


def test_amount_mismatch_books_lower_has_no_risk():
    rec = reconcile([inv("C1", igst=10000.0)], [inv("C1", igst=18000.0)])
    assert rec["rows"][0]["status"] == "amount_mismatch" and rec["rows"][0]["itc_at_risk"] == 0


def test_gstin_mismatch_same_pan():
    wrong = "27AAACX1234B2Z1"
    rec = reconcile([inv("D1", gstin=wrong)], [inv("D1", gstin=G1)])
    assert len(rec["rows"]) == 1
    r = rec["rows"][0]
    assert r["status"] == "gstin_mismatch" and r["gstr2b_gstin"] == G1 and r["itc_at_risk"] == 18000


def test_gstin_mismatch_typo():
    rec = reconcile([inv("D1", gstin="27AAACX1234B1Z3")], [inv("D1", gstin=G1)])
    assert rec["rows"][0]["status"] == "gstin_mismatch"


def test_different_supplier_same_invoice_not_paired():
    rec = reconcile([inv("E1", gstin=G1)], [inv("E1", gstin="07BBBBB9999Z1Z5")])
    assert sorted(r["status"] for r in rec["rows"]) == ["missing_in_2b", "missing_in_books"]


def test_period_mismatch_outside_notice_period():
    d = date(2025, 4, 3)
    rec = reconcile([inv("F1", d=d)], [inv("F1", d=d)], period=(date(2024, 4, 1), date(2025, 3, 31)))
    assert rec["rows"][0]["status"] == "period_mismatch" and rec["rows"][0]["itc_at_risk"] == 18000


def test_period_mismatch_by_return_period():
    rec = reconcile([inv("F1")], [inv("F1", period=date(2025, 4, 1))],
                    period=(date(2024, 4, 1), date(2025, 3, 31)))
    assert rec["rows"][0]["status"] == "period_mismatch"


def test_period_inferred_from_register():
    rec = reconcile([inv("A", d=date(2024, 5, 1)), inv("B", d=date(2024, 6, 1))],
                    [inv("A", d=date(2024, 5, 1)), inv("B", d=date(2024, 6, 1))])
    assert rec["summary"]["period"] == {"from": "2024-04-01", "to": "2025-03-31"}


def test_fuzzy_invoice_fallback():
    rec = reconcile([inv("INV-20240091")], [inv("INV-2024009I")], period=None)
    assert statuses(rec)["INV-20240091"] in ("matched", "amount_mismatch")
    assert len(rec["rows"]) == 1


def test_itc_not_available_in_2b_is_at_risk():
    g = inv("G1")
    g.itc_available, g.reason = False, "POS"
    rec = reconcile([inv("G1")], [g])
    r = rec["rows"][0]
    assert r["status"] == "missing_in_2b" and "not available" in r["note"]


def test_duplicate_invoices_paired_one_to_one():
    rec = reconcile([inv("H1"), inv("H1")], [inv("H1")])
    assert sorted(r["status"] for r in rec["rows"]) == ["matched", "missing_in_2b"]


def test_summary_totals_and_explained():
    books = [inv("1"), inv("2", igst=1000.0), inv("3", igst=500.0)]
    b2b = [inv("1"), inv("2", igst=400.0), inv("9", igst=70.0)]
    rec = reconcile(books, b2b, notice_amount=1100.0)
    s = rec["summary"]
    assert s["books_count"] == 3 and s["gstr2b_count"] == 3
    assert s["itc_books"]["igst"] == 19500 and s["itc_2b"]["igst"] == 18470 and s["itc_books"]["total"] == 19500
    assert s["excess_itc"] == 1100 and s["explained_amount"] == 1100 and s["notice_amount"] == 1100
    assert sum(s["counts"].values()) == len(rec["rows"])
    rec = reconcile(books, b2b, notice_amount=900.0)
    assert rec["summary"]["explained_amount"] == 900


def test_split_heads():
    b = inv("1", igst=0, cgst=900, sgst=900)
    rec = reconcile([b], [])
    assert rec["summary"]["excess_by_head"] == {"igst": 0, "cgst": 900, "sgst": 900, "cess": 0, "total": 1800}


# ---- parsing -------------------------------------------------------------

def _xlsx(rows):
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_register_tally_style_headers_xlsx():
    data = _xlsx([["Company Name"], [], ["Date", "Particulars", "GSTIN/UIN", "Supplier Invoice No.", "Value",
                                      "Integrated Tax", "Central Tax", "State Tax", "Cess"],
                 ["14-08-2024", "SUP", G1, "INV/1", "1,00,000.00", "18,000", None, None, None],
                 ["Total"]])
    out = parse_register("x.xlsx", data)
    assert len(out) == 1 and out[0].gstin == G1 and out[0].taxable == 100000 and out[0].igst == 18000
    assert out[0].inv_date == date(2024, 8, 14)


def test_register_csv_semicolon_and_case():
    csv_text = ("SUPPLIER GSTIN;supplier name;INVOICE  NO;invoice date;taxable value;igst;cgst;sgst\n"
                f"{G2};Acme;INV-7;2024-09-01;1000;0;90;90\n")
    out = parse_register("r.csv", csv_text.encode())
    assert out[0].cgst == 90 and out[0].inv_date == date(2024, 9, 1)


def test_register_bad_columns():
    from app.errors import ApiError
    with pytest.raises(ApiError) as e:
        parse_register("r.csv", b"a,b,c\n1,2,3\n")
    assert e.value.code == "bad_columns"


def test_gstr2b_json_and_multiple_months():
    def doc(prd, no):
        return json.dumps({"data": {"rtnprd": prd, "docdata": {"b2b": [{"ctin": G1, "trdnm": "S", "inv": [
            {"inum": no, "dt": "05-05-2024", "val": 118, "txval": 100, "igst": 18, "cgst": 0, "sgst": 0,
             "cess": 0, "itcavl": "Y"}]}]}}}).encode()
    out = parse_many_2b([("a.json", doc("052024", "1")), ("b.json", doc("062024", "2"))])
    assert [i.inv_no for i in out] == ["1", "2"] and out[1].period == date(2024, 6, 1)


def test_gstr2b_xlsx_portal_style():
    data = _xlsx([["Goods and Services Tax - GSTR-2B"], ["GSTIN of supplier", "Trade/Legal name", "Invoice number",
                  "Invoice type", "Invoice Date", "Invoice Value(Rs)", "Taxable Value (Rs)", "Integrated Tax(Rs)",
                  "Central Tax(Rs)", "State/UT Tax(Rs)", "Cess(Rs)", "GSTR-1/IFF/GSTR-5 Period", "ITC Availability"],
                 [G1, "S", "INV1", "Regular", "14-08-2024", 118000, 100000, 18000, 0, 0, 0, "Aug-2024", "Yes"]])
    out = parse_gstr2b("2b.xlsx", data)
    assert out[0].igst == 18000 and out[0].period == date(2024, 8, 1) and out[0].itc_available


def test_gstr2b_invalid_json():
    from app.errors import ApiError
    with pytest.raises(ApiError):
        parse_gstr2b_json(b"{not json")


def test_helpers():
    assert to_float("(1,234.50)") == -1234.5 and to_float("Rs 10") == 10
    assert to_date(45518) == date(2024, 8, 14) and to_date("14/08/2024") == date(2024, 8, 14)


def test_sample_reconciliation_matches_notice():
    books = parse_register("r.xlsx", (SAMPLES / "asmt10-itc/purchase_register.xlsx").read_bytes())
    b2b = parse_gstr2b("g.json", (SAMPLES / "asmt10-itc/gstr2b.json").read_bytes())
    meta = json.loads((SAMPLES / "meta.json").read_text())["asmt10-itc"]
    rec = reconcile(books, b2b, meta["notice_amount"])
    c = rec["summary"]["counts"]
    assert all(c[k] > 0 for k in c) and 60 <= len(books) <= 140
    assert rec["summary"]["excess_itc"] == meta["notice_amount"] == rec["summary"]["explained_amount"]
