"""Fonts and letter shaping for the six Indian scripts the app supports, used by the reply PDF."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics, ttfonts
from reportlab.platypus import Paragraph, paragraph

FONT_DIR = Path(__file__).resolve().parent / "fonts"
BLOCKS = {"Devanagari": "\u0900-\u097f", "Bengali": "\u0980-\u09ff", "Gujarati": "\u0a80-\u0aff",
          "Tamil": "\u0b80-\u0bff", "Telugu": "\u0c00-\u0c7f", "Kannada": "\u0c80-\u0cff"}
JOINERS = "\u200c\u200d"  # they change how the letters next to them join
RUNS = {name: re.compile(f"[{b}][{b}{JOINERS}]*") for name, b in BLOCKS.items()}
INDIC = re.compile("[" + "".join(BLOCKS.values()) + "]")
# the danda is shared by all these scripts but lives in the Devanagari block, so the Devanagari font draws it


@lru_cache(maxsize=None)
def _font(name: str) -> str:
    font = f"NotoSans{name}"
    pdfmetrics.registerFont(ttfonts.TTFont(font, str(FONT_DIR / f"{font}.ttf")))
    return font


def drawable(s: Any) -> bool:
    """True when Helvetica (Windows-1252) or one of the six script fonts can draw every character."""
    text = str(s or "")
    for name, rx in RUNS.items():
        found = "".join(rx.findall(text))
        if found:
            cmap = pdfmetrics.getFont(_font(name)).face.charToGlyph
            if any(ord(c) not in cmap for c in found if c not in JOINERS):
                return False
            text = rx.sub("", text)
    try:
        text.encode("cp1252")
        return True
    except UnicodeEncodeError:
        return False


def _shape_word(w, *args, **kwargs):
    """Shape each font's part of a word on its own; reportlab would use the first part's font for the whole word."""
    if isinstance(w, ttfonts.ShapedFragWord) or len(w) < 3:
        return _shape(w, *args, **kwargs)
    out = ttfonts.makeShapedFragWord(w)([0])  # keeps the "a space follows" mark of the word
    for f, s in w[1:]:
        if hasattr(f, "cbDefn"):
            return w
        part = _shape([pdfmetrics.stringWidth(s, f.fontName, f.fontSize), (f, s)], *args, **kwargs)
        out[0] += part[0]
        out.extend(part[1:])
    return out


_shape = paragraph.shapeFragWord
if _shape.__module__ != __name__:
    paragraph.shapeFragWord = _shape_word


def para(text: str, style: ParagraphStyle) -> Paragraph:
    """A paragraph from plain text; line breaks are kept and each script gets its own font."""
    html = escape(text).replace("\n", "<br/>")
    if INDIC.search(text):
        first = ""
        for name, rx in RUNS.items():
            if rx.search(html):
                first = first or _font(name)
                html = rx.sub(lambda m: f'<font name="{_font(name)}">{m.group(0)}</font>', html)
        # shaping only runs when the paragraph's own font can be shaped, so the rest is set back to the Latin font
        html = f'<font name="{style.fontName}">{html}</font>'
        style = ParagraphStyle(style.name + "-indic", parent=style, fontName=first, shaping=1, alignment=0,
                               leading=style.leading * 1.15)
    return Paragraph(html, style)
