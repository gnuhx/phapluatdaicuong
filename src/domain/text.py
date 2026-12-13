"""Text helpers shared by every layer. Standard library only."""

from __future__ import annotations

import re
import unicodedata

MIN_QUOTE = 12  # shorter quotes prove nothing


def fold(text: str) -> str:
    """Lowercase, no diacritics: 'Điều' -> 'dieu'."""
    text = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(c for c in text if not unicodedata.combining(c))


EXCERPT_CHARS = 700


def strip_breadcrumb(text: str) -> str:
    """Drop the "[Luật X > Chương I]" first line that every chunk starts with."""
    return text.split("\n", 1)[1] if text.startswith("[") and "\n" in text else text


def excerpt(text: str, limit: int = EXCERPT_CHARS) -> str:
    body = strip_breadcrumb(text).strip()
    return body if len(body) <= limit else body[:limit].rsplit(" ", 1)[0] + " …"


def _squash(text: str) -> str:
    return re.sub(r"[\W_]+", " ", fold(text)).strip()


def quote_found(quote: str, text: str) -> bool:
    """The quote is in the passage, ignoring case, accents, spacing and punctuation.

    Used for impact quotes (D-026) and web citations (D-033): at least MIN_QUOTE characters.
    """
    q = _squash(quote)
    return len(q) >= MIN_QUOTE and q in _squash(text)
