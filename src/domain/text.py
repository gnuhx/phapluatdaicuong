"""Text helpers shared by every layer. Standard library only."""

from __future__ import annotations

import unicodedata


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
