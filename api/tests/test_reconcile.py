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


# ---- files as downloaded from the GST portal ----

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def test_portal_json_envelope_with_summaries():
    rows = parse_gstr2b("GSTR2B_082026.json", (FIXTURES / "portal_2b.json").read_bytes())
    assert [r.inv_no for r in rows] == ["SMP/001", "SMP/INTER/7"]
    assert rows[0].cgst == 2250 and rows[0].taxable == 25000 and rows[0].period == date(2026, 8, 1)
    assert rows[1].igst == 1800 and rows[1].itc_available is False and rows[1].reason == "C"


def _portal_workbook(split_header=True):
    wb = Workbook()
    ws = wb.active
    ws.title = "Read me"
    ws.append(["Goods and Services Tax - GSTR-2B"])
    ws = wb.create_sheet("ITC Available")
    ws.append(["Summary", "Heading", "GSTR-3B table"])
    ws = wb.create_sheet("B2B")
    ws.append(["Goods and Services Tax - GSTR-2B"])
    ws.append(["GSTIN", "27ABCPM9012H1ZR"])
    ws.append(["Taxable inward supplies received from registered persons"])
    ws.append([])
    ws.append(["GSTIN of supplier", "Trade/Legal name", "Invoice details", None, None, None, "Place of supply",
               "Supply Attract Reverse Charge", "Rate(%)", "Taxable Value (₹)", "Tax Amount", None, None, None,
               "GSTR-1/IFF/GSTR-5 Period", "GSTR-1/IFF/GSTR-5 Filing Date", "ITC Availability", "Reason"])
    ws.append([None, None, "Invoice number", "Invoice type", "Invoice Date", "Invoice Value(₹)", None, None, None,
               None, "Integrated Tax(₹)", "Central Tax(₹)", "State/UT Tax(₹)", "Cess(₹)",
               None, None, None, None])
    ws.merge_cells("C5:F5")
    ws.merge_cells("K5:N5")
    ws.append(["27ABCPK1234F1Z5", "SAMPLE TRADERS", "SMP/001", "Regular", "07-08-2026", 50000, "27-Maharashtra",
               "No", 18, 25000, 0, 2250, 2250, 0, "Aug-2026", "09-09-2026", "Yes", None])
    ws.append(["29ABCPL5678G1ZA", "SAMPLE SUPPLIES", "SMP/INTER/7", "Regular", "12-08-2026", 11800, "27-Maharashtra",
               "No", 18, 10000, 1800, 0, 0, 0, "Aug-2026", "10-09-2026", "No", "Return not filed"])
    ws.append(["Total", None, None, None, None, None, None, None, None, 35000, 1800, 2250, 2250, 0])
    ws = wb.create_sheet("B2BA")
    ws.append(["GSTIN of supplier", "Invoice number", "Invoice Date", "Taxable Value", "Integrated Tax", "Central Tax",
               "State/UT Tax"])
    ws.append(["27ABCPK1234F1Z5", "AMENDED/9", "01-08-2026", 1, 0, 9, 9])
    ws = wb.create_sheet("B2B-CDNR")
    ws.append(["GSTIN of supplier", "Note number", "Note Date", "Taxable Value", "Integrated Tax", "Central Tax",
               "State/UT Tax"])
    ws.append(["27ABCPK1234F1Z5", "CN/1", "01-08-2026", 1, 0, 9, 9])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_portal_excel_title_rows_merged_headers_and_other_sheets():
    rows = parse_gstr2b("GSTR2B_27ABCPM9012H1ZR_082026.xlsx", _portal_workbook())
    assert [r.inv_no for r in rows] == ["SMP/001", "SMP/INTER/7", "AMENDED/9", "CN/1"]
    assert [r.kind for r in rows] == ["inv", "inv", "inv", "cn"]
    assert rows[3].cgst == -9  # a credit note reduces ITC
    assert rows[0].gstin == "27ABCPK1234F1Z5" and rows[0].name == "SAMPLE TRADERS"
    assert (rows[0].taxable, rows[0].cgst, rows[0].sgst) == (25000, 2250, 2250)
    assert rows[0].inv_date == date(2026, 8, 7) and rows[0].period == date(2026, 8, 1)
    assert rows[1].igst == 1800 and rows[1].itc_available is False
    assert rows[1].reason == "Return not filed"


