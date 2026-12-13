"""Text helpers shared by every layer. Standard library only."""

from __future__ import annotations

import unicodedata


def fold(text: str) -> str:
    """Lowercase, no diacritics: 'Điều' -> 'dieu'."""
    text = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(c for c in text if not unicodedata.combining(c))
