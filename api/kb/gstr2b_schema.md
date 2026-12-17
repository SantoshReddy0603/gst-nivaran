# GSTR-2B: JSON and Excel structure

Status key: OFFICIAL = read on tutorial.gst.gov.in or a GSTN advisory. VENDOR = taken from a third-party API sample (docs.enriched-api.vayana.com), not GSTN documentation. UNVERIFIED = could not be confirmed from any opened source. Accessed 11 Dec 2026.

## 1. What GSTR-2B is (OFFICIAL)

- A static, auto-drafted ITC statement for each tax period, generated on the 14th of the following month (monthly filers) or the 14th after quarter end (quarterly filers). It does not change after generation, except for IMS-driven recomputation (see section 5).
- Available to normal, SEZ and casual taxpayers.
- Table 3 = ITC available (Part A: ITC available, Part B: ITC reversal). Table 4 = ITC not available. Table 4 has only two cases: invoice time-barred under Section 16(4), and supplier and place of supply in the same state but recipient in another state.
- Amendment tables (B2BA, CDNRA, IMPG amendments) show the differential. GSTR-3B is auto-populated from GSTR-2B but the figures are editable; edited fields show in red.
- Sources: https://tutorial.gst.gov.in/userguide/returns/FAQ_gstr2b.htm and https://tutorial.gst.gov.in/userguide/returns/Manual_gstr2b.htm

## 2. Download options (OFFICIAL)

- Summary tab button "DOWNLOAD GSTR-2B SUMMARY (EXCEL)" is disabled if the total documents exceed 1,000. For larger volumes use the download page.
- Download page: "GENERATE EXCEL FILE TO DOWNLOAD" and "GENERATE JSON FILE TO DOWNLOAD". The JSON is intended for the Offline Matching Tool.
- Tables on the portal: B2B, B2BA, B2B CDNR, B2B CDNRA, ISD, ISDA, IMPG, IMPG (Amendments), IMPGSEZ, IMPGSEZ (Amendments) (amendment tables from Oct 2025), ECO, ECOA, ITC Reversed, B2BA ITC Reversal, B2B DNR, B2B DNRA.

## 3. JSON structure (VENDOR sample, field names consistent with GSTN's usual naming)

Envelope can vary between sources. Code should try several paths: `data.data.docdata`, `data.docdata`, or `docdata`. The file downloaded from the portal for the Offline Tool is commonly `{ "data": { "gstin", "rtnprd", "version", "gendt", "itcsumm", "cpsumm", "docdata" } }` (confirmed against one real portal file, a Jan 2022 download in a public repository; see SOURCES.md).

Top level of the inner object:

| Key | Meaning |
|---|---|
| gstin | Recipient GSTIN |
| rtnprd | Return period, MMYYYY, e.g. "112026" |
| version | Schema version string |
| gendt | Generation date, e.g. "14-12-2026" (format from vendor sample) |
| itcsumm | ITC summary: `itcavl` (nonrevsup, isdsup, revsup, imports, othersup), `itcunavl`, `itcrev`, each with igst, cgst, sgst, cess and sub-keys b2b, b2ba, cdnr, cdnra, ecom, ecoma, isd, isda, impg, impgsez, impga, impgasez, cdnrrev, cdnrarev |
| cpsumm | Counterparty-wise summary: ctin, trdnm, supprd, supfildt, ttldocs, txval, igst, cgst, sgst, cess |
| docdata | Document-level data (below) |

`docdata` keys: b2b, b2ba, cdnr, cdnra, isd, isda, impg, impgsez, ecom, ecoma, itcrev (with b2b, b2ba, cdnr, cdnra).

b2b[] (one entry per supplier):
- ctin: supplier GSTIN
- trdnm: supplier trade name
- supfildt: date supplier filed GSTR-1
- supprd: supplier's return period
- inv[]: inum (invoice number), typ (invoice type, R = regular), dt (invoice date), val (invoice value), pos (place of supply state code), rev (reverse charge Y/N), itcavl (Y/N, ITC available), rsn (reason when ITC not available), diffprcnt (rate difference percent), srctyp (source, e.g. e-invoice), irn, irngendate, items[]
- items[]: num, rt (rate), txval (taxable value), igst, cgst, sgst, cess

b2ba: as b2b with `oinum` and `oidt` (original invoice number and date).

