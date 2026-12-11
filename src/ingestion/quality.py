"""Detect pages whose text layer is garbage (bad OCR of Vietnamese scans)."""

from __future__ import annotations

import re
import unicodedata

THRESHOLD = 0.6
MIN_LETTERS = 60  # too little text to judge

_WORD = re.compile(r"[^\W_]+")
_SYLLABLE = re.compile(
    r"^(?:ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnprstvx])?"
    r"[aeiouy]{1,3}(?:ng|nh|ch|[cmnpt])?$"
)


def fold(text: str) -> str:
    """Lowercase, no diacritics: 'Điều' -> 'dieu'."""
    text = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(c for c in text if not unicodedata.combining(c))


def text_quality(text: str) -> float:
    """0..1. High = plausible Vietnamese: enough accented letters, few impossible words."""
    letters = [c for c in text if c.isalpha()]
    if len(letters) < MIN_LETTERS:
        return 1.0
    accented = sum(1 for c in letters if c in "đĐ" or unicodedata.normalize("NFD", c) != c)
    accent_score = min(1.0, (accented / len(letters)) / 0.18)
    words = [w for w in _WORD.findall(text) if not w.isdigit() and not w.isupper()]
    if not words:
        return accent_score
    odd = sum(1 for w in words if not _SYLLABLE.match(fold(w)))
    return round(accent_score * (1 - odd / len(words)), 3)