def test_portal_json_and_excel_give_same_invoices():
    a = parse_gstr2b("a.json", (FIXTURES / "portal_2b.json").read_bytes())
    b = parse_gstr2b("a.xlsx", _portal_workbook())[:2]  # the B2B sheet; the other sheets are tested apart
    key = lambda r: (r.gstin, r.inv_no, r.inv_date, r.taxable, r.igst, r.cgst, r.sgst, r.itc_available)
    assert [key(x) for x in a] == [key(x) for x in b]


def test_group_header_over_short_subheaders():
    rows = [["Invoice details", None, "Tax Amount", None, None],
            ["Number", "Date", "Integrated Tax", "Central Tax", "State/UT Tax"],
            ["A1", "01-08-2026", 0, 90, 90]]
    from app.parsing import rows_to_invoices
    got = rows_to_invoices(rows)
    assert got[0].inv_no == "A1" and got[0].cgst == 90


def test_one_digit_typo_on_same_date_matches_with_note():
    rec = reconcile([inv("INV/177")], [inv("INV/178")])
    assert [r["status"] for r in rec["rows"]] == ["matched"]
    assert "INV/178" in rec["rows"][0]["note"]
    assert rec["summary"]["excess_itc"] == 0


def test_same_amount_bill_a_month_later_stays_apart():
    rec = reconcile([inv("GST/24-25/0037", d=date(2024, 8, 1))], [inv("GST/24-25/0039", d=date(2024, 9, 1))])
    assert statuses(rec) == {"GST/24-25/0037": "missing_in_2b", "GST/24-25/0039": "missing_in_books"}
    assert rec["summary"]["excess_itc"] == 18000


def test_interest_per_invoice_at_the_section_50_3_rate():
    rec = reconcile([inv("INV-1"), inv("INV-2", d=date(2024, 12, 31), igst=1000.0)], [inv("INV-2", d=date(2024, 12, 31), igst=1000.0)],
                    today=date(2025, 9, 20))
    it = rec["interest"]
    assert it["as_of"] == "2025-09-20" and it["rate"] == 18.0 and "rates" not in it
    assert len(it["lines"]) == 1  # the matched invoice carries no interest
    ln = it["lines"][0]
    assert ln["due_date"] == "2024-09-20" and ln["days"] == 365 and ln["basis"] == "invoice_month"
    assert ln["interest"] == 3240.0 and "interest_24" not in ln
    assert it["totals"] == {"itc_at_risk": 18000.0, "interest": 3240.0}
    assert it["pay_later"]["days"] == 30 and it["pay_later"]["extra"] == 266.3
    assert it["basis"] == "invoice_month" and "invoice month" in it["note"] and "24" not in it["note"]
    assert "only if this ITC was used to pay tax" in it["note"]
    assert it["citation"]["label"].startswith("Section 50") and it["citation"]["url"]


def test_interest_rate_comes_from_the_verified_facts():
    from app import kb
    from app.reconcile import INTEREST_RATE
    assert INTEREST_RATE == kb.fact("50(3)-rate")["value"] == 18


def test_interest_counts_from_the_register_claim_month():
    claimed = inv("C1", d=date(2024, 8, 14), period=date(2024, 10, 1))
    rec = reconcile([claimed], [], today=date(2025, 11, 20))
    ln = rec["interest"]["lines"][0]
    assert ln["due_date"] == "2024-11-20" and ln["basis"] == "claim_period" and ln["days"] == 365
    assert rec["interest"]["basis"] == "claim_period" and "register shows the ITC was claimed" in rec["interest"]["note"]
    mixed = reconcile([claimed, inv("C2")], [], today=date(2025, 11, 20))
    assert mixed["interest"]["basis"] == "mixed"


