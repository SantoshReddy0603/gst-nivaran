"""Validate extraction JSON. Usage: python validate.py in.jsonl out.jsonl  (rows need 'completion' or 'target')."""
import json
import sys
from datetime import date

from common import FORMS, gstin_ok

SEV = {"scrutiny", "pre_demand", "demand", "cancellation", "compliance"}
KEYS = ["form", "form_title", "severity", "gstin", "legal_name", "reference_no", "issue_date", "reply_due_date",
        "tax_period", "sections", "amounts", "discrepancies", "reply_form"]


def check(t):
    """Return a list of problems (empty = valid)."""
    if not isinstance(t, dict):
        return ["not an object"]
    errs = [k + " missing" for k in KEYS if k not in t]
    if errs:
        return errs
    f = FORMS.get(t["form"])
    if not f:
        return ["unknown form"]
    if t["severity"] not in SEV or t["severity"] != f["severity"]:
        errs.append("severity")
    if t["reply_form"] != f["reply"]:
        errs.append("reply_form")
    if not gstin_ok(t["gstin"]):
        errs.append("gstin")
    if not t["legal_name"] or not t["reference_no"]:
        errs.append("name/ref")
    try:
        i, d = date.fromisoformat(t["issue_date"]), date.fromisoformat(t["reply_due_date"])
        p0, p1 = date.fromisoformat(t["tax_period"]["from"]), date.fromisoformat(t["tax_period"]["to"])
        if not (i <= d and p0 <= p1 and p1 < i):
            errs.append("dates order")
        if not f["days"][0] <= (d - i).days <= f["days"][1] + 15:
            errs.append("reply window")
    except Exception:
        errs.append("dates parse")
    try:
        a = t["amounts"]
        h = a["by_head"]
        if abs(sum(h.values()) - a["tax"]) > 1:
            errs.append("heads sum")
        if abs(a["tax"] + a["interest"] + a["penalty"] - a["total"]) > 1:
            errs.append("total sum")
        if f["demand"] and a["tax"] <= 0:
            errs.append("demand zero")
        if t["discrepancies"] and abs(sum(x["amount"] for x in t["discrepancies"]) - a["tax"]) > 1:
            errs.append("discrepancy sum")
    except Exception:
        errs.append("amounts shape")
    if not isinstance(t["sections"], list) or not t["sections"]:
        errs.append("sections")
    return errs


def main(src, dst):
    ok = bad = 0
    with open(src, encoding="utf-8") as fi, open(dst, "w", encoding="utf-8") as fo:
        for line in fi:
            r = json.loads(line)
            try:
                t = json.loads(r["completion"]) if "completion" in r else r["target"]
            except Exception:
                t = None
            if check(t):
                bad += 1
            else:
                ok += 1
                fo.write(line)
    print("valid", ok, "dropped", bad)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
