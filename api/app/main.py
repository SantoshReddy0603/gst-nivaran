"""GST Nivaran API (stateless, nothing uploaded is stored)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import ask as ask_mod
from . import explain as explain_mod
from . import extract, llm, reply
from .errors import ApiError
from .models import AskRequest, ExplainRequest, NoticeExtraction, ReplyDraft, ReplyDraftRequest, ReplyPdfRequest
from .parsing import parse_gstr2b, parse_many_2b, parse_register
from .outward import TEMPLATE_CSV, compare, parse_summary, rows_from_json
from .reconcile import reconcile

VERSION = "0.1.0"
ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
MAX_UPLOAD = 10 * 1024 * 1024

SAMPLE_LIST = [
    {"id": "asmt10-itc", "title": "ASMT-10: ITC mismatch FY 2024-25", "form": "ASMT-10", "has_reconciliation": True},
    {"id": "drc01a-itc", "title": "DRC-01A: tax ascertained on excess ITC, FY 2024-25", "form": "DRC-01A",
     "has_reconciliation": False},
    {"id": "reg17-nonfiling", "title": "REG-17: show cause for non-filing of returns", "form": "REG-17",
     "has_reconciliation": False},
    {"id": "drc01-scn", "title": "DRC-01: show cause notice for tax, interest and penalty FY 2024-25",
     "form": "DRC-01", "has_reconciliation": False},
    {"id": "drc01c-itc", "title": "DRC-01C: ITC difference between GSTR-3B and GSTR-2B (Rule 88D)",
     "form": "DRC-01C", "has_reconciliation": True},
    {"id": "drc01b-outward", "title": "DRC-01B: liability difference between GSTR-1 and GSTR-3B (Rule 88C)",
     "form": "DRC-01B", "has_reconciliation": False, "has_outward": True},
]
for _s in SAMPLE_LIST:
    _s.setdefault("has_outward", False)
SAMPLE_FILES = {"notice.pdf": "application/pdf", "gstr2b.json": "application/json",
                "purchase_register.xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "notice_photo.jpg": "image/jpeg"}

_SAMPLE_BY_HASH = {
    hashlib.sha256(p.read_bytes()).hexdigest(): s["id"]
    for s in SAMPLE_LIST for p in (SAMPLES / s["id"]).glob("notice*") if p.suffix in (".pdf", ".jpg")
}

app = FastAPI(title="GST Nivaran API", version=VERSION)
# browser origins allowed to call the API; override with GST_CORS_ORIGINS (comma separated) and GST_CORS_REGEX
_ORIGINS = [o.strip() for o in os.environ.get(
    "GST_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=_ORIGINS,
                   allow_origin_regex=os.environ.get("GST_CORS_REGEX", r"https://[a-z0-9-]+\.vercel\.app"),
                   allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["Content-Type"])

MAX_BODY = 40 * 1024 * 1024  # a reconcile request can carry a dozen 2B files


@app.middleware("http")
async def _limit_body(request: Request, call_next):
    try:
        size = int(request.headers.get("content-length") or 0)
    except ValueError:
        return _err("invalid_request", "Bad Content-Length header.", 400)
    if size > MAX_BODY:
        return _err("file_too_large", "The request is too large.", 413)
    return await call_next(request)


def _err(code: str, message: str, status: int) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


@app.exception_handler(ApiError)
async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
    return _err(exc.code, exc.message, exc.status)


@app.exception_handler(RequestValidationError)
async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
    first = exc.errors()[0] if exc.errors() else {}
    where = ".".join(str(p) for p in first.get("loc", []) if p != "body")
    return _err("invalid_request", f"Invalid request: {where} {first.get('msg', '')}".strip(), 422)


@app.exception_handler(StarletteHTTPException)
async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
    return _err(code, str(exc.detail), exc.status_code)


@app.exception_handler(Exception)
async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
    return _err("internal_error", "Something went wrong on the server.", 500)


def _sample_dir(sample_id: str) -> Path:
    if sample_id not in {s["id"] for s in SAMPLE_LIST}:
        raise ApiError("sample_not_found", f"Unknown sample '{sample_id}'.", 404)
    return SAMPLES / sample_id


async def _json_body(request: Request) -> dict:
    try:
        body = await request.json()
    except Exception:
        raise ApiError("invalid_json", "Request body must be valid JSON.", 400)
    if not isinstance(body, dict):
        raise ApiError("invalid_json", "Request body must be a JSON object.", 400)
    return body


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "version": VERSION, "model": llm.text_model() if llm.enabled() else "rules"}


@app.get("/api/samples")
def samples() -> list[dict]:
    return SAMPLE_LIST


@app.get("/api/samples/{sample_id}/files/{name}")
def sample_file(sample_id: str, name: str) -> FileResponse:
    path = _sample_dir(sample_id) / name
    if name not in SAMPLE_FILES or not path.is_file():
        raise ApiError("file_not_found", f"Sample '{sample_id}' has no file '{name}'.", 404)
    return FileResponse(path, media_type=SAMPLE_FILES[name], filename=name)


@app.post("/api/notice/extract")
async def notice_extract(request: Request) -> NoticeExtraction:
    ctype = request.headers.get("content-type", "")
    if ctype.startswith("multipart/"):
        form = await request.form()
        up = form.get("file")
        if up is None or isinstance(up, str):
            raise ApiError("missing_file", "Send the notice as a multipart field named 'file'.", 400)
        data = await up.read()
        sid = _SAMPLE_BY_HASH.get(hashlib.sha256(data).hexdigest())
        if sid:  # one of our own sample files: answer from its PDF text, no model round trip
            path = SAMPLES / sid / "notice.pdf"
            return extract.extract_from_text(extract.pdf_text(path.read_bytes()), use_model=False)
        return extract.extract_from_file(up.filename or "", up.content_type or "", data)
    body = await _json_body(request)
    if body.get("sample_id"):
        path = _sample_dir(str(body["sample_id"])) / "notice.pdf"
        return extract.extract_from_text(extract.pdf_text(path.read_bytes()), use_model=False)
    if isinstance(body.get("text"), str) and body["text"].strip():
        if len(body["text"]) > 200_000:
            raise ApiError("file_too_large", "The pasted text is too long.", 413)
        return extract.extract_from_text(body["text"])
    raise ApiError("invalid_request", "Send a file, or JSON with sample_id or text.", 400)


@app.post("/api/notice/explain")
def notice_explain(req: ExplainRequest) -> Any:
    return explain_mod.explain(req.notice, req.lang)


@app.post("/api/notice/ask")
def notice_ask(req: AskRequest) -> dict:
    return ask_mod.ask(req.notice, req.question, req.lang)


def _num(v: Any) -> Optional[float]:
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        raise ApiError("invalid_request", "notice_amount must be a number.", 400)


@app.post("/api/reconcile")
async def do_reconcile(request: Request) -> dict:
    ctype = request.headers.get("content-type", "")
    period = None
    if ctype.startswith("multipart/"):
        form = await request.form()
        files_2b = [f for f in form.getlist("gstr2b") if not isinstance(f, str)]
        reg = form.get("register")
        if not files_2b or reg is None or isinstance(reg, str):
            raise ApiError("missing_file", "Send at least one 'gstr2b' file and one 'register' file.", 400)
        pairs = []
        for f in files_2b:
            pairs.append((f.filename or "", await f.read()))
        reg_name, reg_data = reg.filename or "", await reg.read()
        if len(reg_data) > MAX_UPLOAD or any(len(d) > MAX_UPLOAD for _, d in pairs):
            raise ApiError("file_too_large", "Each file must be under 10 MB.", 413)
        notice_amount = _num(form.get("notice_amount"))
        pf, pt = form.get("period_from"), form.get("period_to")
        if isinstance(pf, str) and isinstance(pt, str) and pf and pt:
            from datetime import date
            try:
                period = (date.fromisoformat(pf), date.fromisoformat(pt))
            except ValueError:
                raise ApiError("invalid_request", "period_from and period_to must be YYYY-MM-DD.", 400)
        gstr2b = parse_many_2b(pairs)
        books = parse_register(reg_name, reg_data)
    else:
        body = await _json_body(request)
        sid = body.get("sample_id")
        if not sid:
            raise ApiError("invalid_request", "Send files as multipart, or JSON with sample_id.", 400)
        d = _sample_dir(str(sid))
        if not (d / "gstr2b.json").exists():
            raise ApiError("no_reconciliation", f"Sample '{sid}' has no reconciliation data.", 404)
        meta = json.loads((SAMPLES / "meta.json").read_text())[sid]
        notice_amount = _num(body.get("notice_amount")) if "notice_amount" in body else meta["notice_amount"]
        from datetime import date
        period = tuple(date.fromisoformat(x) for x in meta["period"])  # type: ignore[assignment]
        gstr2b = parse_gstr2b("gstr2b.json", (d / "gstr2b.json").read_bytes())
        books = parse_register("purchase_register.xlsx", (d / "purchase_register.xlsx").read_bytes())
    return reconcile(books, gstr2b, notice_amount, period)


@app.get("/api/reconcile/outward/template")
def outward_template() -> Response:
    return Response(TEMPLATE_CSV, media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="outward-template.csv"'})


@app.post("/api/reconcile/outward")
async def do_reconcile_outward(request: Request) -> dict:
    if request.headers.get("content-type", "").startswith("multipart/"):
        form = await request.form()
        files = []
        for key in ("gstr1", "gstr3b"):
            f = form.get(key)
            if f is None or isinstance(f, str):
                raise ApiError("missing_file", "Send both a 'gstr1' file and a 'gstr3b' file.", 400)
            data = await f.read()
            if len(data) > MAX_UPLOAD:
                raise ApiError("file_too_large", "Each file must be under 10 MB.", 413)
            files.append((f.filename or "", data))
    else:
        body = await _json_body(request)
        if "gstr1" in body and "gstr3b" in body:
            return compare(rows_from_json(body["gstr1"]), rows_from_json(body["gstr3b"]))
        if body.get("sample_id") not in ("outward-short", "drc01b-outward"):
            raise ApiError("invalid_request", "Send files as multipart, or JSON with gstr1 and gstr3b rows, "
                           "or sample_id 'outward-short'.", 400)
        d = SAMPLES / "outward-short"
        files = [("gstr1.csv", (d / "gstr1.csv").read_bytes()), ("gstr3b.xlsx", (d / "gstr3b.xlsx").read_bytes())]
    return compare(parse_summary(*files[0]), parse_summary(*files[1]))


@app.post("/api/reply/draft")
def reply_draft(req: ReplyDraftRequest) -> ReplyDraft:
    return reply.draft_reply(req.notice, req.reconciliation, req.taxpayer)


@app.post("/api/reply/pdf")
def reply_pdf(req: ReplyPdfRequest) -> Response:
    return Response(reply.render_pdf(req), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="reply-draft.pdf"'})


@app.get("/api/model")
def model_card() -> Any:
    return json.loads((Path(__file__).parent / "model_card.json").read_text())
