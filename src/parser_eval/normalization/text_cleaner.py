from __future__ import annotations

import re
from typing import Optional
import unicodedata

from pylatexenc.latex2text import LatexNodes2Text

__all__ = [
    "clean_text_payload",
    "stitch_text_fragments",
]

# Tier 1: AST-based LaTeX-to-Unicode parser (handles fractions, superscripts, Greek, fonts)
_LATEX_CONVERTER = LatexNodes2Text(math_mode="text", keep_braced_groups=False)

# Tier 2: Compact domain-specific symbol map for tokens AST converters leave verbatim
_DOMAIN_SYMBOL_MAP = {
    r"\textcircled{1}": "①", r"\textcircled{2}": "②", r"\textcircled{3}": "③",
    r"\textcircled{4}": "④", r"\textcircled{5}": "⑤", r"\textcircled{6}": "⑥",
    r"\textcircled{7}": "⑦", r"\textcircled{8}": "⑧", r"\textcircled{9}": "⑨",
    r"\textcircled{10}": "⑩",
    r"\sim": "~",
    r"\leqslant": "≤",
    r"\geqslant": "≥",
    r"\neq": "≠",
    r"\approx": "≈",
    r"\times": "×",
    r"\div": "÷",
    r"\pm": "±",
    r"\degree": "°",
    r"\circ": "°",
    r"\%": "%",
}

_INLINE_MATH_PATTERN = re.compile(r"\$\$(.+?)\$\$|\$(.+?)\$|\\\((.+?)\\\)", re.DOTALL)
_UNKNOWN_MACRO_WITH_ARG = re.compile(r"\\[a-zA-Z]+\*?\{([^{}]*)\}")
_BARE_LATEX_COMMAND = re.compile(r"\\[a-zA-Z]+\*?")
_LEADING_BULLET_PATTERN = re.compile(r"^[\-\*\•\■\▪\◆\●\·\u2022\u25a0\u25aa]+\s*")
_CJK_RANGE = r"\u4e00-\u9fff\u3000-\u303f\uff00-\uffef"
_SPACE_AROUND_CJK = re.compile(rf"(?<=[{_CJK_RANGE}])\s+|\s+(?=[{_CJK_RANGE}])")


def _convert_inline_latex_span(raw_math: str) -> str:
    """Runs a single inline LaTeX span through Tier 2 symbols -> Tier 1 AST -> Tier 3 unwrap."""
    span = raw_math.strip()

    for macro, unicode_char in _DOMAIN_SYMBOL_MAP.items():
        span = span.replace(macro, unicode_char)

    try:
        converted = _LATEX_CONVERTER.latex_to_text(span)
    except Exception:
        converted = span

    prev = None
    while prev != converted:
        prev = converted
        converted = _UNKNOWN_MACRO_WITH_ARG.sub(r"\1", converted)
    converted = _BARE_LATEX_COMMAND.sub("", converted)
    converted = converted.replace("{", "").replace("}", "")

    return converted.strip()


def clean_text_payload(raw_text: Optional[str]) -> Optional[str]:
    """
    Normalizes text payloads across GT and Prediction:
      1. Converts inline LaTeX spans ($...$) via the 3-tier AST/symbol/unwrap pipeline.
      2. Applies Unicode NFKC normalization (standardizes full-width punctuation & digits).
      3. Strips leading list bullets and normalizes whitespace (preserving single spaces
         between Latin words while removing layout spaces adjacent to CJK characters).
    """
    if raw_text is None:
        return None

    text = raw_text.strip()
    if not text:
        return ""

    def _math_repl(match: re.Match) -> str:
        inner = match.group(1) or match.group(2) or match.group(3) or ""
        return _convert_inline_latex_span(inner)

    text = _INLINE_MATH_PATTERN.sub(_math_repl, text)

    for macro, unicode_char in _DOMAIN_SYMBOL_MAP.items():
        text = text.replace(macro, unicode_char)
    text = _UNKNOWN_MACRO_WITH_ARG.sub(r"\1", text)

    text = unicodedata.normalize("NFKC", text)
    text = _LEADING_BULLET_PATTERN.sub("", text)
    text = " ".join(text.split())
    text = _SPACE_AROUND_CJK.sub("", text)

    return text.strip()


def stitch_text_fragments(fragments: list[str]) -> str:
    """Joins multi-fragment paragraph texts cleanly (no space for CJK, single space for Latin)."""
    stitched = ""
    for frag in fragments:
        part = frag.strip()
        if not part:
            continue
        if not stitched:
            stitched = part
        elif re.search(rf"[{_CJK_RANGE}]$", stitched) or re.match(rf"^[{_CJK_RANGE}]", part):
            stitched += part
        else:
            stitched += " " + part
    return stitched