cdnr[] (credit and debit notes): ctin, trdnm, supfildt, supprd, nt[] with ntnum, typ (C credit note, D debit note), suptyp, dt, val, pos, rev, itcavl, rsn, diffprcnt, srctyp, irn, irngendate, items[]. cdnra adds onttyp, ontnum, ontdt (original note type, number, date).

isd[]: ctin, trdnm, doclist[] with doctyp, docnum, docdt, oinvnum, oinvdt, igst, cgst, sgst, cess, itcelg.

impg (imports of goods, no supplier GSTIN): refdt, recdt, portcode, boenum (bill of entry number), boedt, isamd, txval, igst, cess. impgsez adds ctin, trdnm and boe[].

ecom / ecoma: e-commerce operator documents, same shape as b2b with inv[].

Note: an invoice with `itcavl` = "N" is in Table 4 (ITC not available). Do not add it to eligible ITC.

## 4. Excel layout

PARTLY VERIFIED. The parser reads a public copy of a portal workbook correctly (32 rows); no file downloaded by us has been checked. None of the opened official pages list the Excel sheet names or the exact B2B column headers. A professional-body use case describes the portal Excel as having multi-row headers and merged cells, so it needs custom parsing. Recommendation: parse by locating the header row by text (for example "GSTIN of supplier", "Invoice number", "Invoice Date", "Invoice Value") rather than by fixed positions, and prefer the JSON where possible. The parser joins a group header row with the row under it, reads only the sheet named B2B and ignores B2BA, B2B-CDNR and the summary sheets.

## 5. IMS (Invoice Management System) changes (OFFICIAL advisory dated 12 Nov 2024)

- IMS is an optional facility from October 2024. Invoices and records from the supplier's GSTR-1, GSTR-1A or IFF can be accepted, rejected or kept pending.
- GSTR-2B is generated on the 14th of the next month based on those actions. ITC of rejected records is not available in GSTR-2B.
- The recipient can change an action and recompute GSTR-2B any time until GSTR-3B is filed. GSTR-3B is auto-populated from GSTR-1/1A liability and GSTR-2B ITC but is editable.
- Pending records are carried forward and not in that month's 2B (secondary sources: Zoho, Tally, ICMAI). Deemed acceptance rules also secondary.
- GSTR-1A lets a supplier amend GSTR-1 details before filing 3B; Rule 36(4)(a) and other rules refer to "GSTR-1 as amended in GSTR-1A" (Notification 12/2024-CT).
- Source: https://www.mahagst.gov.in/public/uploads/gstnadvisory/1760531435_297 Advisory regarding IMS during initial phase of its implementation.pdf

## 5a. Practical reconciliation note

For ITC matching use: supplier `ctin`, `inum` (normalise case, spaces, leading zeros and slashes), `dt`, `val`, tax amounts, `itcavl`. Table 4 rows (`itcavl` = "N") and rows sourced via IMS "pending" are not eligible this month.

## 6. SAMPLE JSON

All GSTINs below are made up. Each has a correct check character calculated with the snippet in section 7, so they pass the checksum test but do not belong to real taxpayers. Structure follows section 3.

