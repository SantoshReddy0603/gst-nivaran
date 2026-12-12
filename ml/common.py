"""Shared helpers: GSTIN checksum, form table, instruction prompt, name pools."""
import random
import re
from datetime import date, timedelta

CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_RE = re.compile(r"^(0[1-9]|[12][0-9]|3[0-7])[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")

# form -> facts used for targets and for validation
FORMS = {
    "ASMT-10": dict(title="Notice for intimating discrepancies in the return after scrutiny", severity="scrutiny",
                    sections=["Section 61", "Rule 99"], reply="ASMT-11", days=(30, 30), demand=True),
    "DRC-01A": dict(title="Intimation of tax ascertained as being payable under section 73(5)/74(5)", severity="pre_demand",
                    sections=["Section 73(5)", "Rule 142(1A)"], reply="DRC-01A Part B", days=(30, 30), demand=True),
    "DRC-01": dict(title="Summary of the show cause notice", severity="demand",
                   sections=["Section 73", "Rule 142(1)"], reply="DRC-06", days=(30, 30), demand=True),
    "REG-17": dict(title="Show cause notice for cancellation of registration", severity="cancellation",
                   sections=["Section 29", "Rule 22"], reply="REG-18", days=(7, 7), demand=False),
    "REG-03": dict(title="Notice for seeking additional information or clarification on the registration application",
                   severity="compliance", sections=["Rule 9(2)"], reply="REG-04", days=(7, 7), demand=False),
    "GSTR-3A": dict(title="Notice to return defaulter u/s 46 for failure to furnish return", severity="compliance",
                    sections=["Section 46", "Rule 68"], reply="GSTR-3B", days=(15, 15), demand=False),
    "CMP-05": dict(title="Show cause notice for denial of the composition option", severity="compliance",
                   sections=["Section 10", "Rule 6"], reply="CMP-06", days=(15, 15), demand=False),
    "RFD-08": dict(title="Notice for rejection of application for refund", severity="compliance",
                   sections=["Section 54", "Rule 92(3)"], reply="RFD-09", days=(15, 15), demand=False),
}

INSTRUCTION = ("Extract the GST notice below into JSON with keys: form, form_title, severity, gstin, legal_name, "
               "reference_no, issue_date, reply_due_date, tax_period{from,to,label}, sections, "
               "amounts{tax,interest,penalty,total,by_head{igst,cgst,sgst,cess}}, discrepancies[{description,amount}], "
               "reply_form. Dates are YYYY-MM-DD, amounts are numbers, unknown values are null. Output JSON only.")

SURN = ["Mehra", "Iyer", "Naidu", "Patil", "Chopra", "Reddy", "Bansal", "Joshi", "Kulkarni", "Nair", "Gupta", "Shetty",
        "Desai", "Pillai", "Saxena", "Menon", "Thakur", "Agarwal", "Banerjee", "Rao", "Sinha", "Verma", "Kapoor", "Hegde"]
TRADE = ["TRADERS", "ENTERPRISES", "AGENCIES", "HARDWARE", "TEXTILES", "ELECTRICALS", "FOODS", "STATIONERS",
         "MOTORS", "PLASTICS", "GARMENTS", "PACKAGING", "DISTRIBUTORS", "STEEL WORKS", "MEDICALS", "FURNITURE"]
HEADS = ["Tax", "Interest", "Penalty"]
DISC = [
    "ITC claimed in GSTR-3B exceeds ITC available in GSTR-2B",
    "Output tax liability declared in GSTR-1 exceeds tax paid in GSTR-3B",
    "Short payment of tax on reverse charge supplies",
    "ITC availed on invoices not reflected in GSTR-2B",
    "Ineligible ITC claimed under section 17(5)",
    "Excess ITC reclaimed without reversal under Rule 42",
    "Turnover in GSTR-3B is less than turnover as per e-way bills",
    "Mismatch between GSTR-1 outward supplies and GSTR-3B",
    "ITC claimed on supplies from suppliers whose registration was cancelled",
    "Non-payment of interest on delayed payment of tax",
]
STATES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 27, 29, 30, 32, 33, 34, 36, 37]
STATE_NAMES = {27: "Maharashtra", 29: "Karnataka", 33: "Tamil Nadu", 24: "Gujarat", 7: "Delhi", 9: "Uttar Pradesh",
               32: "Kerala", 36: "Telangana", 37: "Andhra Pradesh", 19: "West Bengal", 8: "Rajasthan", 6: "Haryana"}


def gstin_check(s14):
    tot = 0
    for i, ch in enumerate(s14):
        v = CHARS.index(ch) * (1 if i % 2 == 0 else 2)
        tot += v // 36 + v % 36
    return CHARS[(36 - tot % 36) % 36]


