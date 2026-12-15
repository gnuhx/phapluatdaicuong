"""Development-orientation map of a planning decision: what goes where, and when (Sprint 8).

The LLM lists the spatial items a decision names (zones, roads, development focuses, place
names) with the phase they belong to. Code then checks what the model cannot be trusted with,
the same way as the impact matrix (D-026):
- chunk_id must be one of the passages it was shown;
- `trich` must really be in that passage (accents, spacing, punctuation ignored, >= 12 chars).
An item that fails is dropped, never downgraded: a map draws things as facts, and an invented
road drawn across someone's land does more harm than a missing one.

Scale figures (area, population per milestone, land-use table) never come from the LLM: they
are read back from the chunks here and in land_use.py.

Every item carries `nguon`, the source of its position:
- `van_ban`: named in the text, no position yet (listed, never drawn);
- `geocode`: a point found by searching its name (drawn as "vị trí ước lượng");
- `so_hoa`: a boundary digitised from the planning drawings, loaded by an admin.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field

from src.domain.legal.land_use import TwoPeriodTable, find_tables, parse_number
from src.domain.models import Chunk
from src.domain.text import fold, quote_found

KINDS = {"phan_khu": "Phân khu", "duong": "Tuyến đường", "trong_tam": "Trọng tâm phát triển",
         "dia_danh": "Địa danh"}
PHASES = ["hien_trang", "2030", "2050"]
PHASE_LABEL = {"hien_trang": "Hiện trạng", "2030": "Đến 2030", "2050": "Đến 2050"}
ROAD_STATES = {"hien_trang": "Đường hiện trạng", "mo_moi": "Đường mở mới",
               "nang_cap": "Đường nâng cấp"}
FUNCTIONS = {"do_thi": "Đô thị, dân cư", "du_lich": "Du lịch, dịch vụ",
             "cay_xanh": "Cây xanh, mặt nước", "ha_tang": "Hạ tầng, logistics",
             "nong_nghiep": "Nông nghiệp", "khac": "Khác"}
SOURCES = ("van_ban", "geocode", "so_hoa")


class PlanItem(BaseModel):
    loai: Literal["phan_khu", "duong", "trong_tam", "dia_danh"]
    ten: str = Field(description="Tên đúng như văn bản ghi, vd 'Khu vực 1 - Lõi đô thị trung tâm'")
    chuc_nang: Literal["do_thi", "du_lich", "cay_xanh", "ha_tang", "nong_nghiep", "khac"] = Field(
        description="Chức năng chính (phân khu, trọng tâm); 'khac' nếu không rõ")
    trang_thai: Literal["hien_trang", "mo_moi", "nang_cap", ""] = Field(
        description="Chỉ cho tuyến đường: hiện trạng / mở mới / nâng cấp; rỗng với loại khác")
    giai_doan: Literal["hien_trang", "2030", "2050"] = Field(
        description="Mốc văn bản gắn cho mục này; không ghi rõ thì 'hien_trang' cho cái đang "
                    "có, '2050' cho cái quy hoạch")
    dia_danh: list[str] = Field(description="Phường/xã, khu vực văn bản nêu cho mục này")
    chunk_id: str = Field(description="id của đoạn, chép đúng thuộc tính id trong <doan>")
    trich: str = Field(description="Câu chép nguyên văn từ đoạn làm bằng chứng (dưới 200 ký tự)")
    mo_ta: str = Field(description="Một câu ngắn: định hướng của mục này")


class PlanItemList(BaseModel):
    pham_vi: str = Field(description="Khu vực của quyết định (tỉnh, phường/xã), rỗng nếu đoạn "
                                     "không nêu")
    items: list[PlanItem]


@dataclass
class PlanRun:
    features: list[dict[str, Any]]
    pham_vi: str = ""
    batches: int = 0
    failed_batches: int = 0
    dropped: int = 0  # wrong chunk_id or quote not in the passage
    places: list[str] = field(default_factory=list)  # distinct place names, for geocoding


def feature_key(loai: str, ten: str) -> str:
    """Stable id of an item inside one document: kind + folded name."""
    return f"{loai}:{' '.join(re.sub(r'[^0-9a-z ]+', ' ', fold(ten)).split())}"


def clean_plan(items: list[PlanItem], batch: list[Chunk], run: PlanRun) -> list[dict[str, Any]]:
    by_id = {c.id: c for c in batch}
    out = []
    for item in items:
        chunk = by_id.get(item.chunk_id.strip())
        name = " ".join(item.ten.split())
        if chunk is None or not name or not quote_found(item.trich, chunk.text):
            run.dropped += 1
            continue
        places = [" ".join(p.split()) for p in item.dia_danh if p.strip()]
        for p in places:
            if p not in run.places:
                run.places.append(p)
        out.append({
            "key": feature_key(item.loai, name), "loai": item.loai, "ten": name,
            "chuc_nang": item.chuc_nang if item.loai in ("phan_khu", "trong_tam") else "",
            "trang_thai": (item.trang_thai or "hien_trang") if item.loai == "duong" else "",
            "giai_doan": item.giai_doan, "dia_danh": places, "chunk_id": chunk.id,
            "vi_tri": " > ".join(chunk.metadata.get("path", [])),
            "trich": item.trich.strip(), "mo_ta": item.mo_ta.strip(),
            "nguon": "van_ban", "geometry": None,
        })
    return out


def dedupe_plan(features: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One item per (kind, name): the first passage that names it is its evidence; later
    passages may only add place names and move a planned phase earlier."""
    best: dict[str, dict[str, Any]] = {}
    for f in features:
        old = best.get(f["key"])
        if old is None:
            best[f["key"]] = dict(f)
            continue
        old["dia_danh"] += [p for p in f["dia_danh"] if p not in old["dia_danh"]]
        if PHASES.index(f["giai_doan"]) < PHASES.index(old["giai_doan"]):
            old["giai_doan"] = f["giai_doan"]
    return list(best.values())