def test_interest_zero_before_due_date_and_dec_to_jan():
    rec = reconcile([inv("INV-1", d=date(2025, 12, 5))], [], today=date(2026, 1, 10))
    ln = rec["interest"]["lines"][0]
    assert ln["due_date"] == "2026-01-20" and ln["days"] == 0 and ln["interest"] == 0
    assert rec["interest"]["pay_later"]["extra"] > 0  # 10 days past the due date after 30 more days


def test_supplier_risk_levels():
    books = [inv("A1"), inv("A2"), inv("B1", G2), inv("B2", G2), inv("B3", G2), inv("B4", G2), inv("B5", G2)]
    b2b = [inv("B2", G2), inv("B3", G2), inv("B4", G2), inv("B5", G2)]  # A1, A2 and B1 missing
    sup = {s["gstin"]: s for s in reconcile(books, b2b)["suppliers"]}
    assert sup[G1]["risk"] == "high" and sup[G1]["risk_share"] == 1.0 and sup[G1]["invoices_total"] == 2
    assert sup[G2]["risk"] == "medium" and sup[G2]["risk_share"] == 0.2
    low = reconcile([inv(f"C{i}", G2) for i in range(10)], [inv(f"C{i}", G2) for i in range(1, 10)])
    assert low["suppliers"][0]["risk"] == "low"


def test_section_16_4_flag_only_with_claim_period():
    late = inv("L1", d=date(2024, 6, 1), period=date(2025, 12, 1))
    nov = inv("L3", d=date(2024, 6, 3), period=date(2025, 11, 1))  # the November return is filed after 30 Nov
    ok = inv("L2", d=date(2024, 6, 2), period=date(2025, 10, 1))
    rec = reconcile([late, ok, nov], [inv("L1", d=date(2024, 6, 1)), inv("L2", d=date(2024, 6, 2)),
                                      inv("L3", d=date(2024, 6, 3))])
    rows = {r["invoice_no"]: r for r in rec["rows"]}
    assert rows["L1"]["late_claim"] == {"claimed_in": "2025-12", "last_period": "2025-10"}
    assert rows["L3"]["late_claim"] == {"claimed_in": "2025-11", "last_period": "2025-10"}
    assert "late_claim" not in rows["L2"]
    assert rec["summary"]["late_claims"] == {"count": 2, "itc": 36000.0}
    plain = reconcile([inv("P1")], [inv("P1")])
    assert "late_claims" not in plain["summary"] and "late_claim" not in plain["rows"][0]


def test_register_claim_period_column_is_read():
    wb = Workbook()
    ws = wb.active
    ws.append(["Supplier GSTIN", "Invoice No", "Invoice Date", "Taxable Value", "IGST", "ITC Claimed Period"])
    ws.append([G1, "X1", "14-08-2024", 1000, 180, "Dec-2025"])
    ws.append([G1, "X2", "14-08-2024", 1000, 180, "2025-10"])
    buf = io.BytesIO()
    wb.save(buf)
    books = parse_register("r.xlsx", buf.getvalue())
    assert [b.period for b in books] == [date(2025, 12, 1), date(2025, 10, 1)]


def test_sample_register_has_two_late_claims_and_the_same_tie_out():
    d = Path(__file__).resolve().parents[1] / "samples" / "asmt10-itc"
    rec = reconcile(parse_register("r.xlsx", (d / "purchase_register.xlsx").read_bytes()),
                    parse_gstr2b("g.json", (d / "gstr2b.json").read_bytes()), 66006.0,
                    (date(2024, 4, 1), date(2025, 3, 31)))
    late = {r["invoice_no"]: r["late_claim"]["claimed_in"] for r in rec["rows"] if "late_claim" in r}
    assert late == {"A-0125": "2025-11", "SI-00166": "2026-01"}
    assert rec["summary"]["late_claims"]["count"] == 2 and rec["summary"]["explained_amount"] == 66006.0


