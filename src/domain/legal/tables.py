"""Turn loose table cells (rectangles + text) into a header row and data rows."""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.domain.models import Cell

TOLERANCE = 7.0  # points; scans are slightly skewed
# A Vietnamese number as printed: 1.234,56 or 1234,5. The OCR adapter votes with it too.
NUMBER = re.compile(r"^\d{1,3}(?:\.\d{3})*(?:,\d{1,3})?$|^\d+(?:,\d{1,3})?$")


@dataclass
class TableData:
    page: int
    header: list[str]
    rows: list[list[str]]
    unsure: list[list[str]]  # per row: doubtful numbers, human readable


def _edges(values: list[float]) -> list[float]:
    out: list[float] = []
    for v in sorted(values):
        if not out or v - out[-1] > TOLERANCE:
            out.append(v)
    return out


def _index(edges: list[float], value: float) -> int:
    return min(range(len(edges)), key=lambda i: abs(edges[i] - value))


def build_table(cells: list[Cell], page: int) -> TableData | None:
    if len(cells) < 4:
        return None
    xs = _edges([c.rect[0] for c in cells])
    ys = _edges([c.rect[1] for c in cells])
    right = [*xs[1:], max(c.rect[2] for c in cells)]
    if len(xs) < 2:
        return None
    grid: list[list[str]] = [[""] * len(xs) for _ in ys]
    flags: list[list[str]] = [[] for _ in ys]
    spans: list[tuple[int, int, int, str]] = []  # row, first col, last col, text
    for cell in cells:
        r, c0 = _index(ys, cell.rect[1]), _index(xs, cell.rect[0])
        c1 = max(c0, _index(right, cell.rect[2]))
        if grid[r][c0]:
            grid[r][c0] += " " + cell.text
        else:
            grid[r][c0] = cell.text
        if c1 > c0 and cell.text:
            spans.append((r, c0, c1, cell.text))
        if cell.unsure:
            flags[r].append(cell.unsure)

    _fix_row_numbers(grid)
    n_head = _header_rows(grid)
    header = []
    for col in range(len(xs)):
        parts = []
        for r in range(n_head):
            spanning = (t for sr, a, b, t in spans if sr == r and a < col <= b)
            text = grid[r][col] or next(spanning, "")
            if text and text not in parts:
                parts.append(text)
        header.append(_fix_units(" - ".join(parts)))
    rows, unsure = [], []
    for r in range(n_head, len(ys)):
        row = grid[r]
        if not any(row):
            continue
        name = next((c for c in row[1:] if c and not NUMBER.match(c)), row[0])
        rows.append(row)
        unsure.append([f"{name}: {f}" for f in flags[r]])
    # A tall cell shares its row with several short ones: fold nameless rows into the one above.
    merged: list[list[str]] = []
    merged_unsure: list[list[str]] = []
    for row, flag in zip(rows, unsure, strict=True):
        if merged and not row[0] and not row[1] and any(row):
            merged[-1] = [f"{a} {b}".strip() if b else a for a, b in zip(merged[-1], row,
                                                                         strict=True)]
            merged_unsure[-1] = merged_unsure[-1] + flag
        else:
            merged.append(list(row))
            merged_unsure.append(flag)
    return TableData(page, header, merged, merged_unsure) if merged else None


def _fix_row_numbers(grid: list[list[str]]) -> None:
    """OCR reads the row number 1 as I or l. The neighbours tell which one it is."""
    col = [row[0].strip() for row in grid]
    romans = ["I", "II", "III", "IV", "V", "VI", "VII"]
    last_roman = 0
    for r, value in enumerate(col):
        following = next((v for v in col[r + 1:] if v), "")
        if not value:
            continue
        if re.fullmatch(r"[IHil]{2,3}", value) and last_roman and value != "lI":
            value = romans[min(last_roman, 6)]
        elif value in ("I", "l", "|", "i"):
            value = "1" if following in ("2", "2.") else "I"
        elif re.fullmatch(r"[Il\d]{2}", value) and re.search(r"[\dl]", value):
            value = re.sub(r"[Il]", "1", value)
        if value in romans:
            last_roman = romans.index(value) + 1
        col[r] = grid[r][0] = value


def _header_rows(grid: list[list[str]]) -> int:
    for r, row in enumerate(grid):
        if r == 0:
            continue
        first = row[0].strip()
        filled = [c for c in row if c.strip()]
        section = len(filled) <= 2 and any(c.strip() for c in row[:2])
        if (re.fullmatch(r"[IVX]{1,4}|[A-Z]|\d{1,2}", first) or section
                or any(NUMBER.match(c) and "," in c for c in row)
                or sum(bool(re.match(r"^\d{1,3}(\.\d{3})+", c)) for c in row)):
            return r
    return 1


def _fix_units(text: str) -> str:
    return re.sub(r"\((?:t|rn|n|1?2?2)/n ?[g9]\)|\((?:t2|122)/n ?[g9]\)", "(m2/người)", text)
