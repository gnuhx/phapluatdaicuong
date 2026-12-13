"""MongoDB Atlas adapter: every collection and every query lives here."""

from __future__ import annotations

import re
import time
from datetime import UTC, datetime
from typing import Any

from pymongo import MongoClient, ReplaceOne
from pymongo.errors import CollectionInvalid
from pymongo.operations import SearchIndexModel

from src.config.settings import Settings
from src.core.models import Chunk, PreparedDocument, SearchHit

VECTOR_INDEX = "chunks_vector"
FILTER_FIELDS = ["metadata.so_hieu", "metadata.loai_van_ban", "metadata.linh_vuc",
                 "metadata.con_hieu_luc", "metadata.source"]


class MongoVectorRepository:
    def __init__(self, db, dimensions: int):
        self.db, self.dimensions = db, dimensions

    @classmethod
    def connect(cls, settings: Settings) -> MongoVectorRepository:
        uri = settings.mongodb_uri
        if not uri or not uri.get_secret_value():
            from src.llm.factory import MissingConfig

            raise MissingConfig("Chưa có MONGODB_URI trong file .env.")
        client = MongoClient(uri.get_secret_value(), serverSelectionTimeoutMS=8000)
        return cls(client[settings.mongodb_db], settings.embed_dimensions)

    # ---- setup -----------------------------------------------------------------

    def ensure_indexes(self, wait_seconds: int = 0) -> None:
        """Create collections and indexes. Safe to call many times."""
        for name in ("documents", "chunks", "manifest", "conversations"):
            try:
                self.db.create_collection(name)
            except CollectionInvalid:
                pass  # already exists
        self.db.chunks.create_index([("metadata.so_hieu", 1), ("metadata.path", 1)])
        self.db.chunks.create_index("metadata.source")
        self.db.impacts.create_index("chunk_id")
        self.db.impacts.create_index("source")
        existing = {i["name"] for i in self.db.chunks.list_search_indexes()}
        if VECTOR_INDEX not in existing:
            fields = [{"type": "vector", "path": "embedding",
                       "numDimensions": self.dimensions, "similarity": "cosine"}]
            fields += [{"type": "filter", "path": f} for f in FILTER_FIELDS]
            self.db.chunks.create_search_index(SearchIndexModel(
                definition={"fields": fields}, name=VECTOR_INDEX, type="vectorSearch"))
        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            found = list(self.db.chunks.list_search_indexes(VECTOR_INDEX))
            if found and found[0].get("queryable"):
                return
            time.sleep(3)

    # ---- ingest ----------------------------------------------------------------

    def manifest(self, source: str) -> dict[str, Any] | None:
        return self.db.manifest.find_one({"_id": source})

    def so_hieu_owner(self, so_hieu: str) -> str | None:
        found = self.db.documents.find_one({"so_hieu": so_hieu}, {"_id": 1},
                                           sort=[("first_indexed_at", 1)])
        return found["_id"] if found else None

    def replace_document(self, doc: PreparedDocument, vectors: list[list[float]],
                         manifest: dict[str, Any]) -> None:
        """Write the new chunks, then delete leftovers of the old version (no orphans)."""
        self.db.chunks.bulk_write([
            ReplaceOne({"_id": c.id}, {"_id": c.id, "text": c.text, "embedding": v,
                                       "metadata": c.metadata}, upsert=True)
            for c, v in zip(doc.chunks, vectors, strict=True)
        ])
        self.db.chunks.delete_many({"metadata.source": doc.source,
                                    "_id": {"$nin": [c.id for c in doc.chunks]}})
        meta = doc.meta
        self.db.documents.update_one({"_id": doc.source}, {"$set": {
            "so_hieu": meta.so_hieu, "ten": meta.ten, "loai_van_ban": meta.loai_van_ban,
            "ngay_ban_hanh": meta.ngay_ban_hanh, "co_quan": meta.co_quan,
            "linh_vuc": meta.linh_vuc, "con_hieu_luc": meta.con_hieu_luc,
            "muc_luc": doc.toc, "so_trang": doc.page_count, "so_chunk": len(doc.chunks),
            "canh_bao": doc.warnings, "suggestions": [],
            "indexed_at": manifest.get("indexed_at"),
        }, "$setOnInsert": {"first_indexed_at": manifest.get("indexed_at")}}, upsert=True)
        # Manifest last: if anything above failed, the next run tries again.
        self.db.manifest.replace_one({"_id": doc.source}, {"_id": doc.source, **manifest},
                                     upsert=True)

    def save_suggestions(self, source: str, suggestions: list[dict[str, Any]]) -> None:
        self.db.documents.update_one({"_id": source}, {"$set": {"suggestions": suggestions}})

    # ---- read ------------------------------------------------------------------

    def search(self, vector: list[float], k: int,
               filters: dict[str, Any] | None = None) -> list[SearchHit]:
        stage: dict[str, Any] = {"index": VECTOR_INDEX, "path": "embedding",
                                 "queryVector": vector, "numCandidates": max(100, k * 20),
                                 "limit": k}
        if filters:
            stage["filter"] = {f"metadata.{key}": value for key, value in filters.items()}
        rows = self.db.chunks.aggregate([
            {"$vectorSearch": stage},
            {"$project": {"text": 1, "metadata": 1, "score": {"$meta": "vectorSearchScore"}}},
        ])
        return [SearchHit(Chunk(r["_id"], r["text"], r["metadata"]), r["score"]) for r in rows]

    # ---- read side (VectorRepository) -------------------------------------------

    def get_by_ids(self, ids: list[str]) -> list[Chunk]:
        rows = self.db.chunks.find({"_id": {"$in": list(ids)}}, {"embedding": 0})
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
        rows = self.db.chunks.find(query, {"embedding": 0})
        return sorted((Chunk(r["_id"], r["text"], r["metadata"]) for r in rows),
                      key=lambda c: _natural(c.id))

    def list_documents(self) -> list[dict[str, Any]]:
        """One row per document, without the table of contents."""
        rows = self.db.documents.find({}, {"muc_luc": 0, "suggestions": 0, "canh_bao": 0})
        return [{"source": r.pop("_id"), **r} for r in rows]

    def get_document(self, source: str) -> dict[str, Any] | None:
        """Full document row: table of contents (muc_luc) and suggestions included."""
        row = self.db.documents.find_one({"_id": source})
        return {"source": row.pop("_id"), **row} if row else None

    def all_suggestions(self) -> list[dict[str, Any]]:
        """Every stored suggestion with its document, for the empty chat screen."""
        out = []
        for row in self.db.documents.find({}, {"suggestions": 1, "so_hieu": 1, "ten": 1}):
            for s in row.get("suggestions") or []:
                out.append({**s, "source": row["_id"], "van_ban": row.get("so_hieu") or row["_id"]})
        return out

    def list_chunks(self, source: str) -> list[Chunk]:
        """Every chunk of one document in reading order, without embeddings (inspector)."""
        rows = self.db.chunks.find({"metadata.source": source}, {"embedding": 0})
        return sorted((Chunk(r["_id"], r["text"], r["metadata"]) for r in rows),
                      key=lambda c: _natural(c.id))

    # ---- impact matrix (heatmap) ------------------------------------------------

    def save_impacts(self, source: str, run: dict[str, Any],
                     records: list[dict[str, Any]]) -> None:
        """Replace the impacts of one document; `impact_runs` keeps columns, groups and hash."""
        self.db.impacts.delete_many({"source": source})
        if records:
            self.db.impacts.insert_many([{**r, "source": source,
                                          "so_hieu": run.get("so_hieu")} for r in records])
        self.db.impact_runs.replace_one({"_id": source}, {"_id": source, **run}, upsert=True)

    def impact_run(self, source: str) -> dict[str, Any] | None:
        row = self.db.impact_runs.find_one({"_id": source})
        return {"source": row.pop("_id"), **row} if row else None

    def impacts(self, source: str) -> list[dict[str, Any]]:
        return list(self.db.impacts.find({"source": source}, {"_id": 0}))

    def impacts_for_chunks(self, ids: list[str]) -> list[dict[str, Any]]:
        return list(self.db.impacts.find({"chunk_id": {"$in": list(ids)}}, {"_id": 0}))

    # ---- human review ----------------------------------------------------------

    def groups(self, loai_van_ban: str) -> list[str] | None:
        found = self.db.group_taxonomy.find_one({"_id": loai_van_ban})
        return found["groups"] if found else None

    def save_groups(self, loai_van_ban: str, groups: list[str]) -> None:
        self.db.group_taxonomy.replace_one(
            {"_id": loai_van_ban}, {"_id": loai_van_ban, "groups": groups}, upsert=True)

    def add_pending_groups(self, loai_van_ban: str, groups: list[str], source: str) -> None:
        for group in groups:
            self.db.group_pending.update_one(
                {"loai_van_ban": loai_van_ban, "group": group},
                {"$addToSet": {"sources": source}}, upsert=True)

    def pending_groups(self) -> list[dict[str, Any]]:
        """Group names the LLM found outside the approved list, waiting for a human."""
        return list(self.db.group_pending.find({}, {"_id": 0}).sort(
            [("loai_van_ban", 1), ("group", 1)]))

    def resolve_pending_group(self, loai_van_ban: str, group: str, approve: bool) -> None:
        """Approve (add to the taxonomy) or reject one waiting group, and log the decision."""
        if approve:
            self.db.group_taxonomy.update_one(
                {"_id": loai_van_ban}, {"$addToSet": {"groups": group}}, upsert=True)
        self.db.group_pending.delete_one({"loai_van_ban": loai_van_ban, "group": group})
        self.log_review({"step": "pending_group", "loai_van_ban": loai_van_ban,
                         "group": group, "approved": approve})

    def log_review(self, entry: dict[str, Any]) -> None:
        self.db.review_log.insert_one({**entry, "at": datetime.now(UTC).isoformat()})


def _natural(text: str) -> list:
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", text)]
