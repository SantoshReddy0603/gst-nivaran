"""Readers for GSTR-2B (JSON/xlsx) and purchase registers (xlsx/csv)."""
from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Optional

from openpyxl import load_workbook

from .errors import ApiError


@dataclass
class Invoice:
    gstin: str
    name: str
    inv_no: str
    inv_date: Optional[date]
    taxable: float
    igst: float
    cgst: float
    sgst: float
    cess: float
    period: Optional[date] = None  # return period (first of month), 2B only
    itc_available: bool = True
    reason: str = ""
    kind: str = "inv"  # inv, cn (credit note), dn (debit note); isd and impg lines are listed, not checked
    orig_no: str = ""  # number of the document an amendment replaces

    @property
    def tax_total(self) -> float:
        return round(self.igst + self.cgst + self.sgst + self.cess, 2)


def to_float(v: Any) -> float:
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "")
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("() ")
    try:
        x = float(s)
    except ValueError:
        return 0.0
    return -x if neg else x


_DATE_FORMATS = ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%b-%Y", "%d-%b-%y", "%d/%m/%y",
                 "%d-%m-%y", "%d.%m.%Y", "%Y/%m/%d", "%d %b %Y", "%d-%B-%Y")


def to_date(v: Any) -> Optional[date]:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and 20000 < v < 80000:  # excel serial
        return (datetime(1899, 12, 30) + timedelta(days=float(v))).date()
    s = str(v).strip()
    for f in _DATE_FORMATS:
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def period_of(v: Any) -> Optional[date]:
    """Return period such as '042024', 'Apr-2024' or the portal's "May'25" to the first day of the month."""
    s = re.sub(r"\s*['\u2019]\s*", "-", str(v or "").strip())
    if re.fullmatch(r"\d{6}", s):
        return date(int(s[2:]), int(s[:2]), 1)
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", s)
    if m and 1 <= int(m.group(2)) <= 12:
        return date(int(m.group(1)), int(m.group(2)), 1)
    d = to_date(s) or to_date("01-" + s)
    return d.replace(day=1) if d else None


# ---- table reading with tolerant headers ---------------------------------

def _norm_header(h: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(h or "").lower())


# canonical field -> accepted normalised header names
ALIASES: dict[str, tuple[str, ...]] = {
    "gstin": ("suppliergstin", "gstinofsupplier", "gstin", "gstinuin", "gstno", "partygstin",
              "vendorgstin", "suppliergst", "ctin", "gstinnumber", "partygstinuin", "gstinofeco", "gstinofisd",
              "gstidentificationnumbergstin"),
    "name": ("suppliername", "tradelegalname", "tradename", "legalname", "partyname", "vendorname",
             "particulars", "name", "supplier", "party", "vendor", "nameofsupplier"),
    "inv_no": ("invoiceno", "invoicenumber", "invoicedetailsinvoicenumber", "invoicedetailsnumber", "invno", "invoice", "billno", "billnumber",
               "supplierinvoiceno", "supplierinvoicenumber", "notenumber", "notenum", "referenceno", "refno", "vchno", "voucherno",
               "vouchernumber", "vchbillno", "vouchernoofsupplier", "documentnumber", "docno", "invoicenoofsupplier",
               "boenumber", "billofentryno", "billofentrydetailsnumber", "isddocumentnumber"),
    "inv_date": ("invoicedate", "invdate", "invoicedetailsdate", "date", "billdate", "supplierinvoicedate",
                 "documentdate", "docdate", "refdate", "notedate", "boedate", "billofentrydate",
                 "billofentrydetailsdate", "isddocumentdate", "voucherdate", "vchdate"),
    "taxable": ("taxablevalue", "taxableamount", "taxable", "taxablevalue", "basicvalue", "value",
                "assessablevalue", "txval", "netamount", "amountbeforetax", "taxableamt", "itemtotal", "subtotal"),
    "igst": ("igst", "integratedtax", "igstamount", "integratedtaxamount", "igstamt", "integratedgst"),
    "cgst": ("cgst", "centraltax", "cgstamount", "centraltaxamount", "cgstamt", "centralgst"),
    "sgst": ("sgst", "sgstutgst", "statetax", "stateuttax", "sgstamount", "statetaxamount",
             "sgstamt", "stategst", "utgst", "sgstutgsttax"),
    "cess": ("cess", "cessamount", "cessamt"),
    "period": ("gstr1iffgstr5period", "returnperiod", "period", "gstr1period", "filingperiod", "itcclaimedperiod",
               "itcclaimperiod", "claimperiod", "claimedperiod", "gstr3bperiod", "claimmonth", "itcclaimmonth"),
    "itcavl": ("itcavailability", "itcavailable", "itcavl", "eligibilityofitc"),
    "reason": ("reason", "rsn"),
    "note_type": ("notetype", "documenttype", "notetypedocumenttype", "ntty"),
    "gross": ("grosstotal", "invoicevalue", "billamount", "totalamount", "billtotal"),
}
# names that also fit another column, such as the buyer's own voucher number: used only when nothing clearer is there
WEAK = {"date", "voucherdate", "vchdate", "refdate", "vchno", "voucherno", "vouchernumber", "vchbillno", "referenceno",
        "refno", "documentnumber", "docno", "documentdate", "docdate", "value", "netamount", "subtotal", "name", "particulars"}
