import io
import json
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.main import app
from app.outward import TEMPLATE_CSV, compare, parse_summary

client = TestClient(app)
D = Path(__file__).resolve().parents[1] / "samples" / "outward-short"


def sample_rows():
    return (parse_summary("gstr1.csv", (D / "gstr1.csv").read_bytes()),
            parse_summary("gstr3b.xlsx", (D / "gstr3b.xlsx").read_bytes()))


def test_sample_short_paid_months():
    r = compare(*sample_rows())
    s = r["summary"]
    assert s["months"] == 6 and s["short_paid_months"] == 2
    assert s["short_paid_total"] == 18000 + 18000  # Jul IGST, Sep CGST and SGST 9000 each
    assert s["short_paid_by_head"] == {"igst": 18000, "cgst": 9000, "sgst": 9000, "cess": 0}
    assert s["excess_paid_total"] == 1000  # Aug paid 500 more in CGST and in SGST
    by = {x["period"]: x for x in r["rows"]}
    assert by["2025-07"]["status"] == "short_paid" and by["2025-07"]["difference"]["igst"] == 18000
    assert by["2025-08"]["status"] == "excess_paid" and by["2025-04"]["status"] == "matched"
    assert r["next_steps"] and any("DRC-03" in t for t in r["next_steps"])
    assert r["citations"] and all(c["url"] for c in r["citations"])


def test_all_matched_has_no_demand_steps():
    rows = [{"period": date(2025, 4, 1), "taxable": 1, "igst": 0.0, "cgst": 5.0,
             "sgst": 5.0, "cess": 0.0}]
    r = compare(rows, rows)
    assert r["summary"]["short_paid_total"] == 0 and r["citations"] == []
    assert "DRC-03" not in " ".join(r["next_steps"])


def test_template_csv_parses():
    rows = parse_summary("t.csv", TEMPLATE_CSV.encode())
    assert len(rows) == 2 and rows[1]["igst"] == 36000


def test_json_and_multi_row_months():
    rows = parse_summary("a.json", json.dumps({"rows": [
        {"period": "042025", "igst": 100}, {"period": "Apr-2025", "igst": 50, "cgst": 1}]}).encode())
    r = compare(rows, [])
    assert r["rows"][0]["gstr1"]["igst"] == 150 and r["rows"][0]["status"] == "short_paid"
    assert "missing from the GSTR-3B" in r["rows"][0]["note"]


def test_endpoint_sample_files_json_and_template():
    r = client.post("/api/reconcile/outward", json={"sample_id": "outward-short"})
    assert r.status_code == 200 and r.json()["summary"]["short_paid_total"] == 36000
    r = client.post("/api/reconcile/outward", files=[
        ("gstr1", ("gstr1.csv", (D / "gstr1.csv").read_bytes(), "text/csv")),
        ("gstr3b", ("gstr3b.xlsx", (D / "gstr3b.xlsx").read_bytes(), "application/octet-stream"))])
    assert r.status_code == 200 and r.json()["summary"]["short_paid_months"] == 2
    r = client.post("/api/reconcile/outward", json={"gstr1": [{"period": "2025-04", "igst": 10}],
                                                     "gstr3b": [{"period": "2025-04", "igst": 10}]})
    assert r.json()["summary"]["short_paid_total"] == 0
    r = client.get("/api/reconcile/outward/template")
    assert r.status_code == 200 and r.text.startswith("Period,")


def test_endpoint_errors():
    r = client.post("/api/reconcile/outward", files=[("gstr1", ("a.csv", b"Period,IGST\n2025-04,1\n", "text/csv"))])
    assert r.status_code == 400 and r.json()["error"]["code"] == "missing_file"
    r = client.post("/api/reconcile/outward", files=[("gstr1", ("a.csv", b"x,y\n1,2\n", "text/csv")),
                                                      ("gstr3b", ("b.csv", b"Period,IGST\n2025-04,1\n", "text/csv"))])
    assert r.status_code == 422 and r.json()["error"]["code"] == "bad_columns"
    r = client.post("/api/reconcile/outward", json={})
    assert r.status_code == 400
