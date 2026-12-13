"""Check that a model's output uses only numbers and section or rule references found in its input facts.

Digits of any script are read as ASCII digits and thousands separators (Indian or Western grouping) are
dropped, so the check does not depend on the answer language.
"""
from __future__ import annotations

import json
import re
import unicodedata

_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_LETTERED = re.compile(r"\b\d+[A-Z]{1,2}\b")  # 74A, 88B: section and rule numbers with a letter suffix
_GROUPING = re.compile(r"(?<=\d),(?=\d)")


def _ascii_digits(text: str) -> str:
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)


def _clean(text: str) -> str:
    return _GROUPING.sub("", _ascii_digits(text))


def _numbers(text: str) -> set[float]:
    return {float(m) for m in _NUMBER.findall(_clean(text))}


def grounded(output: str, *facts: object) -> bool:
    """True when every number and lettered reference in output also appears in the facts."""
    source = _clean(json.dumps(facts, ensure_ascii=False, default=str))
    text = _clean(output)
    return _numbers(text) <= _numbers(source) and set(_LETTERED.findall(text)) <= set(_LETTERED.findall(source))
