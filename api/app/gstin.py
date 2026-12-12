"""GSTIN helpers: checksum and PAN extraction."""
import re

_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_RE = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")


def check_char(first14: str) -> str:
    """Checksum character for the first 14 characters of a GSTIN."""
    total, factor = 0, 2
    for ch in reversed(first14):
        d = factor * _CHARS.index(ch)
        total += d // 36 + d % 36
        factor = 1 if factor == 2 else 2
    return _CHARS[(36 - total % 36) % 36]


def is_valid(gstin: str) -> bool:
    g = gstin.strip().upper()
    return bool(GSTIN_RE.fullmatch(g)) and check_char(g[:14]) == g[14]


def make(state: str, pan: str, entity: str = "1") -> str:
    base = f"{state}{pan}{entity}Z"
    return base + check_char(base)


def pan_of(gstin: str) -> str:
    return gstin[2:12] if len(gstin) >= 12 else ""
