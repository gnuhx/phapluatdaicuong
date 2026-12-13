"""Read PDF / TXT / MD into pages of clean lines and tables."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pymupdf

from src.domain.legal.quality import THRESHOLD, text_quality
from src.domain.models import SUPPORTED, Cell, Line, LoadedDocument, PageContent
from src.infrastructure.documents.ocr import OcrEngine
from src.infrastructure.documents.text_layout import (
    chars_in_rect,
    chars_to_lines,
    lines_to_text,
    page_chars,
)


class UnsupportedFile(ValueError):
    pass


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path, ocr: OcrEngine | None = None) -> LoadedDocument:
    """Pass an OcrEngine to OCR bad pages; without one they are only flagged `needs_ocr`."""
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED:
        raise UnsupportedFile(f"Chỉ hỗ trợ PDF, TXT, MD (nhận được {suffix or 'file không đuôi'}).")
    sha = file_hash(path)
    if suffix != ".pdf":
        text = path.read_text(encoding="utf-8-sig")
        page = PageContent(1, [Line(x.rstrip(), 1) for x in text.splitlines()])
        return LoadedDocument(path.name, sha, suffix[1:], [page])
    with pymupdf.open(path) as pdf:
        pages = [_pdf_page(p, ocr) for p in pdf]
    return LoadedDocument(path.name, sha, "pdf", pages)


def _pdf_page(page: pymupdf.Page, ocr: OcrEngine | None) -> PageContent:
    number = page.number + 1
    chars = page_chars(page)
    text = lines_to_text(chars_to_lines(chars))
    quality = text_quality(text)
    has_scan = any(i[2] * i[3] > 500_000 for i in page.get_images())
    needs_ocr = has_scan and (quality < THRESHOLD or len(text) < 100)
    if needs_ocr and ocr:
        lines, tables = ocr.read(page)
        text = lines_to_text(lines)
        return PageContent(number, _to_lines(text, number), tables, text_quality(text), True, True)
    if needs_ocr:
        return PageContent(number, _to_lines(text, number), [], quality, True, False)

    tables: list[list[Cell]] = []
    # A ruled table needs several drawn lines; skipping other pages is much faster.
    found = page.find_tables().tables if len(page.get_drawings()) >= 4 else []
    for tab in found:
        rects = [tuple(c) for row in tab.rows for c in row.cells if c]
        if len(rects) < 4 or tab.col_count < 2:
            continue
        x0, y0, x1, y1 = tab.bbox
        x1 += 10  # text often overflows the last column by a few points
        rects = [(a, b, x1 if tab.bbox[2] - c < 2 else c, d) for a, b, c, d in rects]
        tables.append([Cell(r, chars_in_rect(chars, r)) for r in rects])
        chars = [c for c in chars if not (x0 <= c.cx <= x1 and y0 <= c.cy <= y1)]
    text = lines_to_text(chars_to_lines(chars))
    return PageContent(number, _to_lines(text, number), tables, quality, False, False)


def _to_lines(text: str, page: int) -> list[Line]:
    return [Line(x, page) for x in text.split("\n")] if text else []
