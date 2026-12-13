"""Impact matrix, computed once per document version: who is affected, where, for better or worse.

For every passage the LLM lists impacts on the approved groups (taxonomy, checkpoint ③).
Code then checks what the model cannot be trusted with:
- chunk_id must be one of the passages it was shown;
- group names must be in the approved list (unknown ones go to the "new groups" queue);
- `nguon: van_ban` needs a quote that really is in the passage, otherwise it becomes
  `nhan_dinh` (AI reasoning, drawn with a dashed border).
Answers later only look the matrix up (application/documents/charts.py): no extra LLM call per
question. This module holds the pure rules; the LLM run is application/ingestion/impacts.py.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field

from src.domain.models import Chunk
from src.domain.text import fold

BATCH_CHARS = 8000  # passages per LLM call; one Điều or one appendix usually fits
MIN_QUOTE = 12  # shorter quotes prove nothing
SKIP_KINDS = {"mo_dau"}  # preamble: legal bases, no impact on anyone

# Columns for documents without chapters. A planning decision is read by land-use item.
PLANNING_ITEMS = ["Đất ở, dân dụng", "Cây xanh, không gian công cộng", "Du lịch, dịch vụ",
                  "Nông, lâm nghiệp", "Giao thông, hạ tầng", "Công nghiệp, kinh tế",
                  "Hạ tầng xã hội (y tế, giáo dục)", "Bảo tồn, môi trường",
                  "Tổ chức thực hiện"]

class ImpactItem(BaseModel):
    chunk_id: str = Field(description="id của đoạn, chép đúng thuộc tính id trong <doan>")
    doi_tuong: list[str] = Field(description="Các nhóm chịu tác động, đúng tên trong danh sách")
    hang_muc: str = Field(description="Hạng mục (theo hướng dẫn), hoặc chuỗi rỗng")
    tac_dong: Literal["co_loi", "bat_loi", "ca_hai"]
    nguon: Literal["van_ban", "nhan_dinh"]
    trich: str = Field(description="Câu chép nguyên văn từ đoạn khi nguon=van_ban, rỗng nếu không")
    giai_thich: str = Field(description="Một câu ngắn nói tác động là gì")


class ImpactList(BaseModel):
    items: list[ImpactItem]


@dataclass
class Columns:
    """Heatmap columns. `by_chapter`: taken from the passage path, the LLM does not choose."""

    labels: list[str]
    by_chapter: bool


@dataclass
class ImpactRun:
    records: list[dict[str, Any]]
    columns: list[str]
    groups: list[str]
    unknown_groups: list[str] = field(default_factory=list)
    batches: int = 0
    failed_batches: int = 0
    dropped: int = 0  # wrong chunk_id or hang_muc
    downgraded: int = 0  # van_ban without a matching quote -> nhan_dinh


def chapter_of(chunk: Chunk) -> str | None:
    return next((p for p in chunk.metadata.get("path", []) if p.startswith("Chương")), None)


def columns_for(chunks: list[Chunk]) -> Columns:
    chapters: list[str] = []
    for c in chunks:
        ch = chapter_of(c)
        if ch and ch not in chapters:
            chapters.append(ch)
    if chapters:
        return Columns(chapters, by_chapter=True)
    return Columns(PLANNING_ITEMS, by_chapter=False)


def usable(chunks: list[Chunk]) -> list[Chunk]:
    return [c for c in chunks if c.metadata.get("kind") not in SKIP_KINDS]


def unit_of(chunk: Chunk) -> str:
    """One LLM call covers one Điều / one appendix (split further if too long)."""
    path = chunk.metadata.get("path") or [chunk.id]
    return next((p for p in path if p.startswith(("Điều", "Phụ lục"))), path[0])


def batches(chunks: list[Chunk], limit: int = BATCH_CHARS) -> list[list[Chunk]]:
    out: list[list[Chunk]] = []
    unit, size = None, 0
    for c in chunks:
        u = unit_of(c)
        if not out or u != unit or size + len(c.text) > limit:
            out.append([])
            unit, size = u, 0
        out[-1].append(c)
        size += len(c.text)
    return out


def _squash(text: str) -> str:
    return re.sub(r"[\W_]+", " ", fold(text)).strip()


def quote_found(quote: str, text: str) -> bool:
    """The quote is in the passage, ignoring case, accents, spacing and punctuation."""
    q = _squash(quote)
    return len(q) >= MIN_QUOTE and q in _squash(text)


def clean(items: list[ImpactItem], batch: list[Chunk], groups: list[str], columns: Columns,
          run: ImpactRun) -> list[dict[str, Any]]:
    by_id = {c.id: c for c in batch}
    known = {fold(g): g for g in groups}
    known_cols = {fold(c): c for c in columns.labels}
    out = []
    for item in items:
        chunk = by_id.get(item.chunk_id.strip())
        if chunk is None:
            run.dropped += 1
            continue
        hang_muc = (chapter_of(chunk) if columns.by_chapter
                    else known_cols.get(fold(item.hang_muc.strip())))
        if not hang_muc:
            run.dropped += 1
            continue
        nguon, quote = item.nguon, item.trich.strip()
        if nguon == "van_ban" and not quote_found(quote, chunk.text):
            nguon = "nhan_dinh"
            run.downgraded += 1
        for name in item.doi_tuong:
            group = known.get(fold(" ".join(name.split())))
            if group is None:
                if name.strip() and name.strip() not in run.unknown_groups:
                    run.unknown_groups.append(name.strip())
                continue
            out.append({"chunk_id": chunk.id, "vi_tri": " > ".join(chunk.metadata.get("path", [])),
                        "doi_tuong": group, "hang_muc": hang_muc, "tac_dong": item.tac_dong,
                        "nguon": nguon, "trich": quote if nguon == "van_ban" else "",
                        "giai_thich": item.giai_thich.strip()})
    return out


def dedupe(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One record per (passage, group, column); a quoted one beats a reasoned one."""
    best: dict[tuple, dict[str, Any]] = {}
    for r in records:
        key = (r["chunk_id"], r["doi_tuong"], r["hang_muc"])
        if key not in best or (r["nguon"] == "van_ban" and best[key]["nguon"] != "van_ban"):
            best[key] = r
    return list(best.values())
