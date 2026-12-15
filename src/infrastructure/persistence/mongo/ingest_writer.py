"""Writes (or removes) one indexed file across its collections, in a safe order.

A small Unit of Work (D-009): new chunks first, then stale chunks of the old version are
deleted (no orphans), then the document row, and the manifest LAST. If anything fails midway
the manifest still holds the old hash, so the next run indexes the file again.

Deleting goes the same way round (D-030): chunks first, so search and get_section stop
finding the file at once; then impacts, map data, the waiting groups' sources, the document row, and
the manifest LAST. A failure midway leaves the file listed, so deleting again finishes it;
every step is a no-op when there is nothing left.
"""

from __future__ import annotations

from typing import Any, Protocol

from src.domain.models import Chunk, PreparedDocument


class ChunkWriter(Protocol):
    def upsert(self, chunks: list[Chunk], vectors: list[list[float]]) -> None: ...

    def delete_stale(self, source: str, keep_ids: list[str]) -> None: ...

    def delete_source(self, source: str) -> None: ...


class CatalogWriter(Protocol):
    def upsert_document(self, doc: PreparedDocument, indexed_at: str | None) -> None: ...

    def save_manifest(self, source: str, manifest: dict[str, Any]) -> None: ...

    def delete_document(self, source: str) -> None: ...

    def delete_manifest(self, source: str) -> None: ...


class ImpactWriter(Protocol):
    def delete_impacts(self, source: str) -> None: ...


class PlanWriter(Protocol):
    def delete_plan(self, source: str) -> None: ...


class PendingWriter(Protocol):
    def forget_source(self, source: str) -> None: ...


class MongoIngestWriter:
    def __init__(self, chunks: ChunkWriter, catalog: CatalogWriter,
                 impacts: ImpactWriter, taxonomy: PendingWriter,
                 plans: PlanWriter | None = None):
        self.chunks, self.catalog = chunks, catalog
        self.impacts, self.taxonomy, self.plans = impacts, taxonomy, plans

    def replace_document(self, doc: PreparedDocument, vectors: list[list[float]],
                         manifest: dict[str, Any]) -> None:
        self.chunks.upsert(doc.chunks, vectors)
        self.chunks.delete_stale(doc.source, [c.id for c in doc.chunks])
        self.catalog.upsert_document(doc, manifest.get("indexed_at"))
        self.catalog.save_manifest(doc.source, manifest)  # last: see module docstring

    def delete_document(self, source: str) -> None:
        self.chunks.delete_source(source)  # first: nothing can be found or cited any more
        self.impacts.delete_impacts(source)
        if self.plans is not None:
            self.plans.delete_plan(source)
        self.taxonomy.forget_source(source)
        self.catalog.delete_document(source)
        self.catalog.delete_manifest(source)  # last: see module docstring
