"""Frozen test set: a different generator (own seed, wording, layouts, date and amount formats).
Never used for training. Run: python gen_test.py"""
import json
import random
from datetime import date

from common import FORMS, make_record, STATE_NAMES

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def lakh(x):
    n = int(round(x))
    s = str(n)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        g = []
        while len(head) > 2:
            g.insert(0, head[-2:])
            head = head[:-2]
        if head:
            g.insert(0, head)
        s = ",".join(g) + "," + tail
    return s


def dt(iso, rng):
    d = date.fromisoformat(iso)
    sty = rng.randint(0, 2)
    if sty == 0:
        sfx = "th" if 4 <= d.day % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(d.day % 10, "th")
        return "%d%s %s, %d" % (d.day, sfx, MONTHS[d.month - 1], d.year)
    if sty == 1:
        return d.strftime("%d-%b-%Y")
    return d.strftime("%d/%m/%y")


def render(t, state, rng):
    a, h = t["amounts"], t["amounts"]["by_head"]
    tp = t["tax_period"]
    hindi = rng.random() < 0.3
    out = []
    if hindi:
        out.append("कर एवं सीमा शुल्क विभाग | Dept. of Tax - " + STATE_NAMES.get(state, "State %02d" % state))
    out += ["", "NOTICE UNDER GST LAW   (Form %s)" % t["form"].replace("-", " "), "-" * 40,
            "To,", t["legal_name"], "Registration No. (GSTIN) %s" % t["gstin"], "",
            "Our ref  >> %s dated %s" % (t["reference_no"], dt(t["issue_date"], rng)), "",
            "Re: " + t["form_title"] + " - Tax Period %s" % tp["label"],
            "(covering %s until %s)" % (dt(tp["from"], rng), dt(tp["to"], rng)), ""]
    intro = rng.choice(["Dear Taxpayer,", "Sir/Madam,", "Madam / Sir,"])
    out.append(intro)
    out.append("Under the provisions of %s of the CGST/SGST Act, this notice is issued to you." % " read with ".join(t["sections"]))
    if t["discrepancies"]:
        out.append("The points requiring your explanation are:")
        for i, d in enumerate(t["discrepancies"]):
            out.append("  (%s) %s - amount involved Rs.%s/-" % ("abc"[i], d["description"].lower().capitalize(), lakh(d["amount"])))
    if FORMS[t["form"]]["demand"]:
        out += ["", "Demand summary (in Rs.):", "  Central Tax %s | State Tax %s | Integrated Tax %s | Cess %s" % (
            lakh(h["cgst"]), lakh(h["sgst"]), lakh(h["igst"]), lakh(h["cess"])),
            "  Tax %s, Interest %s, Penalty %s" % (lakh(a["tax"]), lakh(a["interest"]), lakh(a["penalty"])),
            "  GRAND TOTAL: Rs.%s/-" % lakh(a["total"])]
    out += ["", "You must respond in Form %s on or before %s." % (t["reply_form"].replace("-", " "), dt(t["reply_due_date"], rng)),
            "Failure to reply may lead to action ex parte.", "", "Issued by: Proper Officer, GST"]
    text = "\n".join(out)
    if rng.random() < 0.5:  # OCR damage on every line, labels included
        text = "".join(c if rng.random() > 0.02 or not c.isalpha() else rng.choice("lI|") for c in text)
    return text


if __name__ == "__main__":
    rng = random.Random(20261213)
    forms = list(FORMS)
    rows = []
    for i in range(60):
        t, st = make_record(rng, forms[i % len(forms)])
        rows.append(dict(id="test-%03d" % i, text=render(t, st, rng), target=t))
    with open("data/test/test.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("wrote", len(rows))
