import io

import pytest
from reportlab.pdfgen import canvas

from app import extract
from app.errors import ApiError


def _blank_pdf() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.rect(50, 50, 200, 100, fill=1)  # a drawing only, no text layer
    c.save()
    return buf.getvalue()


def _scan(pages: int) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for _ in range(pages):
        c.rect(50, 50, 200, 100, fill=1)
        c.showPage()
    c.save()
    return buf.getvalue()


def _ocr(monkeypatch, fn):
    monkeypatch.setattr("app.llm.enabled", lambda: True)
    monkeypatch.setattr("app.llm.complete", fn)


def test_scanned_pdf_reads_the_first_two_pages(monkeypatch):
    seen = []

    def fake(instr, prompt, image=None, **kw):
        if not image:
            return None  # the text extraction step
        seen.append(image[1])
        return f"FORM GST ASMT-10\nGSTIN: x\npage {len(seen)}"

    _ocr(monkeypatch, fake)
    n = extract.extract_from_file("scan.pdf", "application/pdf", _scan(6))
    assert (n.pages_read, n.pages_total) == (2, 6) and seen == ["image/jpeg"] * 2


def test_page_text_is_joined_in_page_order(monkeypatch):
    import threading
    import time

    lock, count = threading.Lock(), []

    def slow_first(instr, prompt, image=None, **kw):
        if not image:
            return None
        with lock:
            i = len(count)
            count.append(i)
        if i == 0:
            time.sleep(0.3)  # the first page finishes last
        return f"PAGE{i}"

    joined = []
    _ocr(monkeypatch, slow_first)
    monkeypatch.setattr(extract, "extract_from_text",
                        lambda text, **k: joined.append(text) or extract.NoticeExtraction())
    extract.extract_from_file("scan.pdf", "application/pdf", _scan(2))
    assert joined[0].split("\n\n") == ["PAGE0", "PAGE1"]


def test_one_failed_page_keeps_the_others(monkeypatch):
    calls = []

    def fake(instr, prompt, image=None, **kw):
        calls.append(1)
        return None if len(calls) == 2 else "FORM GST ASMT-10 scrutiny"

    _ocr(monkeypatch, fake)
    n = extract.extract_from_file("scan.pdf", "application/pdf", _scan(3))
    assert (n.pages_read, n.pages_total) == (1, 3)


def test_a_page_past_the_time_limit_is_left_out(monkeypatch):
    import threading
    import time

    lock, calls, release = threading.Lock(), [], threading.Event()

    def fake(instr, prompt, image=None, **kw):
        if not image:
            return None
        with lock:
            calls.append(1)
            first = len(calls) == 1
        if first:
            release.wait(10)
        return "FORM GST ASMT-10 scrutiny"

    _ocr(monkeypatch, fake)
    monkeypatch.setattr(extract, "OCR_SECONDS", 0.5)
    start = time.monotonic()
    n = extract.extract_from_file("scan.pdf", "application/pdf", _scan(2))
    assert time.monotonic() - start < 5
    release.set()
    assert (n.pages_read, n.pages_total, n.form) == (1, 2, "ASMT-10")


def test_all_pages_failing_is_ocr_unavailable(monkeypatch):
    _ocr(monkeypatch, lambda *a, **k: None)
    with pytest.raises(ApiError) as e:
        extract.extract_from_file("scan.pdf", "application/pdf", _scan(2))
    assert e.value.code == "ocr_unavailable"


def test_scanned_pdf_without_ocr_says_ocr_unavailable(monkeypatch):
    monkeypatch.setattr("app.llm.enabled", lambda: False)
    with pytest.raises(ApiError) as e:
        extract.extract_from_file("scan.pdf", "application/pdf", _blank_pdf())
    assert e.value.code == "ocr_unavailable"


def test_model_text_keeps_head_and_tail():
    t = "A" * 4500 + "M" * 3000 + "Z" * 1500
    out = extract.model_text(t)
    assert out.startswith("A" * 4500) and out.endswith("Z" * 1500) and "M" not in out
    assert extract.model_text("short") == "short"


def test_detect_form_prefers_form_gst_line():
    text = "Reference: reply in DRC-06 within 7 days\nSee also ASMT-10 earlier\nFORM GST DRC-01\nShow cause notice"
    assert extract.detect_form(text) == "DRC-01"
    assert extract.detect_form("Reply under DRC-06 please") == "DRC-06"


def test_tidy_ocr_rejoins_table_rows_and_a_broken_gstin():
    text = ("FORM GST ASMT-10\nReference No.: ZD2912260004821\nDate: 04-12-2026\nGSTIN: 29/ABCDE1234F1ZW\n"
            "Particulars (Rs)\nIGST\nCGST\nSGST\nCess\nTotal\n"
            "ITC claimed in GSTR-3B\n3,18,717.50\n1,44,165.50\n1,44,165.50\n0.00\n6,07,048.50\n"
            "Difference\n25,875.00\n20,065.50\n20,065.50\n0.00\n66,006.00\nLast date to reply: 20-01-2027")
    n = extract.extract_rules(extract.tidy_ocr(text))
    assert n.gstin == "29ABCDE1234F1ZW" and n.amounts.total == 66006 and n.amounts.by_head.igst == 25875


def test_recorded_text_needs_the_same_amount():
    from app.explain import sample_key
    from pathlib import Path
    pdf = (Path(__file__).resolve().parents[1] / "samples/asmt10-itc/notice.pdf").read_bytes()
    n = extract.extract_from_text(extract.pdf_text(pdf), use_model=False)
    assert sample_key(n) == "ASMT-10|ZD2912260004821"
    assert sample_key(n.model_copy(update={"reference_no": "misread"})) == "ASMT-10|ZD2912260004821"
    assert sample_key(n.model_copy(update={"amounts": None})) is None


def test_further_pages_are_read_two_at_a_time(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    client = TestClient(app)
    _ocr(monkeypatch, lambda instr, prompt, image=None, **kw: "Section 74 of the CGST Act" if image else None)
    pdf = _scan(5)

    def ask(start, data=pdf):
        return client.post("/api/notice/extract/pages", data={"start": start}, files={"file": ("s.pdf", data, "application/pdf")})

    first = client.post("/api/notice/extract", files={"file": ("s.pdf", pdf, "application/pdf")}).json()
    assert (first["pages_read"], first["pages_total"]) == (2, 5) and first["raw_text"].count("Section 74") == 2
    two = ask(3).json()
    assert (two["pages_read"], two["pages_total"], two["text"].count("Section 74")) == (2, 5, 2)
    assert ask(5).json()["pages_read"] == 1
    assert ask(6).json()["error"]["code"] == "bad_pdf"
    assert ask(9).status_code == 422
    assert ask(3, b"\xff\xd8\xffx").status_code == 415


def test_the_last_call_stops_at_the_page_limit(monkeypatch):
    _ocr(monkeypatch, lambda *a, **k: "page")
    assert extract.scan_text(_scan(12), 7) == {"text": "page\n\npage", "pages_read": 2, "pages_total": 12}
    assert extract.scan_text(_scan(12), 8)["pages_read"] == 1
