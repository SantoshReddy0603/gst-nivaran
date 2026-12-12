"""Write the outward-short sample: GSTR-1 and GSTR-3B monthly summaries (fake data, watermarked SAMPLE).

Run from the api folder:  python samples/make_outward.py
"""
from pathlib import Path

from openpyxl import Workbook

OUT = Path(__file__).resolve().parent / "outward-short"
MARK = "SAMPLE - FOR DEMONSTRATION ONLY"
HEAD = ["Period", "Taxable value", "IGST", "CGST", "SGST", "Cess"]
GSTR1 = [("2025-04", 800000, 0, 72000, 72000, 0), ("2025-05", 760000, 54000, 41400, 41400, 0),
         ("2025-06", 820000, 0, 73800, 73800, 0), ("2025-07", 910000, 90000, 36900, 36900, 0),
         ("2025-08", 700000, 0, 63000, 63000, 0), ("2025-09", 880000, 25000, 67000, 67000, 0)]
GSTR3B = [("2025-04", 800000, 0, 72000, 72000, 0), ("2025-05", 760000, 54000, 41400, 41400, 0),
          ("2025-06", 820000, 0, 73800, 73800, 0), ("2025-07", 910000, 72000, 36900, 36900, 0),
          ("2025-08", 700000, 0, 63500, 63500, 0), ("2025-09", 880000, 25000, 58000, 58000, 0)]


def csv_text(rows) -> str:
    return "\n".join([MARK, ",".join(HEAD)] + [",".join(str(c) for c in r) for r in rows]) + "\n"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    (OUT / "gstr1.csv").write_text(csv_text(GSTR1))
    wb = Workbook()
    ws = wb.active
    ws.title = "GSTR-3B summary"
    ws.append([MARK])
    ws.append(HEAD)
    for r in GSTR3B:
        ws.append(list(r))
    wb.save(OUT / "gstr3b.xlsx")


if __name__ == "__main__":
    main()