# ---- scale figures, read from the text and the tables (no LLM) ------------------------------

POPULATION = re.compile(r"(?:hi[eệ]n tr[aạ]ng\s+)?n[aă]m\s+(20\d\d)\s+kho[aả]ng\s+([\d.,]+)\s+"
                        r"ng[uư][oờ]i", re.IGNORECASE)
TOTAL_AREA = re.compile(r"quy m[oô] di[eệ]n t[ií]ch[^:]*:\s*kho[aả]ng\s+([\d.,]+)\s*ha",
                        re.IGNORECASE)


def population(chunks: list[Chunk]) -> dict[str, Any] | None:
    """'Quy mô dân số: Hiện trạng năm 2025 khoảng 332.709 người; đến năm 2030 khoảng ...'.

    Only the first sentence after the heading: the bracket that follows counts tourists."""
    for c in chunks:
        text = " ".join(c.text.split())
        at = fold(text).find("quy mo dan so:")
        if at < 0:
            continue
        sentence = re.split(r"[(\n]|\.\s", text[at:], maxsplit=1)[0]
        years = {}
        for m in POPULATION.finditer(sentence):
            value = parse_number(m.group(2).rstrip(".,"))
            if value is not None:
                years[m.group(1)] = int(value)
        if years:
            return {"nam": years, "chunk_id": c.id,
                    "can_cu": " > ".join(c.metadata.get("path", []))}
    return None


def total_area(chunks: list[Chunk], tables: list[TwoPeriodTable]) -> dict[str, Any] | None:
    for t in tables:
        for r in t.rows:
            if r.level == "total" and r.area[0] is not None:
                return {"gia_tri": r.area[0], "don_vi": "ha", "chunk_id": t.chunk_ids[0],
                        "can_cu": f"Phụ lục {t.phu_luc}" if t.phu_luc else t.title,
                        "ocr": t.ocr}
    for c in chunks:
        m = TOTAL_AREA.search(" ".join(c.text.split()))
        if m and (value := parse_number(m.group(1).rstrip(".,"))) is not None:
            return {"gia_tri": value, "don_vi": "ha", "chunk_id": c.id,
                    "can_cu": " > ".join(c.metadata.get("path", [])), "ocr": False}
    return None


def land_rows(tables: list[TwoPeriodTable]) -> list[dict[str, Any]]:
    """Zone-level rows ("Khu ...") of the first 2-year table, plus green space for the panel."""
    if not tables:
        return []
    t = tables[0]
    picked = [r for r in t.rows if r.level == "group"]
    picked += [r for r in t.rows if r.level == "item" and "cay xanh" in fold(r.name)][:1]
    picked += [r for r in t.rows if r.level == "item" and "du lich" in fold(r.name)][:1]
    return [{"ten": r.name, "nam": t.years, "gia_tri": r.area,
             "can_cu": f"Phụ lục {t.phu_luc}" if t.phu_luc else t.title,
             "ocr": "; ".join(r.unsure) if r.unsure else ("Đọc từ bản scan" if t.ocr else "")}
            for r in picked if None not in r.area]


def figures(chunks: list[Chunk]) -> dict[str, Any]:
    """Scale numbers straight from the document: no LLM, recomputed on every read."""
    tables = find_tables(chunks)
    return {"tong_dien_tich": total_area(chunks, tables), "dan_so": population(chunks),
            "dat": land_rows(tables)}
