"""Deterministic generator for the seed/training notices (layout style A). Run: python gen_seed.py [count]"""
import json
import random
import sys
from datetime import date

from common import FORMS, make_record, prompt_for, STATE_NAMES

HI = {"ASMT-10": "प्रपत्र जीएसटी एएसएमटी-10 / नोटिस", "DRC-01A": "प्रपत्र जीएसटी डीआरसी-01ए / सूचना",
      "DRC-01": "प्रपत्र जीएसटी डीआरसी-01 / कारण बताओ नोटिस", "REG-17": "प्रपत्र जीएसटी आरईजी-17 / पंजीकरण रद्द करने हेतु कारण बताओ नोटिस",
      "REG-03": "प्रपत्र जीएसटी आरईजी-03 / स्पष्टीकरण हेतु नोटिस", "GSTR-3A": "प्रपत्र जीएसटी जीएसटीआर-3ए / रिटर्न चूककर्ता को नोटिस",
      "CMP-05": "प्रपत्र जीएसटी सीएमपी-05 / कारण बताओ नोटिस", "RFD-08": "प्रपत्र जीएसटी आरएफडी-08 / रिफंड अस्वीकृति नोटिस"}
OFFICE = ["Office of the Assistant Commissioner, Ward %d", "Office of the Superintendent, Range %d",
          "Office of the Deputy Commissioner of State Tax, Circle %d", "Office of the Proper Officer, Division %d"]


def inr(x, rng):
    """Indian digit grouping, optionally with paise."""
    n = int(round(x))
    s = str(n)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return s + (".00" if rng.random() < 0.6 else "")


def dfmt(iso, rng, style):
    d = date.fromisoformat(iso)
    return [d.strftime("%d/%m/%Y"), d.strftime("%d-%m-%Y"), d.strftime("%d %B %Y"), d.strftime("%d.%m.%Y")][style]


def noise(line, rng, p):
    """Mild OCR damage on prose lines only."""
    if rng.random() > p:
        return line
    out = []
    for ch in line:
        r = rng.random()
        if r < 0.015 and ch.isalpha():
            continue
        if r < 0.03 and ch == "l":
            out.append("1")
        elif r < 0.04 and ch == "O":
            out.append("0")
        elif r < 0.05 and ch == " ":
            out.append("  ")
        else:
            out.append(ch)
    return "".join(out)


def render(t, state, rng, bilingual, layout, dstyle, ocr):
    f = FORMS[t["form"]]
    a = t["amounts"]
    D = lambda k: dfmt(t[k], rng, dstyle)
    tp = t["tax_period"]
    lines = []
    prose = []
    if bilingual:
        lines += ["भारत सरकार / Government of India", HI[t["form"]]]
    lines.append("Form GST %s" % t["form"])
    lines.append("[See %s]" % ", ".join(t["sections"]))
    lines.append(rng.choice(OFFICE) % rng.randint(1, 120) + ", " + STATE_NAMES.get(state, "State %02d" % state))
    ref_lbl = rng.choice(["Reference No.", "Ref. No.", "Notice Ref", "Reference Number"])
    meta = [("GSTIN", t["gstin"]), ("Name", t["legal_name"]), (ref_lbl, t["reference_no"]), ("Date", D("issue_date"))]
    if layout == 0:
        lines += ["%s: %s" % kv for kv in meta]
    elif layout == 1:
        lines += ["%-22s| %s" % kv for kv in meta]
    else:
        lines += ["%s  %s" % kv for kv in meta[:2]] + ["%s  %s" % kv for kv in meta[2:]]
    lines.append("Subject: %s" % t["form_title"])
    if tp["label"] and t["form"] not in ("REG-03",):
        lines.append("Period: %s to %s (%s)" % (dfmt(tp["from"], rng, dstyle), dfmt(tp["to"], rng, dstyle), tp["label"]))
    if t["form"] == "REG-03":
        lines.append("Application received for registration relating to %s" % tp["label"])
    body = {
        "ASMT-10": "On scrutiny of the returns filed by you for the above period, the following discrepancies have been noticed. You are requested to explain the discrepancies or pay the tax and interest, and furnish your reply in FORM GST ASMT-11.",
        "DRC-01A": "Based on information available, tax ascertained as payable is shown below. You may pay the amount voluntarily with interest, or file your objection in Part B of this form.",
        "DRC-01": "This is a show cause notice. You are required to show cause why the tax, interest and penalty below should not be demanded from you. Reply in FORM GST DRC-06.",
        "REG-17": "Your registration is liable to be cancelled for the reasons stated. You are required to show cause why registration should not be cancelled. Reply in FORM GST REG-18 within the time given.",
        "REG-03": "Please furnish the clarification and supporting documents for your application. Reply in FORM GST REG-04.",
        "GSTR-3A": "It is noticed that you have not furnished the return for the period above. You are required to furnish it with tax, interest and late fee, in GSTR-3B.",
        "CMP-05": "You are not eligible for the composition scheme and the option is proposed to be denied. Show cause in FORM GST CMP-06.",
        "RFD-08": "Your refund application is proposed to be rejected, in full or in part. Reply in FORM GST RFD-09 with documents.",
    }[t["form"]]
    prose.append(body)
    lines.append(noise(body, rng, ocr))
    if t["discrepancies"]:
        lines.append("Details of discrepancies:")
        for i, d in enumerate(t["discrepancies"], 1):
            lines.append(noise("%d. %s" % (i, d["description"]), rng, ocr) + "   Rs. %s" % inr(d["amount"], rng))
    if f["demand"]:
        h = a["by_head"]
        if layout == 1:
            lines += ["Head      | IGST | CGST | SGST | Cess", "Tax       | %s | %s | %s | %s" % tuple(inr(h[k], rng) for k in ("igst", "cgst", "sgst", "cess")),
                      "Interest  | %s" % inr(a["interest"], rng), "Penalty   | %s" % inr(a["penalty"], rng), "Total     | %s" % inr(a["total"], rng)]
        else:
            lines += ["Tax - IGST: %s  CGST: %s  SGST: %s  Cess: %s" % tuple(inr(h[k], rng) for k in ("igst", "cgst", "sgst", "cess")),
                      "Total Tax: Rs. %s" % inr(a["tax"], rng), "Interest: Rs. %s" % inr(a["interest"], rng),
                      "Penalty: Rs. %s" % inr(a["penalty"], rng), "Total Amount: Rs. %s" % inr(a["total"], rng)]
    lines.append("Last date for reply: %s" % D("reply_due_date"))
    if bilingual:
        lines.append("उत्तर की अंतिम तिथि / Last date to reply: %s" % D("reply_due_date"))
    lines.append(rng.choice(["Proper Officer", "Superintendent", "Assistant Commissioner"]) + " (digitally signed)")
    return "\n".join(lines)


def build(n, seed=7):
    rng = random.Random(seed)
    forms = list(FORMS)
    rows = []
    for i in range(n):
        form = forms[i % len(forms)]
        t, st = make_record(rng, form)
        text = render(t, st, rng, bilingual=rng.random() < 0.4, layout=rng.randint(0, 2), dstyle=rng.randint(0, 3),
                      ocr=0.5 if rng.random() < 0.5 else 0.0)
        rows.append(dict(id="seed-%03d" % i, text=text, target=t))
    return rows


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 120
    rows = build(n)
    with open("data/seed/seed.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("wrote", len(rows))