TAX_KEYS = {"igst": ("integrated", "igst"), "cgst": ("central", "cgst"),
            "sgst": ("statetax", "stateut", "stategst", "sgst", "utgst"), "cess": ("cess",)}
# "Purchase IGST 18%" in a Tally columnar register is the value bought at that rate; "CGST Rate %" is a rate
NOT_TAX = ("rate", "fcy", "taxable", "purchase", "sales", "charges", "expense", "freight", "ledger")
ITEM_HEADERS = {"itemname", "itemtotal", "itemdesc", "itemdescription", "productname", "nameofitem", "hsnsac", "hsnsaccode"}


def _tax_head(header: str) -> Optional[str]:
    heads = [h for h, keys in TAX_KEYS.items() if any(k in header for k in keys)]
    if len(heads) != 1:
        return None
    plain = header.replace("integrated", "")  # "integrated" holds the letters "rate"
    return None if any(w in plain for w in NOT_TAX) else heads[0]


def _match_field(header: str) -> tuple[Optional[str], int]:
    """The field a header names, and how clearly: 2 an exact name, 1 an exact but ambiguous name, 0 a keyword,
    -1 a total that only counts when its parts are not listed."""
    if not header:
        return None, 0
    if "original" in header:  # amendment sheets also carry the number of the document they replace
        return ("orig_no" if "number" in header or header.endswith("no") else None), 2
    for field, names in ALIASES.items():
        if header in names:
            return field, 1 if header in WEAK else 2
    head = _tax_head(header)  # unusual headers such as "Integrated Tax(Rs)" or the ledger "Input CGST 9%"
    if head:
        return head, -1 if "total" in header else 0
    for field, keys in (("taxable", ("taxable",)), ("gstin", ("gstin",)), ("inv_date", ("invoicedate", "invdate")),
                        ("inv_no", ("invoiceno", "invoicenumber", "invno"))):
        if any(k in header for k in keys):
            return field, 0
    return None, 0


def _merged_header(prev: list[Any], row: list[Any]) -> list[Any]:
    """Join a group header row (merged cells read as blanks) with the row under it."""
    out, group = [], ""
    for j, cell in enumerate(row):
        top = prev[j] if j < len(prev) else None
        if top not in (None, ""):
            group = str(top).strip()
        if cell in (None, ""):
            out.append(top)
        else:
            out.append(f"{group} {cell}".strip())
    return out


def _map_columns(cells: list[Any], plain: list[Any]) -> dict[str, list[int]]:
    """Field to column numbers. The clearest header wins; tax ledgers split by rate ("Input CGST 9%") are all kept."""
    cols: dict[str, list[int]] = {}
    sure: dict[str, int] = {}
    for j, cell in enumerate(cells):
        header = _norm_header(cell)
        f, how = _match_field(header)
        if not f and "original" not in header:  # a group title above the header can hide it
            f, how = _match_field(_norm_header(plain[j]))
        if not f:
            continue
        if f not in cols or how > sure[f]:
            cols[f], sure[f] = [j], how
        elif f in TAX_KEYS and how == sure[f] == 0:
            cols[f].append(j)
    return cols


