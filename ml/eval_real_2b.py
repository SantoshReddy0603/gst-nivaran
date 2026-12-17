"""Parse one GSTR-2B JSON that was downloaded from the GST portal and compare our totals with the file's own summary.

The file is a public sample from another repository and holds real business data, so it is downloaded, not stored here.
Run from ml/ with the api requirements installed: python eval_real_2b.py
"""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "api"))
from app.parsing import parse_gstr2b  # noqa: E402

URL = "https://raw.githubusercontent.com/vkWeb/gstr-reconciliation/HEAD/samples/real-world-data/2b.json"
HEADS = ("igst", "cgst", "sgst", "cess")

raw = urllib.request.urlopen(URL, timeout=30).read()
data = json.loads(raw)["data"]
in_file = sum(len(s["inv"]) for s in data["docdata"]["b2b"])
want = data["itcsumm"]["itcavl"]["nonrevsup"]["b2b"]
rows = parse_gstr2b("2b.json", raw)

print(f"invoices: {len(rows)} read, {in_file} in the file")
for h in HEADS:
    got = round(sum(getattr(r, h) for r in rows), 2)
    print(f"{h}: {got:.2f} read, {want[h]:.2f} in the portal summary, {'same' if got == round(want[h], 2) else 'DIFFERENT'}")
