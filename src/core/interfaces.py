"""Ports. Adapters live in src/ingestion, src/retrieval and src/llm."""

from __future__ import annotations

from typing import Any, Protocol

from src.core.models import Chunk, PreparedDocument, SearchHit


class Embedder(Protocol):
    tokens_used: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class VectorRepository(Protocol):
    """Read side used by DocumentService and the agent. Knows nothing about the database."""

    def search(
        self, vector: list[float], k: int, filters: dict[str, Any] | None = None
    ) -> list[SearchHit]: ...

    def get_by_ids(self, ids: list[str]) -> list[Chunk]: ...

    def get_section(self, van_ban: str, labels: list[str]) -> list[Chunk]: ...

    def list_documents(self) -> list[dict[str, Any]]: ...


class ConversationStore(Protocol):
    """Chat history (collection `conversations`): one record per thread."""

    def create(self, thread_id: str, title: str) -> None: ...

    def append(self, thread_id: str, message: dict[str, Any]) -> None: ...

    def get(self, thread_id: str) -> dict[str, Any] | None: ...

    def recent(self, limit: int = 30) -> list[dict[str, Any]]: ...

    def delete(self, thread_id: str) -> None: ...


class ChunkRepository(Protocol):
    """Write side used by the ingest pipeline."""

    def manifest(self, source: str) -> dict[str, Any] | None: ...

    def so_hieu_owner(self, so_hieu: str) -> str | None: ...

    def replace_document(
        self, doc: PreparedDocument, vectors: list[list[float]], manifest: dict[str, Any]
    ) -> None: ...

    def search(
        self, vector: list[float], k: int, filters: dict[str, Any] | None = None
    ) -> list[SearchHit]: ...

    def save_suggestions(self, source: str, suggestions: list[dict[str, Any]]) -> None: ...

    def groups(self, loai_van_ban: str) -> list[str] | None: ...

    def save_groups(self, loai_van_ban: str, groups: list[str]) -> None: ...

    def add_pending_groups(self, loai_van_ban: str, groups: list[str], source: str) -> None: ...

    def pending_groups(self) -> list[dict[str, Any]]: ...

    def resolve_pending_group(self, loai_van_ban: str, group: str, approve: bool) -> None: ...

    def log_review(self, entry: dict[str, Any]) -> None: ...
