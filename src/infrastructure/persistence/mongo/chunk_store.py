"""Collection `chunks`: text + embedding + metadata. Vector search and exact lookups."""

from __future__ import annotations

import re
from typing import Any

from pymongo import ReplaceOne

from src.domain.models import Chunk, SearchHit
from src.infrastructure.persistence.mongo.context import VECTOR_INDEX, MongoContext


class MongoChunkStore:
    def __init__(self, ctx: MongoContext):
        self.col = ctx.db.chunks

    # ---- read (ChunkStore port) -------------------------------------------------

    def search(self, vector: list[float], k: int,
               filters: dict[str, Any] | None = None) -> list[SearchHit]:
        stage: dict[str, Any] = {"index": VECTOR_INDEX, "path": "embedding",
                                 "queryVector": vector, "numCandidates": max(100, k * 20),
                                 "limit": k}
        if filters:
            stage["filter"] = {f"metadata.{key}": value for key, value in filters.items()}
        rows = self.col.aggregate([
            {"$vectorSearch": stage},
            {"$project": {"text": 1, "metadata": 1, "score": {"$meta": "vectorSearchScore"}}},
        ])
        return [SearchHit(Chunk(r["_id"], r["text"], r["metadata"]), r["score"]) for r in rows]

    def get_by_ids(self, ids: list[str]) -> list[Chunk]:
        rows = self.col.find({"_id": {"$in": list(ids)}}, {"embedding": 0})
        return [Chunk(r["_id"], r["text"], r["metadata"]) for r in rows]

    def get_section(self, van_ban: str, labels: list[str]) -> list[Chunk]:
        """Chunks of one document whose path contains every label, in reading order.

        van_ban is a so_hieu ("100/2015/QH13") or, for documents without one, the file name.
        labels are exact path labels: ["Điều 12", "Khoản 2"], ["Phụ lục 02"].
        """
        query: dict[str, Any] = {"$or": [{"metadata.so_hieu": van_ban},
                                         {"metadata.source": van_ban}]}
        if labels:
            query["metadata.path"] = {"$all": list(labels)}
        rows = self.col.find(query, {"embedding": 0})
        return sorted((Chunk(r["_id"], r["text"], r["metadata"]) for r in rows),
                      key=lambda c: natural(c.id))

    def list_chunks(self, source: str) -> list[Chunk]:
        """Every chunk of one document in reading order, without embeddings (inspector)."""
        rows = self.col.find({"metadata.source": source}, {"embedding": 0})
        return sorted((Chunk(r["_id"], r["text"], r["metadata"]) for r in rows),
                      key=lambda c: natural(c.id))

    # ---- write (used by MongoIngestWriter only) ------------------------------------

    def upsert(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        self.col.bulk_write([
            ReplaceOne({"_id": c.id}, {"_id": c.id, "text": c.text, "embedding": v,
                                       "metadata": c.metadata}, upsert=True)
            for c, v in zip(chunks, vectors, strict=True)
        ])

    def delete_stale(self, source: str, keep_ids: list[str]) -> None:
        """Chunks of an older version of the file that the new version no longer has."""
        self.col.delete_many({"metadata.source": source, "_id": {"$nin": keep_ids}})

    def delete_source(self, source: str) -> None:
        """Every chunk of one file (document deletion)."""
        self.col.delete_many({"metadata.source": source})


def natural(text: str) -> list:
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", text)]
