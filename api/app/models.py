"""Pydantic models shared by the endpoints (shapes follow docs/API.md)."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

Severity = Literal["scrutiny", "pre_demand", "demand", "cancellation", "compliance"]
Status = Literal[
    "matched", "missing_in_2b", "missing_in_books",
    "amount_mismatch", "gstin_mismatch", "period_mismatch",
]


class TaxPeriod(BaseModel):
    from_: Optional[str] = Field(None, alias="from")
    to: Optional[str] = None
    label: Optional[str] = None

    model_config = {"populate_by_name": True}


class ByHead(BaseModel):
    igst: float = 0.0
    cgst: float = 0.0
    sgst: float = 0.0
    cess: float = 0.0


class Amounts(BaseModel):
    tax: Optional[float] = None
    interest: Optional[float] = None
    penalty: Optional[float] = None
    total: Optional[float] = None
    by_head: Optional[ByHead] = None


class Discrepancy(BaseModel):
    description: str
    amount: Optional[float] = None


class NoticeExtraction(BaseModel):
    form: Optional[str] = None
    form_title: Optional[str] = None
    severity: Optional[Severity] = None
    gstin: Optional[str] = None
    legal_name: Optional[str] = None
    reference_no: Optional[str] = None
    issue_date: Optional[str] = None
    reply_due_date: Optional[str] = None
    tax_period: Optional[TaxPeriod] = None
    sections: list[str] = []
    amounts: Optional[Amounts] = None
    discrepancies: list[Discrepancy] = []
    reply_form: Optional[str] = None
    confidence: Optional[float] = None
    extracted_by: Optional[str] = None
    model_pending: bool = False  # rules answered first; /api/notice/extract/model can add more
    raw_text: Optional[str] = None
    time_limit: Optional[dict[str, Any]] = None  # limits.check: is the notice inside the Section 73/74/74A limits
    ladder: Optional[dict[str, Any]] = None  # ladder.check: appeal and rectification dates and pre-deposit for DRC-07
    authenticity: Optional[dict[str, Any]] = None  # authentic.check: signs the notice may not be genuine
    pages_read: Optional[int] = None  # scanned PDFs only: pages the OCR model read
    pages_total: Optional[int] = None  # scanned PDFs only: pages in the file


class Citation(BaseModel):
    label: str
    url: Optional[str] = None


class Deadline(BaseModel):
    date: Optional[str] = None
    days_left: Optional[int] = None
    rule: Optional[str] = None
    estimated: bool = False  # working-day count that ignores public holidays
    from_issue: bool = False  # counted from the issue date, not from the day the notice was received


class Explanation(BaseModel):
    lang: str
    headline: str
    what_it_means: str
    if_ignored: str
    steps: list[str]
    documents_needed: list[str]
    deadline: Deadline
    citations: list[Citation]
    speech_lang: str
    model: str = "rules"  # which model wrote the text, or rules when it came from the built-in templates
    recorded: bool = False  # true when the text came from the stored sample explanations


class ExplainRequest(BaseModel):
    notice: NoticeExtraction
    lang: Literal["en", "hi", "kn", "ta", "te", "mr", "gu", "bn"] = "en"
    live: bool = False  # skip the stored sample text and ask the model now


class AskRequest(BaseModel):
    notice: NoticeExtraction
    question: str = Field(min_length=1, max_length=300)
    lang: Literal["en", "hi", "kn", "ta", "te", "mr", "gu", "bn"] = "en"
    reconciliation: Optional[dict[str, Any]] = None  # lets the tools see invoices, suppliers and interest


class Taxpayer(BaseModel):
    name: str = ""
    gstin: str = ""
    address: str = ""
    signatory: str = ""


class ReplyDraft(BaseModel):
    form: Optional[str] = None
    subject: str
    body: str
    annexures: list[str] = []
    citations: list[Citation] = []
    disclaimer: str = "Draft for review with your CA before filing."


class ReplyPdfRequest(ReplyDraft):
    reconciliation: Optional[dict[str, Any]] = None
    taxpayer: Optional[Taxpayer] = None


class ReplyDraftRequest(BaseModel):
    notice: NoticeExtraction
    reconciliation: Optional[dict[str, Any]] = None
    taxpayer: Taxpayer = Taxpayer()
    lang: str = "en"
    # facts the taxpayer has ticked: goods_received, suppliers_written, default_unintentional
    confirmations: list[str] = []
