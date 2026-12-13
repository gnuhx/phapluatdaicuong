"""Collections `group_taxonomy` (approved groups per document type), `group_pending`
(groups found after approval, waiting for a person) and `review_log` (what reviewers changed)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from src.infrastructure.persistence.mongo.context import MongoContext


class MongoTaxonomyRepository:
    def __init__(self, ctx: MongoContext):
        db = ctx.db
        self.taxonomy, self.pending = db.group_taxonomy, db.group_pending
        self.reviews = db.review_log

    def groups(self, loai_van_ban: str) -> list[str] | None:
        found = self.taxonomy.find_one({"_id": loai_van_ban})
        return found["groups"] if found else None

    def save_groups(self, loai_van_ban: str, groups: list[str]) -> None:
        self.taxonomy.replace_one(
            {"_id": loai_van_ban}, {"_id": loai_van_ban, "groups": groups}, upsert=True)

    def add_pending_groups(self, loai_van_ban: str, groups: list[str], source: str) -> None:
        for group in groups:
            self.pending.update_one(
                {"loai_van_ban": loai_van_ban, "group": group},
                {"$addToSet": {"sources": source}}, upsert=True)

    def pending_groups(self) -> list[dict[str, Any]]:
        """Group names the LLM found outside the approved list, waiting for a human."""
        return list(self.pending.find({}, {"_id": 0}).sort([("loai_van_ban", 1), ("group", 1)]))

    def resolve_pending_group(self, loai_van_ban: str, group: str, approve: bool) -> None:
        """Approve (add to the taxonomy) or reject one waiting group, and log the decision."""
        if approve:
            self.taxonomy.update_one(
                {"_id": loai_van_ban}, {"$addToSet": {"groups": group}}, upsert=True)
        self.pending.delete_one({"loai_van_ban": loai_van_ban, "group": group})
        self.log_review({"step": "pending_group", "loai_van_ban": loai_van_ban,
                         "group": group, "approved": approve})

    def forget_source(self, source: str) -> None:
        """A deleted file no longer backs any waiting group; approved groups stay as they are."""
        self.pending.update_many({"sources": source}, {"$pull": {"sources": source}})
        self.pending.delete_many({"sources": {"$size": 0}})

    def log_review(self, entry: dict[str, Any]) -> None:
        self.reviews.insert_one({**entry, "at": datetime.now(UTC).isoformat()})