def _full_2b():
    line = lambda no, igst: {"inum": no, "dt": "05-05-2024", "val": 118, "txval": 100, "igst": igst, "cgst": 0,
                             "sgst": 0, "cess": 0, "itcavl": "Y"}
    return json.dumps({"data": {"rtnprd": "052024", "docdata": {
        "b2b": [{"ctin": G1, "trdnm": "S", "inv": [line("A1", 1000), line("A2", 500)]}],
        "b2ba": [{"ctin": G1, "trdnm": "S", "inv": [{**line("A1", 1200), "oinum": "A1"}]}],
        "cdnr": [{"ctin": G1, "trdnm": "S", "nt": [{"typ": "C", "ntnum": "CN1", "dt": "10-05-2024", "txval": 50,
                                                    "igst": 100, "cgst": 0, "sgst": 0, "cess": 0}]}],
        "isd": [{"ctin": G2, "docs": [{"docnum": "ISD1", "docdt": "11-05-2024", "igst": 40, "cgst": 0, "sgst": 0}]}],
        "impg": [{"portcode": "INBOM4", "boenum": "9911", "boedt": "12-05-2024", "txval": 1000, "iamt": 180}],
    }}}).encode()


def test_gstr2b_credit_note_and_amendment_reconcile_to_right_total():
    g = parse_gstr2b("2b.json", _full_2b())
    assert sorted((i.kind, i.inv_no) for i in g) == [("cn", "CN1"), ("impg", "9911"), ("inv", "A1"),
                                                     ("inv", "A2"), ("isd", "ISD1")]
    assert next(i for i in g if i.inv_no == "A1").igst == 1200  # the amendment replaced the original
    rec = reconcile([inv("A1", igst=1200), inv("A2", igst=500)], g)
    assert rec["summary"]["itc_2b"]["total"] == 1200 + 500 - 100  # credit note reduces ITC
    cn = next(r for r in rec["rows"] if r["invoice_no"] == "CN1")
    assert cn["status"] == "missing_in_books" and cn["doc_type"] == "cn" and cn["gstr2b"]["igst"] == -100
    assert rec["summary"]["counts"]["matched"] == 2


def test_gstr2b_isd_and_impg_listed_not_checked():
    rec = reconcile([inv("A1", igst=1200)], parse_gstr2b("2b.json", _full_2b()))
    nc = {x["section"]: x for x in rec["not_checked"]}
    assert nc["isd"]["doc_no"] == "ISD1" and nc["isd"]["tax"] == 40
    assert nc["impg"]["doc_no"] == "9911" and nc["impg"]["tax"] == 180
    assert all(r["invoice_no"] not in ("ISD1", "9911") for r in rec["rows"])


def test_gstr2b_xlsx_amendment_replaces_original_across_sheets():
    wb = Workbook()
    ws = wb.active
    ws.title = "B2B"
    ws.append(["GSTIN of supplier", "Invoice number", "Invoice Date", "Taxable Value", "Integrated Tax"])
    ws.append([G1, "A1", "05-05-2024", 100, 10])
    ws = wb.create_sheet("B2BA")
    ws.append(["GSTIN of supplier", "Original invoice number", "Invoice number", "Invoice Date", "Taxable Value",
               "Integrated Tax"])
    ws.append([G1, "A1", "A1X", "05-05-2024", 100, 12])
    ws = wb.create_sheet("B2B-CDNR")
    ws.append(["GSTIN of supplier", "Note number", "Note type", "Note Date", "Taxable Value", "Integrated Tax"])
    ws.append([G1, "N1", "Credit note", "06-05-2024", 10, 4])
    buf = io.BytesIO()
    wb.save(buf)
    out = parse_gstr2b("2b.xlsx", buf.getvalue())
    assert [(i.inv_no, i.kind, i.igst) for i in out] == [("A1X", "inv", 12), ("N1", "cn", -4)]


