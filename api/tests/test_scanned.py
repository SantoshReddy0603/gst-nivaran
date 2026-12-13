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


def test_scanned_pdf_is_rendered_and_sent_to_image_extraction(monkeypatch):
    seen = {}

    def fake(data, mime):
        seen["mime"], seen["head"] = mime, data[:8]
        return "ok"

    monkeypatch.setattr(extract, "extract_from_image", fake)
    assert extract.extract_from_file("scan.pdf", "application/pdf", _blank_pdf()) == "ok"
    assert seen == {"mime": "image/png", "head": b"\x89PNG\r\n\x1a\n"}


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
