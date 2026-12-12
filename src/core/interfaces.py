"""Ports. Adapters live in src/ingestion, src/retrieval and src/llm."""

from __future__ import annotations

from typing import Any, Protocol

from src.core.models import PreparedDocument, SearchHit


class Embedder(Protocol):
    tokens_used: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class ChunkRepository(Protocol):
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
