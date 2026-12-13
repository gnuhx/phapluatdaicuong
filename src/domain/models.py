"""Domain models. No langchain, no pymongo."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SUPPORTED = {".pdf", ".txt", ".md"}  # file kinds the system can read


@dataclass
class Line:
    text: str
    page: int = 1
    notes: list[int] = field(default_factory=list)  # footnote numbers removed from this line


@dataclass
class Cell:
    rect: tuple[float, float, float, float]
    text: str
    unsure: str = ""  # readings that disagreed, e.g. "13,53 / 13,33"


@dataclass
class PageContent:
    number: int
    lines: list[Line] = field(default_factory=list)
    tables: list[list[Cell]] = field(default_factory=list)
    quality: float = 1.0
    needs_ocr: bool = False
    ocr: bool = False


@dataclass
class LoadedDocument:
    source: str
    sha256: str
    kind: str  # pdf | md | txt
    pages: list[PageContent]

    @property
    def pages_needing_ocr(self) -> list[int]:
        return [p.number for p in self.pages if p.needs_ocr and not p.ocr]


@dataclass
class DocumentMeta:
    ten: str
    loai_van_ban: str = "KHÁC"
    so_hieu: str | None = None
    ngay_ban_hanh: str | None = None  # ISO date
    co_quan: str | None = None
    linh_vuc: str | None = None
    con_hieu_luc: bool = True


@dataclass
class Dropped:
    """Text removed by the cleaner, kept for the Chunk inspector."""

    reason: str
    text: str
    page: int


@dataclass
class Appendix:
    number: str
    title: str
    lines: list[Line] = field(default_factory=list)
    tables: list[tuple[int, list[Cell]]] = field(default_factory=list)  # (page, cells)


@dataclass
class Chunk:
    id: str
    text: str
    metadata: dict[str, Any]


@dataclass
class PreparedDocument:
    """Everything known about a file before any money is spent on embedding."""

    source: str
    sha256: str
    meta: DocumentMeta
    chunks: list[Chunk]
    dropped: list[Dropped] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    toc: list[dict[str, str]] = field(default_factory=list)
    page_count: int = 1


@dataclass
class IngestResult:
    source: str
    status: str  # indexed | skipped | preview
    chunks: int = 0
    tokens: int = 0
    warnings: list[str] = field(default_factory=list)


@dataclass
class SearchHit:
    chunk: Chunk
    score: float
