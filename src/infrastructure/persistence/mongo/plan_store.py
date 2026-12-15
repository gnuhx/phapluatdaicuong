"""Collections `plan_runs` (one row per file), `plan_features` (one row per map item) and
`geocode_cache` (place-name lookups already paid for)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from src.infrastructure.persistence.mongo.context import MongoContext

KEEP = ("geometry", "nguon", "dia_chi", "tra_theo", "ghep")  # what geocoding / digitising added


class MongoPlanStore:
    def __init__(self, ctx: MongoContext):
        self.rows, self.runs = ctx.db.plan_features, ctx.db.plan_runs

    def save_plan(self, source: str, run: dict[str, Any],
                  features: list[dict[str, Any]]) -> None:
        """Replace the extracted items. A re-run keeps positions found earlier for the same
        item (same key): digitised boundaries are not lost when the text is re-read."""
        old = {r["key"]: r for r in self.rows.find({"source": source}, {"_id": 0})}
        rows = []
        for f in features:
            kept = {k: old[f["key"]][k] for k in KEEP if k in old.get(f["key"], {})}
            rows.append({**f, **kept, "source": source})
        self.rows.delete_many({"source": source})
        if rows:
            self.rows.insert_many(rows)
        previous = self.runs.find_one({"_id": source}) or {}
        keep_run = {k: previous[k] for k in ("center",) if k in previous}
        self.runs.replace_one({"_id": source}, {"_id": source, **run, **keep_run}, upsert=True)

    def plan_run(self, source: str) -> dict[str, Any] | None:
        row = self.runs.find_one({"_id": source})
        return {"source": row.pop("_id"), **row} if row else None

    def plan_features(self, source: str) -> list[dict[str, Any]]:
        return list(self.rows.find({"source": source}, {"_id": 0}))

    def set_geometry(self, source: str, key: str, geometry: dict[str, Any] | None,
                     nguon: str, extra: dict[str, Any] | None = None) -> None:
        self.rows.update_one({"source": source, "key": key},
                             {"$set": {"geometry": geometry, "nguon": nguon, **(extra or {})}})

    def update_run(self, source: str, fields: dict[str, Any]) -> None:
        self.runs.update_one({"_id": source}, {"$set": fields})

    def delete_plan(self, source: str) -> None:
        self.rows.delete_many({"source": source})
        self.runs.delete_one({"_id": source})


class MongoGeocodeCache:
    def __init__(self, ctx: MongoContext):
        self.rows = ctx.db.geocode_cache

    def get(self, key: str) -> dict[str, Any] | None:
        row = self.rows.find_one({"_id": key}, {"_id": 0})
        return row

    def put(self, key: str, value: dict[str, Any]) -> None:
        self.rows.replace_one({"_id": key}, {**value, "at": datetime.now(UTC).isoformat()},
                              upsert=True)
