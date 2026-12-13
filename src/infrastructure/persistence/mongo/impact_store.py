"""Collections `impacts` (one row per passage × group × column) and `impact_runs`
(per file: columns, groups, file hash of the run)."""

from __future__ import annotations

from typing import Any

from src.infrastructure.persistence.mongo.context import MongoContext


class MongoImpactStore:
    def __init__(self, ctx: MongoContext):
        self.rows, self.runs = ctx.db.impacts, ctx.db.impact_runs

    def save_impacts(self, source: str, run: dict[str, Any],
                     records: list[dict[str, Any]]) -> None:
        """Replace the impacts of one document; `impact_runs` keeps columns, groups and hash."""
        self.rows.delete_many({"source": source})
        if records:
            self.rows.insert_many([{**r, "source": source,
                                       "so_hieu": run.get("so_hieu")} for r in records])
        self.runs.replace_one({"_id": source}, {"_id": source, **run}, upsert=True)

    def impact_run(self, source: str) -> dict[str, Any] | None:
        row = self.runs.find_one({"_id": source})
        return {"source": row.pop("_id"), **row} if row else None

    def impacts(self, source: str) -> list[dict[str, Any]]:
        return list(self.rows.find({"source": source}, {"_id": 0}))

    def delete_impacts(self, source: str) -> None:
        self.rows.delete_many({"source": source})
        self.runs.delete_one({"_id": source})

    def impacts_for_chunks(self, ids: list[str]) -> list[dict[str, Any]]:
        return list(self.rows.find({"chunk_id": {"$in": list(ids)}}, {"_id": 0}))
