"""Numbers already printed in a document: a table that compares two planning years.

QĐ 5400 Phụ lục 02 ("Bảng cân bằng quy hoạch sử dụng đất") gives, for every land type, the
area (ha), the share (%) and sometimes m²/person for 2030 and for 2050. The table chunks keep
the column header and one row per line ("TT | name | v1 | v2 ..."), so the chart is read back
from the chunks: no LLM, no second copy of the data.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from src.domain.models import Chunk
from src.domain.text import fold

YEAR = re.compile(r"\b(20\d\d)\b")
NUMBER = re.compile(r"^-?\d{1,3}(?:\.\d{3})+(?:,\d+)?$|^-?\d+(?:,\d+)?$")
SCAN_NOTE = "(Số đọc từ bản scan"
# OCR misreads of "Đất"/"Tổng" seen in the scanned appendix. Only whole words, only these.
OCR_WORDS = [(re.compile(r"\b(?:Đât|Đát|Đái|Đắt)\b"), "Đất"), (re.compile(r"\bđắt\b"), "đất"),
             (re.compile(r"\bTông\b"), "Tổng")]


@dataclass
class Row:
    tt: str
    name: str
    level: str  # total | group | item | sub
    group: str  # the "Khu ..." row this one belongs to ("" for total/group rows)
    area: list[float | None]  # ha, one value per year
    share: list[float | None]  # %
    per_person: list[float | None]  # m²/người
    unsure: list[str] = field(default_factory=list)  # readings that disagreed (OCR)


@dataclass
class TwoPeriodTable:
    title: str
    phu_luc: str | None
    years: list[str]
    rows: list[Row]
    chunk_ids: list[str]
    ocr: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_number(text: str) -> float | None:
    """Vietnamese format: '4.763,53' -> 4763.53. Anything else -> None."""
    text = text.strip()
    if not NUMBER.match(text):
        return None
    return float(text.replace(".", "").replace(",", "."))


def clean_name(name: str) -> str:
    name = " ".join(name.split())
    for pattern, good in OCR_WORDS:
        name = pattern.sub(good, name)
    return name


def _columns(header: list[str]) -> tuple[list[str], dict[str, dict[str, int]]] | None:
    """Years in header order and, per year, the column of area / share / per person."""
    years: list[str] = []
    cols: dict[str, dict[str, int]] = {}
    for i, text in enumerate(header):
        found = YEAR.findall(text)
        if len(set(found)) != 1:
            continue
        year, f = found[0], fold(text)
        if "nguoi" in f:
            kind = "per_person"
        elif "%" in text or "ty le" in f:
            kind = "share"
        elif "(ha)" in f or "dien tich" in f:
            kind = "area"
        else:
            continue
        if year not in cols:
            years.append(year)
            cols[year] = {}
        cols[year].setdefault(kind, i)
    if len(years) != 2 or any("area" not in cols[y] for y in years):
        return None
    return years, cols


def _split(line: str, width: int) -> list[str]:
    cells = [c.strip() for c in line.split("|")]
    return (cells + [""] * width)[:width]


def _level(tt: str, name: str) -> str:
    f = fold(name)
    if f.startswith("tong"):
        return "total"
    if f.startswith("khu "):
        return "group"
    return "item" if tt.strip(" ._") else "sub"


def parse_table(chunks: list[Chunk]) -> TwoPeriodTable | None:
    """Chunks of one table, in reading order -> rows, or None if it is not a 2-year table."""
    if not chunks:
        return None
    lines = chunks[0].text.splitlines()
    header_line = next((x for x in lines if x.startswith("Cột: ")), None)
    if header_line is None:
        return None
    header = [h.strip() for h in header_line[len("Cột: "):].split("|")]
    found = _columns(header)
    if found is None:
        return None
    years, cols = found
    unsure: dict[str, list[str]] = {}
    for c in chunks:
        for note in c.metadata.get("so_lieu_can_kiem") or []:
            name, _, values = note.partition(": ")
            unsure.setdefault(fold(clean_name(name)), []).append(values)

    rows: list[Row] = []
    group = ""
    for c in chunks:
        for line in c.text.splitlines()[1:]:
            if line.startswith(("Cột: ", "Nhóm: ", SCAN_NOTE)) or "|" not in line:
                continue
            cells = _split(line, len(header))
            name = clean_name(cells[1])
            if not name or NUMBER.match(name):
                continue

            def values(kind: str, cells: list[str] = cells) -> list[float | None]:
                return [parse_number(cells[cols[y][kind]]) if kind in cols[y] else None
                        for y in years]

            level = _level(cells[0], name)
            if level == "group":
                group = name
            rows.append(Row(tt=cells[0], name=name, level=level,
                            group=group if level in ("item", "sub") else "",
                            area=values("area"), share=values("share"),
                            per_person=values("per_person"),
                            unsure=unsure.get(fold(name), [])))
    if not any(r.level == "item" for r in rows):
        return None
    m = chunks[0].metadata
    return TwoPeriodTable(title=m.get("tieu_de", ""), phu_luc=m.get("phu_luc"), years=years,
                          rows=rows, chunk_ids=[c.id for c in chunks],
                          ocr=any(c.metadata.get("ocr") for c in chunks))


def find_tables(chunks: list[Chunk]) -> list[TwoPeriodTable]:
    """Every 2-year table among the chunks of one document (grouped by appendix/title)."""
    groups: dict[str, list[Chunk]] = {}
    for c in chunks:
        if c.metadata.get("kind") == "table":
            key = c.metadata.get("phu_luc") or c.metadata.get("tieu_de", "")
            groups.setdefault(key, []).append(c)
    return [t for t in (parse_table(g) for g in groups.values()) if t]


def key_figures(table: TwoPeriodTable | dict[str, Any]) -> list[dict[str, Any]]:
    """Headline numbers for st.metric: total area, each zone's share, green space per person."""
    t = table if isinstance(table, dict) else table.to_dict()
    y1, y2 = t["years"]
    out = []
    for r in t["rows"]:
        if r["level"] == "total" and r["area"][0] is not None:
            out.append({"label": r["name"], "before": r["area"][0], "after": r["area"][1],
                        "unit": "ha", "years": [y1, y2]})
    for r in t["rows"]:
        if r["level"] == "group" and r["share"][0] is not None:
            out.append({"label": r["name"], "before": r["share"][0], "after": r["share"][1],
                        "unit": "%", "years": [y1, y2]})
    green = next((r for r in t["rows"] if "cay xanh" in fold(r["name"])
                  and r["per_person"][0] is not None), None)
    if green:
        out.append({"label": f"{green['name']} / người", "before": green["per_person"][0],
                    "after": green["per_person"][1], "unit": "m²", "years": [y1, y2]})
    return out


def vn(value: float | None, digits: int = 2) -> str:
    """4763.53 -> '4.763,53' (how the document prints it)."""
    if value is None:
        return "—"
    text = f"{value:,.{digits}f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")
