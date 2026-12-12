"""Score the reconciliation engine on generated purchase registers with known answers.
Usage (from the repo root): api/.venv/bin/python ml/eval_recon.py [trials]
Each trial builds a register and a GSTR-2B for FY 2024-25 with a known label per invoice (clean copies, reformatted
invoice numbers, paise rounding, missing, short-reported, wrong GSTIN, late return period, ITC not available,
2B-only invoices, and look-alike invoices that must stay apart). The engine is compared with an exact-key lookup baseline. Writes ml/out/recon_eval.json."""
import json
import os
import random
import sys
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "api"))
from app.parsing import Invoice  # noqa: E402
from app.reconcile import HEADS, TOL, reconcile  # noqa: E402

LABELS = ["matched", "missing_in_2b", "amount_mismatch", "gstin_mismatch", "period_mismatch", "missing_in_books"]
# case: (truth label, share of register lines)
CASES = [("clean", "matched", .53), ("lookalike", "missing_in_2b", .01), ("recurring", "missing_in_2b", .01),
         ("clean", "matched", 0), ("reformat", "matched", .10), ("rounding", "matched", .05),
         ("typo", "matched", .03), ("missing", "missing_in_2b", .08), ("not_available", "missing_in_2b", .02),
         ("amount", "amount_mismatch", .07), ("gstin", "gstin_mismatch", .05), ("late", "period_mismatch", .05)]
ALNUM = "ABCDEFGHJKLMNPQRSTUVWXYZ"
FY_START, FY_END = date(2024, 4, 1), date(2025, 3, 31)


def gstin(rng, state):
    pan = "".join(rng.choice(ALNUM) for _ in range(5)) + f"{rng.randint(0, 9999):04d}" + rng.choice(ALNUM)
    return f"{state:02d}{pan}1Z{rng.choice(ALNUM)}"


def inv_no(rng, style, n):
    return [f"INV/{n:03d}", f"SI-{n:05d}", f"2425/{n:04d}", f"TP{n:05d}", f"GST/24-25/{n:04d}"][style]


def reformat(s, rng):
    """Same invoice number as a supplier's GSTR-1 might show it: case, separators, zero padding."""
    i = len(s.rstrip("0123456789"))
    head, num = s[:i], s[i:]
    return rng.choice([s.lower(), s.replace("/", "-"), head + (num.lstrip("0") or "0"), head + "0" + num,
                       s.replace("/", " / ")])


def typo(s, rng, taken):
    """One wrong digit in the running number, never giving another real invoice's number."""
    for _ in range(50):
        pos = [i for i, c in enumerate(s) if c.isdigit()][-rng.randint(1, 2)]
        t = s[:pos] + str((int(s[pos]) + rng.randint(1, 9)) % 10) + s[pos + 1:]
        if t not in taken:
            return t
    return s + "1"


def month1(d):
    return d.replace(day=1)


def trial(seed, lines=120, suppliers=20, extras=5):
    rng = random.Random(seed)
    sup = [(gstin(rng, rng.choice([29, 29, 29, 27, 33])), f"SUPPLIER {i}", rng.randrange(5)) for i in range(suppliers)]
    books, b2b, truth = [], [], {}
    counter = defaultdict(lambda: rng.randint(1, 400))
    weights = [c[2] for c in CASES]
    plan, used = [], defaultdict(set)
    for _ in range(lines):
        g, name, style = rng.choice(sup)
        counter[g] += rng.randint(1, 3)
        plan.append((g, name, inv_no(rng, style, counter[g])))
        used[g].add(plan[-1][2])
    for g, name, no in plan:
        case, label, _ = rng.choices(CASES, weights)[0]
        if case == "late":  # dated late in the year, reported in a return after March
            d = FY_END - timedelta(days=rng.randint(0, 50))
        else:
            d = FY_START + timedelta(days=rng.randint(0, 364))
        taxable = round(rng.uniform(2000, 300000), 2)
        rate = rng.choice([.05, .12, .18, .28])
        if g[:2] == "29":
            igst, cgst = 0.0, round(taxable * rate / 2, 2)
            sgst = cgst
        else:
            igst, cgst, sgst = round(taxable * rate, 2), 0.0, 0.0
        b = Invoice(g, name, no, d, taxable, igst, cgst, sgst, 0.0)
        books.append(b)
        truth[(g, no)] = (label, case, b, None)
        if case == "missing":
            continue
        if case in ("lookalike", "recurring"):
            # missing from 2B, while 2B holds another invoice of the same supplier and amounts, number one digit off,
            # on the same day (lookalike) or a month later (recurring)
            t = typo(no, rng, used[g])
            used[g].add(t)
            d2 = d if case == "lookalike" else d + timedelta(days=30)
            c2 = replace(b, inv_no=t, inv_date=d2, period=month1(d2))
            b2b.append(c2)
            truth[(g, t)] = ("missing_in_books", case + "_2b", None, c2)
            continue
        c = replace(b, period=month1(d))
        if case == "reformat":
            c = replace(c, inv_no=reformat(no, rng))
        elif case == "rounding":
            h = "igst" if igst else "cgst"
            c = replace(c, **{h: round(getattr(b, h) + rng.choice([-1, 1]) * rng.uniform(.01, TOL - .01), 2)})
        elif case == "typo":
            c = replace(c, inv_no=typo(no, rng, used[g]))
        elif case == "not_available":
            c = replace(c, itc_available=False, reason="Rule 37A")
        elif case == "amount":
            f = rng.uniform(.05, .4)
            c = replace(c, taxable=round(taxable * (1 - f), 2), igst=round(igst * (1 - f), 2),
                        cgst=round(cgst * (1 - f), 2), sgst=round(sgst * (1 - f), 2))
        elif case == "gstin":  # same PAN, other registration, or one character keyed wrong
            if rng.random() < .5:
                c = replace(c, gstin=g[:12] + str((int(g[12]) % 9) + 1) + g[13:])
            else:
                i = rng.randint(2, 11)
                c = replace(c, gstin=g[:i] + rng.choice([x for x in ALNUM if x != g[i]]) + g[i + 1:]
                            if g[i].isalpha() else g[:i] + str((int(g[i]) + 1) % 10) + g[i + 1:])
        elif case == "late":
            c = replace(c, period=date(2025, rng.choice([4, 5, 6]), 1))
        truth[(g, no)] = (label, case, b, c)
        b2b.append(c)
    for _ in range(extras):
        g, name, style = rng.choice(sup)
        counter[g] += 1
        no = inv_no(rng, style, counter[g] + 500)
        if no in used[g] or any(x.inv_no == no and x.gstin == g for x in b2b):
            continue
        d = FY_START + timedelta(days=rng.randint(0, 364))
        t = round(rng.uniform(2000, 100000) * .18, 2)
        c = Invoice(g, name, no, d, t / .18, t, 0.0, 0.0, 0.0, period=month1(d))
        b2b.append(c)
        truth[(g, no)] = ("missing_in_books", "extra", None, c)
    rng.shuffle(b2b)
    return books, b2b, truth