def test_ims_actions_per_line_and_summary():
    books = [inv("M1"), inv("D1", igst=2000.0), inv("BOOKONLY7")]
    g2b = [inv("M1"), inv("D1", igst=1000.0), inv("ZZZ-999"),
           Invoice(G1, "S", "CN9", date(2024, 8, 14), -100.0, -18.0, 0.0, 0.0, 0.0, kind="cn")]
    rec = reconcile(books, g2b)
    act = {r["invoice_no"]: r["ims"]["action"] for r in rec["rows"]}
    assert act == {"M1": "accept", "D1": "pending", "BOOKONLY7": "none", "ZZZ-999": "reject_or_pending",
                   "CN9": "reject_or_pending"}
    assert rec["ims"]["counts"] == {"accept": 1, "pending": 1, "reject_or_pending": 2, "none": 1}
    assert "deemed accepted" in rec["ims"]["line"] and rec["ims"]["citation"]["url"].startswith("https://")
    pend = reconcile([inv("C1", igst=500.0)], [Invoice(G1, "S", "C1", date(2024, 8, 14), -100.0, -18.0, 0.0, 0.0,
                                                          0.0, kind="cn")])
    assert "one tax period" in pend["rows"][0]["ims"]["reason"]


def test_supplier_risk_is_by_rupee_share_not_invoice_count():
    # three small invoices fine, one large one missing: 1 of 4 invoices but most of the rupees
    books = [inv("S1", igst=100.0), inv("S2", igst=100.0), inv("S3", igst=100.0), inv("BIG", igst=90000.0)]
    rec = reconcile(books, [inv("S1", igst=100.0), inv("S2", igst=100.0), inv("S3", igst=100.0)])
    s = rec["suppliers"][0]
    assert s["invoices"] == 1 and s["invoices_total"] == 4
    assert s["risk_share"] > 0.99 and s["risk"] == "high"


def test_wrong_gstin_row_joins_supplier_card_by_pan():
    other = "27AAACX1234B2Z3"  # same PAN, another state
    books = [inv("A1", gstin=G1, igst=500.0), inv("A2", gstin=G1, igst=700.0)]
    rec = reconcile(books, [inv("A1", gstin=other, igst=500.0)])
    assert statuses(rec) == {"A1": "gstin_mismatch", "A2": "missing_in_2b"}
    assert len(rec["suppliers"]) == 1 and rec["suppliers"][0]["invoices"] == 2


def test_supplier_messages_tone_language_and_indian_grouping():
    rec = reconcile([inv("L1", igst=1234567.5)], [])
    m = rec["suppliers"][0]["messages"]
    assert "Rs 12,34,567.50" in m["en"]["polite"]
    assert "Kindly" in m["en"]["polite"] and "within 7 days" in m["en"]["firm"]
    assert "नमस्ते" in m["hi"]["polite"] and "12,34,567.50" in m["hi"]["firm"]
    assert rec["suppliers"][0]["message"] == m["en"]["polite"]


def test_amount_note_uses_indian_grouping():
    rec = reconcile([inv("N1", igst=1234567.5)], [inv("N1", igst=1200000.0)])
    assert "Rs 12,34,567.50 vs Rs 12,00,000" in rec["rows"][0]["note"]


def test_5000_lines_under_three_seconds():
    import time
    books, b2b = [], []
    for i in range(5000):
        g = f"{27 + i % 3:02d}AAAC{chr(65 + i % 26)}{1000 + i % 9000}B1Z2"
        books.append(inv(f"B{i}", gstin=g, d=date(2024, 8, 1 + i % 28), igst=100.0 + i))
        if i % 10:  # one in ten is missing from 2B
            b2b.append(inv(f"B{i}" if i % 7 else f"b-{i}", gstin=g, d=date(2024, 8, 1 + i % 28), igst=100.0 + i))
    t = time.perf_counter()
    rec = reconcile(books, b2b)
    assert time.perf_counter() - t < 3
    assert rec["summary"]["counts"]["missing_in_2b"] >= 400


