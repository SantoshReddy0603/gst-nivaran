"""Loader for the verified GST knowledge base in api/kb/."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

KB_DIR = Path(__file__).resolve().parents[1] / "kb"


@lru_cache(maxsize=None)
def _load(name: str) -> list[dict]:
    p = KB_DIR / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def notice_entry(form: Optional[str]) -> Optional[dict]:
    if not form:
        return None
    f = form.upper().replace("FORM", "").replace("GST", "").strip()
    return next((e for e in _load("notices.json") if e["form"].upper() == f), None)


def fact(fact_id: str) -> dict:
    """One verified fact from facts.json (a StopIteration means the id is wrong)."""
    return next(f for f in _load("facts.json") if f["id"] == fact_id)


def section(section_id: str) -> Optional[dict]:
    return next((s for s in _load("sections.json") if s["id"] == section_id), None)


def cite(section_id: str, label: str) -> Optional[dict]:
    """Citation dict for a kb section id, or None when the id is unknown."""
    s = section(section_id)
    if not s:
        return None
    return {"label": label, "url": (s.get("sources") or [None])[0]}