def _find_header(rows: list[list[Any]]) -> tuple[int, dict[str, list[int]]]:
    best: tuple[int, dict[str, list[int]]] = (-1, {})
    for i, row in enumerate(rows[:40]):
        # portal files can split a header over two rows, e.g. "Invoice details" above "Invoice number"
        for cells in (row, _merged_header(rows[i - 1], row) if i else row):
            mapping = _map_columns(cells, row)
            if len(mapping) > len(best[1]):
                best = (i, mapping)
    idx, mapping = best
    if "inv_no" not in mapping or not ({"igst", "cgst", "sgst"} & mapping.keys()):
        raise ApiError("bad_columns",
                       "Could not find invoice number and tax columns (IGST/CGST/SGST). "
                       "Expected headers like Supplier GSTIN, Invoice No, Invoice Date, Taxable Value, IGST, CGST, SGST.",
                       422)
    return idx, mapping


def _combine(invs: list[Invoice]) -> list[Invoice]:
    """One record per document when a file has a row per item or per tax rate."""
    out: dict[tuple, Invoice] = {}
    for i in invs:
        k = (i.gstin, i.name if not i.gstin else "", i.inv_no.upper(), i.inv_date, i.kind, i.itc_available, i.orig_no,
             i.period)
        if k not in out:
            out[k] = i
            continue
        for h in ("taxable", "igst", "cgst", "sgst", "cess"):
            setattr(out[k], h, round(getattr(out[k], h) + getattr(i, h), 2))
    return list(out.values())


def rows_to_invoices(rows: list[list[Any]], default_period: Optional[date] = None, kind: str = "inv") -> list[Invoice]:
    hdr, m = _find_header(rows)
    by_item = bool({_norm_header(c) for c in rows[hdr]} & ITEM_HEADERS)
    out: list[Invoice] = []

    def cell(r: list[Any], f: str) -> Any:
        j = m[f][0] if f in m else None
        return r[j] if j is not None and j < len(r) else None

    def amount(r: list[Any], f: str) -> float:
        return round(sum(to_float(r[j]) for j in m.get(f, ()) if j < len(r)), 2)

    for r in rows[hdr + 1:]:
        inv_no = str(cell(r, "inv_no") or "").strip()
        if not inv_no or inv_no.lower().startswith("total"):
            continue
        avl = str(cell(r, "itcavl") or "Yes").strip().lower()
        k = kind
        if kind == "note":
            k = "dn" if str(cell(r, "note_type") or "").strip().lower().startswith("d") else "cn"
        sign = -1.0 if k == "cn" else 1.0
        taxes = {h: amount(r, h) for h in TAX_KEYS}
        taxable = amount(r, "taxable")
        if "taxable" not in m and "gross" in m:
            taxable = round(amount(r, "gross") - sum(taxes.values()), 2)
        out.append(Invoice(
            gstin=str(cell(r, "gstin") or "").strip().upper(),
            name=str(cell(r, "name") or "").strip(),
            inv_no=inv_no,
            inv_date=to_date(cell(r, "inv_date")),
            taxable=sign * taxable, **{h: sign * v for h, v in taxes.items()},
            period=period_of(cell(r, "period")) or default_period,
            itc_available=avl not in ("no", "n"),
            reason=str(cell(r, "reason") or "").strip(),
            kind=k, orig_no=str(cell(r, "orig_no") or "").strip(),
        ))
    return _combine(out) if by_item else out


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeError:
            continue
    return data.decode("latin-1")


def read_csv(data: bytes) -> list[list[Any]]:
    text = _decode(data)
    # title lines above the header confuse csv.Sniffer; pick the delimiter that gives the widest rows
    best: list[list[Any]] = []
    width = 0
    for delim in (",", ";", "\t", "|"):
        rows = list(csv.reader(io.StringIO(text), delimiter=delim))
        w = max((len(r) for r in rows[:40]), default=0)
        if w > width:
            best, width = rows, w
    return best


MAX_ROWS = 200_000
MAX_UNZIPPED = 80 * 1024 * 1024