def test_money_is_exact_to_the_paisa():
    books = [inv(f"P{i}", igst=0.1) for i in range(30)]
    rec = reconcile(books, [])
    assert rec["summary"]["excess_itc"] == 3.0
    assert rec["summary"]["itc_books"]["total"] == 3.0
    assert rec["interest"]["totals"]["itc_at_risk"] == 3.0


def test_rows_carry_a_note_code_for_translation():
    from fastapi.testclient import TestClient
    from app.main import app
    rows = TestClient(app).post("/api/reconcile", json={"sample_id": "asmt10-itc"}).json()["rows"]
    coded = [r for r in rows if r["status"] != "matched"]
    assert coded and all(r["note_code"] and r["note"] for r in coded)
    amount = next(r for r in rows if r["note_code"] == "amount")
    assert set(amount["note_args"]) == {"b", "g"}


def test_late_claim_matched_invoice_is_flagged_and_counted_in_risk_and_interest():
    late = inv("L1", d=date(2024, 6, 1), period=date(2025, 12, 1))
    ok = inv("L2", d=date(2024, 6, 2), period=date(2025, 10, 1))
    rec = reconcile([late, ok], [inv("L1", d=date(2024, 6, 1)), inv("L2", d=date(2024, 6, 2))],
                    today=date(2026, 3, 1))
    rows = {r["invoice_no"]: r for r in rec["rows"]}
    assert rows["L1"]["status"] == "late_claim" and rows["L1"]["itc_at_risk"] == 18000.0
    assert rows["L2"]["status"] == "matched" and rows["L2"]["itc_at_risk"] == 0
    assert rec["summary"]["counts"]["late_claim"] == 1 and rec["summary"]["late_claims"]["itc"] == 18000.0
    assert rec["summary"]["excess_itc"] == 0  # the notice difference is about GSTR-2B only
    it = rec["interest"]
    assert [x["invoice_no"] for x in it["lines"]] == ["L1"]
    assert it["totals"]["itc_at_risk"] == 18000.0 and it["totals"]["interest"] > 0
    assert rec["suppliers"] == []


def test_pay_now_splits_tax_and_interest_per_head_and_matches_the_interest_block():
    books = [inv("P1", d=date(2025, 5, 3)), inv("P2", d=date(2025, 6, 9)), inv("P3", d=date(2025, 7, 1))]
    rec = reconcile(books, [inv("P3", d=date(2025, 7, 1))], today=date(2026, 3, 1))
    pn, it = rec["pay_now"], rec["interest"]
    assert pn["form"] == "DRC-03" and [h["head"] for h in pn["heads"]] == ["igst", "cgst", "sgst", "cess"]
    assert pn["tax"] == it["totals"]["itc_at_risk"] == rec["summary"]["excess_itc"]
    assert pn["interest"] == it["totals"]["interest"] > 0
    assert pn["wait_days"] == 30 and pn["wait_extra"] == it["pay_later"]["extra"]
    assert all(h["total"] == round(h["tax"] + h["interest"], 2) for h in pn["heads"])
    assert pn["total"] == round(pn["tax"] + pn["interest"], 2)
    assert sum(h["tax"] for h in pn["heads"]) == pn["tax"] and sum(h["interest"] for h in pn["heads"]) == pn["interest"]


def test_pay_now_is_zero_when_nothing_is_flagged():
    rec = reconcile([inv("Z1")], [inv("Z1")], today=date(2026, 3, 1))
    assert rec["pay_now"]["total"] == 0 and rec["pay_now"]["wait_extra"] == 0


def test_late_claim_itc_is_in_pay_now_and_row_risk_but_not_in_the_notice_excess():
    late = inv("L1", d=date(2024, 6, 1), period=date(2025, 12, 1))
    miss = inv("M1", d=date(2025, 5, 3))
    rec = reconcile([late, miss], [inv("L1", d=date(2024, 6, 1))], today=date(2026, 3, 1))
    flagged = sum(r["itc_at_risk"] for r in rec["rows"] if r["status"] != "matched")
    assert rec["pay_now"]["tax"] == flagged == rec["summary"]["excess_itc"] + rec["summary"]["late_claims"]["itc"]
