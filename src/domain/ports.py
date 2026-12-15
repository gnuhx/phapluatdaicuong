"""Ports: what the use cases need from the outside world, one small Protocol per concern.

Adapters live in src/infrastructure (MongoDB stores, OpenAI embedder, file readers).
Each store owns one group of collections; `Stores` bundles them like a DbContext does in C#.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from src.domain.models import Chunk, Line, LoadedDocument, PreparedDocument, SearchHit
from src.domain.web import FetchedFile, WebPage


class Embedder(Protocol):
    tokens_used: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class ChunkStore(Protocol):
    """Read side of `chunks`: vector search and exact lookups."""

    def search(
        self, vector: list[float], k: int, filters: dict[str, Any] | None = None
    ) -> list[SearchHit]: ...

    def get_by_ids(self, ids: list[str]) -> list[Chunk]: ...

    def get_section(self, van_ban: str, labels: list[str]) -> list[Chunk]: ...

    def list_chunks(self, source: str) -> list[Chunk]: ...


class DocumentCatalog(Protocol):
    """`documents` + `manifest`: what is in the store and which file version was indexed."""

    def manifest(self, source: str) -> dict[str, Any] | None: ...

    def so_hieu_owner(self, so_hieu: str) -> str | None: ...

    def list_documents(self) -> list[dict[str, Any]]: ...

    def get_document(self, source: str) -> dict[str, Any] | None: ...

    def save_suggestions(self, source: str, suggestions: list[dict[str, Any]]) -> None: ...

    def all_suggestions(self) -> list[dict[str, Any]]: ...


class TaxonomyRepository(Protocol):
    """Approved groups per document type, the waiting list, and the review log."""

    def groups(self, loai_van_ban: str) -> list[str] | None: ...

    def save_groups(self, loai_van_ban: str, groups: list[str]) -> None: ...

    def add_pending_groups(self, loai_van_ban: str, groups: list[str], source: str) -> None: ...

    def pending_groups(self) -> list[dict[str, Any]]: ...

    def resolve_pending_group(self, loai_van_ban: str, group: str, approve: bool) -> None: ...

    def log_review(self, entry: dict[str, Any]) -> None: ...


class ImpactStore(Protocol):
    """Impact matrix (heatmap): `impacts` rows and one `impact_runs` row per file."""

    def save_impacts(self, source: str, run: dict[str, Any],
                     records: list[dict[str, Any]]) -> None: ...

    def impact_run(self, source: str) -> dict[str, Any] | None: ...

    def impacts(self, source: str) -> list[dict[str, Any]]: ...

    def impacts_for_chunks(self, ids: list[str]) -> list[dict[str, Any]]: ...


class PlanStore(Protocol):
    """Development map of a decision (Sprint 8): `plan_runs` (one row per file: hash, area,
    counts) and `plan_features` (one row per zone / road / focus / place, with its geometry)."""

    def save_plan(self, source: str, run: dict[str, Any],
                  features: list[dict[str, Any]]) -> None:
        """Replace the extracted items; keeps the geometry of items that keep their key."""
        ...

    def plan_run(self, source: str) -> dict[str, Any] | None: ...

    def plan_features(self, source: str) -> list[dict[str, Any]]: ...

    def set_geometry(self, source: str, key: str, geometry: dict[str, Any] | None,
                     nguon: str, extra: dict[str, Any] | None = None) -> None: ...

    def update_run(self, source: str, fields: dict[str, Any]) -> None: ...

    def delete_plan(self, source: str) -> None: ...


class GeocodeCache(Protocol):
    """Place-name lookups already paid for (collection `geocode_cache`). A cached None means
    "searched, nothing found": it is not searched again either."""

    def get(self, key: str) -> dict[str, Any] | None: ...

    def put(self, key: str, value: dict[str, Any]) -> None: ...


class Geocoder(Protocol):
    """Place name -> one point (VietMap Search v4 + Place v4, backend only).

    `accept` sees the text of each hit, best first; the first accepted one is used. Returns
    None when nothing was found; raises GeocodeError when the service refuses (bad key, quota)
    or cannot be reached."""

    def geocode(self, text: str, focus: tuple[float, float] | None = None,
                accept: Callable[[str], bool] | None = None) -> dict[str, Any] | None: ...


class IngestWriter(Protocol):
    """Unit of Work for one indexed file: chunks, document row, manifest last (D-009)."""

    def replace_document(
        self, doc: PreparedDocument, vectors: list[list[float]], manifest: dict[str, Any]
    ) -> None: ...

    def delete_document(self, source: str) -> None:
        """Remove one file everywhere, manifest last; safe to call again (D-030)."""
        ...


class ConversationStore(Protocol):
    """Chat history (collection `conversations`): one record per thread."""

    def create(self, thread_id: str, title: str) -> None: ...

    def append(self, thread_id: str, message: dict[str, Any]) -> None: ...

    def get(self, thread_id: str) -> dict[str, Any] | None: ...

    def recent(self, limit: int = 30) -> list[dict[str, Any]]: ...

    def delete(self, thread_id: str) -> None: ...

    def delete_all(self) -> int:
        """Remove every conversation; returns how many were removed."""
        ...


class DocumentLookup(Protocol):
    """The four lookups behind every agent tool (DocumentService). Errors: DocumentError."""

    def list_documents(self) -> list[dict[str, Any]]: ...

    def search_documents(self, query: str, so_hieu: str | None = None,
                         loai_van_ban: str | None = None, linh_vuc: str | None = None,
                         k: int | None = None) -> list[dict[str, Any]] | dict[str, Any]: ...

    def get_section(self, so_hieu: str, path: str) -> dict[str, Any]: ...

    def get_related(self, so_hieu: str, path: str) -> dict[str, Any]: ...


class SourceFiles(Protocol):
    """Original uploaded files and what was derived from them on disk (OCR cache, S3 copy)."""

    def delete(self, source: str) -> list[str]:
        """Remove one file everywhere it is kept; returns what was removed. Idempotent."""
        ...

    def exists(self, name: str) -> bool: ...

    def save(self, name: str, data: bytes) -> str:
        """Write a new original file (bare name, no folders); returns its path."""
        ...


class IngestConfig(Protocol):
    """The settings ingestion needs. Settings satisfies it, so use cases never import it."""

    max_chars: int
    embed_model: str
    embed_dimensions: int
    suggestion_min_score: float


class DocumentReader(Protocol):
    """Turns a file into pages of lines and tables (PDF text layer, OCR, TXT, MD)."""

    @property
    def ocr_available(self) -> bool: ...

    def load(self, path: Path, ocr: bool = True) -> LoadedDocument: ...

    def file_hash(self, path: Path) -> str: ...


class TextSplitter(Protocol):
    """Chunker for documents that are not laws (FAQ, handbooks): no Điều to cut at."""

    def chunk(self, lines: list[Line], prefix: str, short_name: str,
              markdown: bool) -> list[Chunk]: ...


class WebSearchEngine(Protocol):
    """A web search service that also returns each page's text (Tavily now)."""

    def search(self, query: str, max_results: int,
               include_domains: list[str] | None = None) -> list[WebPage]: ...


class WebFetcher(Protocol):
    """Downloads one url (following redirects only to allowed hosts), at most `max_bytes`."""

    def fetch(self, url: str, max_bytes: int) -> FetchedFile: ...


class WebLookup(Protocol):
    """What the `web_search` tool calls (application/research/web.WebResearch)."""

    def search(self, query: str) -> dict[str, Any]: ...


@dataclass
class Stores:
    """Every store of one database, built once by the composition root (src/bootstrap.py)."""

    chunk_store: ChunkStore
    catalog: DocumentCatalog
    taxonomy_repo: TaxonomyRepository
    impact_store: ImpactStore
    ingest_writer: IngestWriter
    conversations: ConversationStore | None = None
    plan_store: PlanStore | None = None
    geocode_cache: GeocodeCache | None = None