def make_gstin(rng, state=None):
    st = state or rng.choice(STATES)
    pan = "".join(rng.choice("ABCDEFGHJKLMNPRSTUVWXY") for _ in range(3)) + rng.choice("PCFHT") \
        + rng.choice("ABCDEFGHJKLMNPRSTUVWXY") + "%04d" % rng.randint(1, 9999) + rng.choice("ABCDEFGHJKLMNPRSTUVWXY")
    body = "%02d%s%d" % (st, pan, rng.randint(1, 9)) + "Z"
    return body + gstin_check(body)


def gstin_ok(g):
    return bool(g) and bool(GSTIN_RE.match(g)) and gstin_check(g[:14]) == g[14]


def make_name(rng):
    return "%s %s" % (rng.choice(SURN).upper(), rng.choice(TRADE))


def fy_of(y):
    return "FY %d-%02d" % (y, (y + 1) % 100)


def period(rng, issue):
    """Return (from, to, label) as ISO strings; period always ends before the issue date."""
    fy = issue.year - 1 if issue.month >= 5 else issue.year - 2
    kind = rng.choice(["fy", "fy", "month", "range"])
    if kind == "fy":
        return date(fy, 4, 1), date(fy + 1, 3, 31), fy_of(fy)
    m = rng.randint(0, 11)
    y = fy + (1 if m >= 9 else 0)
    mo = (m + 3) % 12 + 1
    a = date(y, mo, 1)
    nxt = date(y + (mo == 12), mo % 12 + 1, 1)
    if kind == "month":
        return a, nxt - timedelta(days=1), a.strftime("%b %Y")
    k = rng.randint(1, 5)
    e = a
    for _ in range(k):
        e = date(e.year + (e.month == 12), e.month % 12 + 1, 1)
    last = e - timedelta(days=1)
    return a, last, "%s - %s" % (a.strftime("%b %Y"), last.strftime("%b %Y"))


def split_amount(rng, total, n):
    cuts = sorted(rng.randint(1, total - 1) for _ in range(n - 1)) if n > 1 else []
    parts = [b - a for a, b in zip([0] + cuts, cuts + [total])]
    return [p for p in parts if p > 0] or [total]


def make_record(rng, form, issue=None):
    """Draw one random notice (facts only, no layout) with its target JSON."""
    f = FORMS[form]
    issue = issue or date(2025, 1, 1) + timedelta(days=rng.randint(0, 700))
    state = rng.choice(STATES)
    gstin = make_gstin(rng, state)
    p_from, p_to, label = period(rng, issue)
    due = issue + timedelta(days=f["days"][0])
    amounts = dict(tax=0.0, interest=0.0, penalty=0.0, total=0.0, by_head=dict(igst=0.0, cgst=0.0, sgst=0.0, cess=0.0))
    disc = []
    if f["demand"]:
        tax = rng.choice([rng.randint(8, 400) * 1000 + rng.choice([0, 250, 500, 750]), rng.randint(5000, 900000)])
        if rng.random() < 0.5:
            igst = rng.randint(0, tax // 100) * 100
            rest = tax - igst
            c = rest // 2
            heads = dict(igst=igst, cgst=c, sgst=rest - c, cess=0)
        else:
            heads = dict(igst=tax, cgst=0, sgst=0, cess=0)
        if rng.random() < 0.15:
            cess = min(tax // 20, 9000)
            heads["igst"] -= cess
            heads["cess"] = cess
        if heads["igst"] < 0:
            heads = dict(igst=tax, cgst=0, sgst=0, cess=0)
        interest = 0 if form == "ASMT-10" else int(tax * rng.choice([0.04, 0.08, 0.11, 0.15]))
        penalty = 0
        if form == "DRC-01":
            penalty = rng.choice([0, int(tax * 0.1), 10000, int(tax * 0.25)])
        amounts = dict(tax=float(tax), interest=float(interest), penalty=float(penalty), total=float(tax + interest + penalty),
                       by_head={k: float(v) for k, v in heads.items()})
        for d, a in zip(rng.sample(DISC, min(3, len(DISC))), split_amount(rng, tax, rng.choice([1, 1, 2, 3]))):
            disc.append(dict(description=d, amount=float(a)))
    ref_core = "%s%02d%02d%02d%07d" % (rng.choice(["ZD", "ZA", "ZT", "ZP"]), state, issue.month, issue.year % 100, rng.randint(1, 9999999))
    ref = ref_core if form not in ("GSTR-3A", "CMP-05") else "%s/%02d/%s" % (form.replace("-", ""), state, rng.randint(10000, 99999))
    target = dict(form=form, form_title=f["title"], severity=f["severity"], gstin=gstin, legal_name=make_name(rng),
                  reference_no=ref, issue_date=issue.isoformat(), reply_due_date=due.isoformat(),
                  tax_period=dict(**{"from": p_from.isoformat(), "to": p_to.isoformat(), "label": label}),
                  sections=list(f["sections"]), amounts=amounts, discrepancies=disc, reply_form=f["reply"])
    return target, state


def prompt_for(text):
    return INSTRUCTION + "\n\nNOTICE:\n" + text
