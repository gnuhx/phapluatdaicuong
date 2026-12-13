"""Collections `documents` (one row per file, with toc and suggestions) and `manifest`
(hash + embedding model per file: decides whether a file must be indexed again)."""

from __future__ import annotations

from typing import Any

from src.domain.models import PreparedDocument
from src.infrastructure.persistence.mongo.context import MongoContext


class MongoDocumentCatalog:
    def __init__(self, ctx: MongoContext):
        self.documents, self.manifests = ctx.db.documents, ctx.db.manifest

    def manifest(self, source: str) -> dict[str, Any] | None:
        return self.manifests.find_one({"_id": source})

    def so_hieu_owner(self, so_hieu: str) -> str | None:
        found = self.documents.find_one({"so_hieu": so_hieu}, {"_id": 1},
                                        sort=[("first_indexed_at", 1)])
        return found["_id"] if found else None

    def list_documents(self) -> list[dict[str, Any]]:
        """One row per document, without the table of contents."""
        rows = self.documents.find({}, {"muc_luc": 0, "suggestions": 0, "canh_bao": 0})
        return [{"source": r.pop("_id"), **r} for r in rows]

    def get_document(self, source: str) -> dict[str, Any] | None:
        """Full document row: table of contents (muc_luc) and suggestions included."""
        row = self.documents.find_one({"_id": source})
        return {"source": row.pop("_id"), **row} if row else None

    def save_suggestions(self, source: str, suggestions: list[dict[str, Any]]) -> None:
        self.documents.update_one({"_id": source}, {"$set": {"suggestions": suggestions}})

    def all_suggestions(self) -> list[dict[str, Any]]:
        """Every stored suggestion with its document, for the empty chat screen."""
        out = []
        for row in self.documents.find({}, {"suggestions": 1, "so_hieu": 1, "ten": 1}):
            for s in row.get("suggestions") or []:
                out.append({**s, "source": row["_id"], "van_ban": row.get("so_hieu") or row["_id"]})
        return out

    # ---- write (used by MongoIngestWriter only) ------------------------------------

    def upsert_document(self, doc: PreparedDocument, indexed_at: str | None) -> None:
        meta = doc.meta
        self.documents.update_one({"_id": doc.source}, {"$set": {
            "so_hieu": meta.so_hieu, "ten": meta.ten, "loai_van_ban": meta.loai_van_ban,
            "ngay_ban_hanh": meta.ngay_ban_hanh, "co_quan": meta.co_quan,
            "linh_vuc": meta.linh_vuc, "con_hieu_luc": meta.con_hieu_luc,
            "muc_luc": doc.toc, "so_trang": doc.page_count, "so_chunk": len(doc.chunks),
            "canh_bao": doc.warnings, "suggestions": [],
            "indexed_at": indexed_at,
        }, "$setOnInsert": {"first_indexed_at": indexed_at}}, upsert=True)

    def save_manifest(self, source: str, manifest: dict[str, Any]) -> None:
        self.manifests.replace_one({"_id": source}, {"_id": source, **manifest}, upsert=True)

    def delete_document(self, source: str) -> None:
        self.documents.delete_one({"_id": source})

    def delete_manifest(self, source: str) -> None:
        self.manifests.delete_one({"_id": source})
