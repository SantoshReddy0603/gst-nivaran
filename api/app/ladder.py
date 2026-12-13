"""After an order (DRC-07): what to do, by when and how much, from the verified Section 107 and 161 facts."""
from __future__ import annotations

from datetime import date
from typing import Optional

from . import kb
from .limits import add_months
from .models import NoticeExtraction

CAP_CENTRAL = 20_00_00_000.0  # Rs 20 crore, central tax (Section 107(6)(b))


def appeal_by(issue: date) -> date:
    return add_months(issue, 3)


def check(n: NoticeExtraction) -> Optional[dict]:
    if n.form != "DRC-07":
        return None
    try:
        issued = date.fromisoformat(n.issue_date) if n.issue_date else None
    except ValueError:
        issued = None
    tax = n.amounts.tax if n.amounts else None
    out: dict = {"issue_date": n.issue_date, "disputed_tax": tax, "appeal_by": None, "appeal_condonable_to": None,
                 "rectify_by": None, "pre_deposit": None, "cap_note": None,
                 "citations": [{"label": "Section 107, CGST Act", "url": kb.fact("107-appeal")["source_url"]},
                               {"label": "Section 161, CGST Act", "url": kb.fact("161-rectification")["source_url"]}]}
    if issued:  # the appeal period runs from communication, which may be later than the order date
        out["appeal_by"] = appeal_by(issued).isoformat()
        out["appeal_condonable_to"] = add_months(issued, 4).isoformat()
        out["rectify_by"] = add_months(issued, 3).isoformat()
    if tax:
        heads = n.amounts.by_head
        central = heads.cgst if heads and heads.cgst else None
        # 10 percent of the disputed tax; the Rs 20 crore cap is on central tax only
        if central is not None:
            dep = min(0.1 * central, CAP_CENTRAL) + 0.1 * (tax - central)
            capped = 0.1 * central > CAP_CENTRAL
        else:
            dep, capped = 0.1 * tax, 0.1 * tax > CAP_CENTRAL
        out["pre_deposit"] = round(dep, 2)
        out["capped"] = capped
        out["cap_note"] = ("10 percent of the disputed central tax is capped at Rs 20 crore under the CGST Act. "
                           "The cap under a State GST Act and under the IGST Act is not checked here, ask your CA.")
    return out