def true_risk(label, b, c):
    if label in ("missing_in_2b", "gstin_mismatch", "period_mismatch"):
        return sum(getattr(b, h) for h in HEADS)
    if label == "amount_mismatch":
        return sum(max(getattr(b, h) - getattr(c, h), 0.0) for h in HEADS)
    return 0.0


def baseline(books, b2b):
    """Exact (GSTIN, invoice number) lookup, the way a spreadsheet VLOOKUP does it."""
    idx = {(g.gstin, g.inv_no): g for g in b2b if g.itc_available}
    rows, used = [], set()
    for b in books:
        g = idx.get((b.gstin, b.inv_no))
        if g is None:
            rows.append({"status": "missing_in_2b", "supplier_gstin": b.gstin, "invoice_no": b.inv_no,
                         "itc_at_risk": b.tax_total})
            continue
        used.add(id(g))
        close = all(abs(getattr(b, h) - getattr(g, h)) <= TOL for h in HEADS)
        rows.append({"status": "matched" if close else "amount_mismatch", "supplier_gstin": b.gstin,
                     "invoice_no": b.inv_no,
                     "itc_at_risk": 0.0 if close else sum(max(getattr(b, h) - getattr(g, h), 0) for h in HEADS)})
    rows += [{"status": "missing_in_books", "supplier_gstin": g.gstin, "invoice_no": g.inv_no, "itc_at_risk": 0.0}
             for g in b2b if id(g) not in used and g.itc_available]
    return rows


def score(rows, truth):
    """Per-line outcomes: each truth key gets the label the engine gave it; rows with no truth key are spurious."""
    got, spurious = {}, Counter()
    for r in rows:
        k = (r["supplier_gstin"], r["invoice_no"])
        if k in truth and k not in got:
            got[k] = r["status"]
        else:
            spurious[r["status"]] += 1
    return got, spurious


def run(n):
    res = {}
    for name in ("engine", "baseline"):
        conf = Counter()
        spur = Counter()
        by_case = defaultdict(Counter)
        risk_err, risk_true, exact_trials = 0.0, 0.0, 0
        for seed in range(n):
            books, b2b, truth = trial(seed)
            rows = reconcile(books, b2b)["rows"] if name == "engine" else baseline(books, b2b)
            got, s = score(rows, truth)
            spur.update(s)
            for k, (label, case, b, c) in truth.items():
                pred = got.get(k, "absent")
                conf[(label, pred)] += 1
                by_case[case][pred == label] += 1
            tr = sum(true_risk(lbl, b, c) for lbl, _, b, c in truth.values() if b is not None)
            pr = sum(r["itc_at_risk"] for r in rows)
            risk_err += abs(pr - tr)
            risk_true += tr
            exact_trials += abs(pr - tr) <= 1.0
        per = {}
        for lbl in LABELS:
            tp = conf[(lbl, lbl)]
            fp = sum(v for (t, p), v in conf.items() if p == lbl and t != lbl) + spur[lbl]
            fn = sum(v for (t, p), v in conf.items() if t == lbl and p != lbl)
            prec = tp / (tp + fp) if tp + fp else 0.0
            rec = tp / (tp + fn) if tp + fn else 0.0
            per[lbl] = {"precision": round(prec, 4), "recall": round(rec, 4), "support": tp + fn}
        total = sum(conf.values())
        res[name] = {
            "line_accuracy": round(sum(v for (t, p), v in conf.items() if t == p) / total, 4),
            "per_label": per,
            "per_case_accuracy": {c: round(v[True] / (v[True] + v[False]), 4) for c, v in sorted(by_case.items())},
            "itc_at_risk_error_pct": round(100 * risk_err / risk_true, 2),
            "trials_with_exact_itc_at_risk": f"{exact_trials}/{n}",
            "spurious_rows": dict(spur),
        }
    return {"trials": n, "lines_per_trial": "120 register lines + 5 GSTR-2B-only", "fy": "2024-25", **res}


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    out = run(n)
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    with open(os.path.join(HERE, "out", "recon_eval.json"), "w") as f:
        json.dump(out, f, indent=1)
    for name in ("engine", "baseline"):
        r = out[name]
        print(f"{name:9s} line accuracy {r['line_accuracy']:.3f}  ITC-at-risk error {r['itc_at_risk_error_pct']}%  "
              f"exact ITC trials {r['trials_with_exact_itc_at_risk']}")
        print("          per case:", r["per_case_accuracy"])