```json
{
  "data": {
    "gstin": "29ABCDE1234F1ZW",
    "rtnprd": "102026",
    "version": "1.0",
    "gendt": "14-11-2026",
    "itcsumm": {
      "itcavl": {
        "nonrevsup": {
          "igst": 0.0, "cgst": 1350.0, "sgst": 1350.0, "cess": 0.0,
          "b2b": { "igst": 0.0, "cgst": 1350.0, "sgst": 1350.0, "cess": 0.0 }
        }
      },
      "itcunavl": {
        "nonrevsup": { "igst": 1800.0, "cgst": 0.0, "sgst": 0.0, "cess": 0.0 }
      }
    },
    "docdata": {
      "b2b": [
        {
          "ctin": "29AAAAA1111B1ZQ",
          "trdnm": "Sample Traders",
          "supfildt": "11-11-2026",
          "supprd": "102026",
          "inv": [
            {
              "inum": "INV/2026/0412",
              "typ": "R",
              "dt": "05-10-2026",
              "val": 30000.0,
              "pos": "29",
              "rev": "N",
              "itcavl": "Y",
              "rsn": "",
              "diffprcnt": 1,
              "srctyp": "GSTR1",
              "items": [
                { "num": 1, "rt": 9, "txval": 15000.0, "igst": 0.0, "cgst": 1350.0, "sgst": 1350.0, "cess": 0.0 }
              ]
            }
          ]
        },
        {
          "ctin": "27AAAPL1234C1ZE",
          "trdnm": "Sample Wholesale Pvt Ltd",
          "supfildt": "10-11-2026",
          "supprd": "102026",
          "inv": [
            {
              "inum": "SW-889",
              "typ": "R",
              "dt": "18-10-2026",
              "val": 11800.0,
              "pos": "29",
              "rev": "N",
              "itcavl": "N",
              "rsn": "POS",
              "diffprcnt": 1,
              "srctyp": "GSTR1",
              "items": [
                { "num": 1, "rt": 18, "txval": 10000.0, "igst": 1800.0, "cgst": 0.0, "sgst": 0.0, "cess": 0.0 }
              ]
            }
          ]
        }
      ],
      "cdnr": [
        {
          "ctin": "29AAAAA1111B1ZQ",
          "trdnm": "Sample Traders",
          "supfildt": "11-11-2026",
          "supprd": "102026",
          "nt": [
            {
              "ntnum": "CN-07",
              "typ": "C",
              "suptyp": "R",
              "dt": "25-10-2026",
              "val": 1180.0,
              "pos": "29",
              "rev": "N",
              "itcavl": "Y",
              "rsn": "",
              "diffprcnt": 1,
              "srctyp": "GSTR1",
              "items": [
                { "num": 1, "rt": 18, "txval": 1000.0, "igst": 0.0, "cgst": 90.0, "sgst": 90.0, "cess": 0.0 }
              ]
            }
          ]
        }
      ],
      "impg": [
        {
          "refdt": "12-10-2026",
          "recdt": "12-10-2026",
          "portcode": "INMAA1",
          "boenum": 1234567,
          "boedt": "10-10-2026",
          "isamd": "N",
          "txval": 50000.0,
          "igst": 9000.0,
          "cess": 0.0
        }
      ]
    }
  }
}
```

Every GSTIN in the sample was checked with the snippet in section 7. The values in the sample JSON (field formats such as dates in DD-MM-YYYY and numeric val) follow the vendor sample and are UNVERIFIED against a real portal file.

## 7. GSTIN checksum (Python), verified

Structure: 2-digit state code, 10-character PAN, 13th character (entity number of the PAN in that state, 1-9 then A-Z), 14th character "Z", 15th character is a check character (Luhn mod 36 over 0-9A-Z).

```python
CH = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

def check_char(body14):
    total = 0
    for i, c in enumerate(body14):
        v = CH.index(c)
        f = 1 if i % 2 == 0 else 2
        p = v * f
        total += p // 36 + p % 36
    return CH[(36 - total % 36) % 36]

def valid(g):
    return len(g) == 15 and check_char(g[:14]) == g[14]
```

Tested results: `27AAPFU0939F1ZV` is True (this is the public example in the python-stdnum library's GSTIN module); `07AAGFF2194N1Z1` is True. Made-up GSTINs with correct check characters generated by this code: `29ABCDE1234F1ZW`, `27AAAPL1234C1ZE`, `07AAAAA0000A1Z4`, `33AAAAA1111B1Z1`, `24AAACB2230M1Z2`, `29AAAAA1111B1ZQ`.

A passing checksum only proves the format. It does not prove the GSTIN is registered. Use the GST portal search to confirm.

Source: https://sources.debian.org/src/python-stdnum/2.2-1/stdnum/in_/gstin.py

## 8. Sources

- https://tutorial.gst.gov.in/userguide/returns/FAQ_gstr2b.htm
- https://tutorial.gst.gov.in/userguide/returns/Manual_gstr2b.htm
- https://www.mahagst.gov.in/public/uploads/gstnadvisory/1760531435_297 Advisory regarding IMS during initial phase of its implementation.pdf (GSTN advisory, 12 Nov 2024)
- https://docs.enriched-api.vayana.com/routes/basic/gstn/apis/returns/Gstr-Download-Lite-Api/gstr-2b/ (vendor JSON sample)
- https://www.gstcouncil.gov.in/sites/default/files/2024-09/central-tax-12-2024-11072024.pdf (GSTR-1A references)
- https://sources.debian.org/src/python-stdnum/2.2-1/stdnum/in_/gstin.py
