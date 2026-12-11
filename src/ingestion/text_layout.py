"""Rebuild readable lines from raw PDF characters.

Why not page.get_text()? MuPDF drops the space glyph after Vietnamese letters such as
"ộ", "ự", "ể" ("Bộ luật" -> "Bộluật"). The horizontal gap is still there, so we
re-insert spaces from character positions. Rotated text (watermarks) is skipped, and
justified lines that MuPDF splits into one word per line are merged by baseline.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

import pymupdf

GAP_RATIO = 0.15  # a gap wider than 15% of the font size is a space


@dataclass(frozen=True)
class Char:
    c: str
    x0: float
    x1: float
    y: float  # baseline
    size: float

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return self.y - self.size * 0.35


@dataclass(frozen=True)
class TextLine:
    text: str
    y: float
    size: float


def page_chars(page: pymupdf.Page) -> list[Char]:
    chars: list[Char] = []
    # Skip images: decoding the scan here costs half a second per page for nothing.
    flags = pymupdf.TEXTFLAGS_RAWDICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    for block in page.get_text("rawdict", flags=flags)["blocks"]:
        for line in block.get("lines", []):
            if abs(line["dir"][1]) > 0.1:  # rotated: watermark or stamp
                continue
            for span in line["spans"]:
                for ch in span["chars"]:
                    x0, _, x1, _ = ch["bbox"]
                    chars.append(Char(ch["c"], x0, x1, ch["origin"][1], span["size"]))
    return chars


def chars_to_lines(chars: list[Char]) -> list[TextLine]:
    rows: list[list[Char]] = []
    for ch in sorted(chars, key=lambda c: c.y):
        if rows and ch.y - rows[-1][0].y <= 0.35 * max(ch.size, rows[-1][0].size):
            rows[-1].append(ch)
        else:
            rows.append([ch])
    lines = []
    for row in rows:
        text = _join(sorted(row, key=lambda c: c.x0))
        if text:
            sizes = [c.size for c in row]
            lines.append(TextLine(text, row[0].y, sorted(sizes)[len(sizes) // 2]))
    return lines


def _join(row: list[Char]) -> str:
    out: list[str] = []
    prev: Char | None = None
    for ch in row:
        if ch.c.isspace():
            out.append(" ")
            continue
        if prev and ch.x0 - prev.x1 > GAP_RATIO * min(ch.size, prev.size):
            out.append(" ")
        out.append(ch.c)
        prev = ch
    return unicodedata.normalize("NFC", " ".join("".join(out).split()))


def lines_to_text(lines: list[TextLine]) -> str:
    """Join lines; keep a blank line where the vertical gap looks like a paragraph break."""
    out: list[str] = []
    prev: TextLine | None = None
    for line in lines:
        if prev and line.y - prev.y > 1.8 * max(line.size, prev.size):
            out.append("")
        out.append(line.text)
        prev = line
    return "\n".join(out)


def chars_in_rect(chars: list[Char], rect: tuple[float, float, float, float]) -> str:
    x0, y0, x1, y1 = rect
    inside = [c for c in chars if x0 <= c.cx <= x1 and y0 <= c.cy <= y1]
    return " ".join(line.text for line in chars_to_lines(inside))
