from pathlib import Path

from fastapi.testclient import TestClient

from app import authentic, gstin
from app.extract import extract_from_text, pdf_text
from app.main import app

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
client = TestClient(app)
GOOD = gstin.make("29", "ABCDE1234F")


def notice(body, gst=GOOD):
    return extract_from_text(
        f"FORM GST DRC-01\nShow cause notice under section 74A\nGSTIN: {gst}\nReference No.: ZD2912260009152\n"
        f"Date: 09-12-2026\nFinancial Year: 2024-25\n{body}\n", use_model=False)


def level(n, cid):
    return next(c["level"] for c in n.authenticity["checks"] if c["id"] == cid)


def test_clean_notice_is_green():
    n = notice("Pay through FORM GST PMT-06 challan on the portal.")
    assert n.authenticity["level"] == "green" and n.authenticity["portal_path"].startswith("Services")


def test_fake_sample_is_red_with_highlighted_words():
    n = extract_from_text(pdf_text((SAMPLES / "fake-notice/notice.pdf").read_bytes()), use_model=False)
    a = n.authenticity
    assert a["level"] == "red"
    assert level(n, "gstin_valid") == "red" and level(n, "payment") == "red" and level(n, "threats") == "red"
    assert level(n, "din_rfn") == "amber"
    words = {e["word"].lower() for c in a["checks"] for e in c["evidence"]}
    assert {"upi", "arrested", "24 hours"} <= words


def test_bad_checksum_gstin_is_red():
    assert level(notice("x", gst=GOOD[:14] + ("0" if GOOD[14] != "0" else "1")), "gstin_valid") == "red"


def test_payment_route_and_link():
    assert level(notice("Pay to account number 1234567890"), "payment") == "red"
    assert level(notice("Pay to gst.pay@okicici"), "payment") == "red"
    assert level(notice("Details at https://www.gst.gov.in/help"), "payment") == "green"
    assert level(notice("Details at https://pay-gst.example.com/x"), "payment") == "amber"
    assert level(notice("Write to officer@gov.in"), "payment") == "green"


def test_din_or_reference_number():
    n = extract_from_text("FORM GST DRC-01\nShow cause notice\nGSTIN: " + GOOD + "\n", use_model=False)
    assert level(n, "din_rfn") == "amber"
    n = extract_from_text("FORM GST DRC-01\nShow cause notice\nDIN: 20241259XX000000ABCD\nGSTIN: " + GOOD,
                          use_model=False)
    assert level(n, "din_rfn") == "green"


def test_form_code_must_match_content():
    n = extract_from_text("FORM GST REG-17\nGSTIN: " + GOOD + "\nPlease send the parcel by Friday.\n",
                          use_model=False)
    assert level(n, "form_content") == "amber"


def test_saved_gstin_match():
    n = notice("x")
    other = gstin.make("27", "ZZZZZ9999Z")
    assert level_of(authentic.with_profile(n.authenticity, n.gstin, GOOD), "gstin_mine") == "green"
    a = authentic.with_profile(n.authenticity, n.gstin, other)
    assert level_of(a, "gstin_mine") == "amber" and a["level"] == "amber"


def level_of(a, cid):
    return next(c["level"] for c in a["checks"] if c["id"] == cid)


def test_extract_endpoint_gets_saved_gstin_and_reply_is_blocked_until_confirmed():
    r = client.post("/api/notice/extract", json={"sample_id": "fake-notice", "my_gstin": GOOD})
    n = r.json()
    assert n["authenticity"]["level"] == "red"
    body = {"notice": n, "lang": "en", "confirmations": []}
    blocked = client.post("/api/reply/draft", json=body)
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "notice_unverified"
    body["confirmations"] = ["verified_on_portal"]
    assert client.post("/api/reply/draft", json=body).status_code == 200
    mine = client.post("/api/notice/extract", json={"sample_id": "drc01-scn", "my_gstin": "27ZZZZZ9999Z1Z5"}).json()
    assert any(c["id"] == "gstin_mine" for c in mine["authenticity"]["checks"])


def test_fake_notice_snippets_are_whole_words_and_not_repeated():
    n = extract_from_text(pdf_text((SAMPLES / "fake-notice" / "notice.pdf").read_bytes()), use_model=False)
    text = " ".join(pdf_text((SAMPLES / "fake-notice" / "notice.pdf").read_bytes()).split())
    for c in n.authenticity["checks"]:
        ctx = [e["context"] for e in c["evidence"] if e["context"]]
        assert len(ctx) == len(set(ctx))
        for s in ctx:
            i = text.index(s)
            assert i == 0 or text[i - 1] == " "
            assert i + len(s) == len(text) or text[i + len(s)] == " "


def test_links_must_have_an_official_host():
    for ok in ("https://services.gst.gov.in/x", "www.cbic-gst.gov.in", "See https://www.gst.gov.in/help.",
               "https://gst.gov.in:443/a)", "https://gst.gov.in./x"):
        assert level(notice("Details at " + ok), "payment") == "green", ok
    for bad in ("https://evil.com/x.gov.in", "https://gst.gov.in.evil.com/pay", "https://services.gst.gov.in@evil.com/",
                "https://evilgov.in/x", "www.evil.com/gst.gov.in", "https://evil.com\\.gov.in/x"):
        assert level(notice("Details at " + bad), "payment") == "amber", bad


def test_din_needs_twenty_letters_and_digits():
    def din(code):
        return extract_from_text("FORM GST DRC-01\nShow cause notice\nDIN: " + code + "\nGSTIN: " + GOOD,
                                 use_model=False)
    assert level(din("20241259XX000000ABCD"), "din_rfn") == "green"
    for code in ("ABCDEFGHIJKL", "ABCDEFGHIJKLMNOPQRST", "12345678901234567890", "2024125900"):
        assert level(din(code), "din_rfn") == "amber", code


def test_din_date_part_is_checked_against_the_notice_date():
    def din_date(code):
        return next((c["level"] for c in notice(f"DIN: {code}").authenticity["checks"] if c["id"] == "din_date"), None)

    assert din_date("20261264WW0000222C86") == "green"
    assert din_date("CBIC-20261164WW0000222C86") == "green"
    assert din_date("20270164WW0000222C86") == "amber"  # a month after the notice
    assert din_date("20261364WW0000222C86") == "amber"  # no such month
    assert din_date("20180564WW0000222C86") == "amber"  # before DINs existed
    assert din_date("ZXQW1264WW0000222C86") == "amber"
    assert din_date("12345") is None  # malformed codes are already flagged by din_rfn
    assert notice("DIN: 20270164WW0000222C86").authenticity["level"] == "amber"  # never red on its own