def open_workbook(data: bytes):
    """Open an .xlsx after checking it is a zip of sane size (a small file can unpack to gigabytes)."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                raise ApiError("file_too_large", "The spreadsheet is too large once unpacked.", 413)
    except zipfile.BadZipFile:
        raise ApiError("bad_register", "This is not a valid .xlsx file (save old .xls files as .xlsx).", 422)
    return load_workbook(io.BytesIO(data), data_only=True, read_only=True)


def _sheet_rows(ws) -> list[list[Any]]:
    out = []
    for r in ws.iter_rows(values_only=True):
        if len(out) >= MAX_ROWS:
            raise ApiError("too_many_rows", f"The sheet has more than {MAX_ROWS} rows.", 413)
        out.append(list(r))
    return out


def parse_register(filename: str, data: bytes) -> list[Invoice]:
    out = _parse_register(filename, data)
    if not out:
        raise ApiError("empty_register", "The purchase register has a header but no invoice rows.", 422)
    return out


def _parse_register(filename: str, data: bytes) -> list[Invoice]:
    name = (filename or "").lower()
    if not data.strip():
        raise ApiError("empty_file", "The purchase register file is empty.", 422)
    try:
        if name.endswith((".csv", ".txt", ".tsv")):
            rows = read_csv(data)
        else:
            wb = open_workbook(data)
            err: Optional[ApiError] = None
            for ws in wb.worksheets:  # first sheet with a usable header
                try:
                    return rows_to_invoices(_sheet_rows(ws))
                except ApiError as e:
                    err = err or e
            raise err or ApiError("bad_register", "Workbook has no sheets.", 422)
        return rows_to_invoices(rows)
    except ApiError:
        raise
    except Exception:  # unreadable file
        raise ApiError("bad_register", "Could not read the purchase register. Upload an .xlsx or .csv file "
                       "(save an old .xls file as .xlsx first).", 422)


def _inv_from_json(ctin: str, trdnm: str, inv: dict, rtnprd: Optional[date], kind: str = "inv") -> Invoice:
    # portal files carry the amounts per item; flat invoices are accepted too
    parts = inv.get("items") or inv.get("itms") or [inv]
    parts = [p.get("itm_det", p) for p in parts]
    if kind == "note":
        kind = "dn" if str(inv.get("typ") or inv.get("ntty") or "").upper().startswith("D") else "cn"
    sign = -1.0 if kind == "cn" else 1.0

    def tot(*keys: str) -> float:
        return sign * sum(to_float(next((p[k] for k in keys if k in p), 0)) for p in parts)

    def first(*keys: str) -> Any:
        return next((inv[k] for k in keys if inv.get(k) not in (None, "")), "")

    return Invoice(
        gstin=str(ctin or "").strip().upper(), name=trdnm or "",
        inv_no=str(first("inum", "ntnum", "nt_num", "docnum", "boenum")).strip(),
        inv_date=to_date(first("dt", "idt", "ntdt", "docdt", "boedt")),
        taxable=tot("txval"), igst=tot("igst", "iamt"), cgst=tot("cgst", "camt"),
        sgst=tot("sgst", "samt"), cess=tot("cess", "csamt"), period=rtnprd,
        itc_available=str(inv.get("itcavl", "Y")).upper() not in ("N", "NO"),
        reason=str(inv.get("rsn") or ""), kind=kind,
        orig_no=str(first("oinum", "ontnum", "odocnum")).strip(),
    )


def _docdata(doc: Any) -> tuple[dict, Optional[date]]:
    """Locate docdata in data.data.docdata, data.docdata or docdata."""
    node = doc
    for _ in range(3):
        if not isinstance(node, dict):
            break
        if "docdata" in node:
            return node["docdata"] or {}, period_of(node.get("rtnprd"))
        node = node.get("data")
    return {}, None


# docdata sections read as documents: key -> (list holding the documents, kind)
_JSON_SECTIONS = (("b2b", "inv", "inv"), ("b2ba", "inv", "inv"), ("cdnr", "nt", "note"), ("cdnra", "nt", "note"),
                  ("isd", "docs", "isd"), ("isda", "docs", "isd"), ("impg", None, "impg"), ("impgsez", None, "impg"))


def parse_gstr2b_json(data: bytes) -> list[Invoice]:
    try:
        doc = json.loads(_decode(data))
    except (ValueError, RecursionError):
        raise ApiError("bad_gstr2b", "GSTR-2B file is not valid JSON.", 422)
    docdata, rtnprd = _docdata(doc)
    if not isinstance(docdata, dict) or not any(isinstance(docdata.get(k), list) for k, _, _ in _JSON_SECTIONS):
        raise ApiError("bad_gstr2b", "No docdata.b2b section found in the GSTR-2B JSON.", 422)
    out: list[Invoice] = []
    try:
        for key, inner, kind in _JSON_SECTIONS:
            for sup in docdata.get(key) or []:
                if inner is None:  # import lines have no supplier
                    out.append(_inv_from_json(sup.get("portcode") or "", "", sup, rtnprd, kind))
                    continue
                for inv in sup.get(inner, []):
                    out.append(_inv_from_json(sup.get("ctin"), sup.get("trdnm"), inv, rtnprd, kind))
    except (AttributeError, TypeError, ValueError):
        raise ApiError("bad_gstr2b", "The GSTR-2B JSON has an unexpected structure in docdata.", 422)
    return apply_amendments(out)


def apply_amendments(invs: list[Invoice]) -> list[Invoice]:
    """An amended document replaces the original it names (the original may sit in another month's file)."""
    gone = {(i.gstin, i.kind, i.orig_no.upper()) for i in invs if i.orig_no}
    return [i for i in invs if i.orig_no or (i.gstin, i.kind, i.inv_no.upper()) not in gone]


_XLSX_SHEETS = (("b2b", "inv"), ("b2ba", "inv"), ("b2bcdnr", "note"), ("b2bcdnra", "note"), ("cdnr", "note"),
                ("cdnra", "note"), ("eco", "inv"), ("ecoa", "inv"), ("isd", "isd"), ("isda", "isd"), ("impg", "impg"),
                ("impga", "impg"), ("impgsez", "impg"), ("impgseza", "impg"))


def _raw_lines(rows: list[list[Any]], kind: str, name: str) -> list[Invoice]:
    """Listed-only lines from a sheet whose headers are not recognised: one per row holding a number."""
    nums = [r for r in rows[4:] if any(isinstance(c, (int, float)) for c in r)]
    return [Invoice(gstin="", name="", inv_no=f"{name} line {n}", inv_date=None, taxable=0, igst=0, cgst=0,
                    sgst=0, cess=0, kind=kind) for n, _ in enumerate(nums, 1)]


def parse_gstr2b_xlsx(data: bytes) -> list[Invoice]:
    try:
        wb = open_workbook(data)
    except ApiError as e:
        raise ApiError("bad_gstr2b", e.message, e.status) if e.status == 422 else e
    except Exception:
        raise ApiError("bad_gstr2b", "Could not read the GSTR-2B Excel file.", 422)
    names = dict(_XLSX_SHEETS)
    out: list[Invoice] = []
    found = False
    for ws in wb.worksheets:
        key = re.sub(r"[^a-z0-9]", "", ws.title.lower())
        if key not in names:
            continue
        rows = _sheet_rows(ws)
        try:
            got = rows_to_invoices(rows, kind=names[key])
        except ApiError:
            if names[key] in ("isd", "impg"):
                got = _raw_lines(rows, names[key], ws.title)
            elif key in ("b2b", "eco", "ecoa"):
                continue
            else:
                raise
        found = found or key == "b2b" or bool(got)
        out.extend(got)
    if not found:  # no portal sheet names: use the first sheet with invoice columns
        for ws in wb.worksheets:
            try:
                return rows_to_invoices(_sheet_rows(ws))
            except ApiError:
                continue
        raise ApiError("bad_gstr2b", "No B2B sheet with invoice columns found in the GSTR-2B Excel.", 422)
    return apply_amendments(_combine(out))


def parse_gstr2b(filename: str, data: bytes) -> list[Invoice]:
    n = (filename or "").lower()
    if n.endswith(".json") or data.lstrip()[:1] in (b"{", b"["):
        return parse_gstr2b_json(data)
    if n.endswith((".xlsx", ".xlsm")):
        return parse_gstr2b_xlsx(data)
    raise ApiError("bad_gstr2b", "GSTR-2B must be a .json or .xlsx file.", 422)


def parse_many_2b(files: Iterable[tuple[str, bytes]]) -> list[Invoice]:
    out: list[Invoice] = []
    for name, data in files:
        out.extend(parse_gstr2b(name, data))
    return apply_amendments(out)
