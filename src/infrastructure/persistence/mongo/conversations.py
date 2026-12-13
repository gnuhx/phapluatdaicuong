"""MongoDB adapter for chat history (collection `conversations`).

    { _id: thread_id, title, created_at, updated_at,
      messages: [ {role: "user", text},
                  {role: "assistant", answer, steps, meta: {mode, fusion, k, llm, tool,
                                                            tok, secs}} ] }
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from src.infrastructure.persistence.mongo.context import MongoContext

TITLE_CHARS = 40


def make_title(question: str) -> str:
    """The first question, cut at a word boundary to TITLE_CHARS characters."""
    text = " ".join(question.split())
    if len(text) <= TITLE_CHARS:
        return text
    return text[:TITLE_CHARS].rsplit(" ", 1)[0] + "…"


def _now() -> str:
    return datetime.now(UTC).isoformat()


class MongoConversationStore:
    def __init__(self, ctx: MongoContext):
        self.col = ctx.db.conversations

    def create(self, thread_id: str, title: str) -> None:
        now = _now()
        self.col.update_one({"_id": thread_id}, {"$setOnInsert": {
            "title": make_title(title), "created_at": now, "updated_at": now, "messages": []}},
            upsert=True)

    def append(self, thread_id: str, message: dict[str, Any]) -> None:
        self.col.update_one({"_id": thread_id},
                            {"$push": {"messages": message}, "$set": {"updated_at": _now()}})

    def get(self, thread_id: str) -> dict[str, Any] | None:
        return self.col.find_one({"_id": thread_id})

    def recent(self, limit: int = 30) -> list[dict[str, Any]]:
        """Newest first, without the messages (the sidebar only needs title and counts)."""
        rows = self.col.aggregate([
            {"$sort": {"updated_at": -1}}, {"$limit": limit},
            {"$project": {"title": 1, "updated_at": 1, "questions": {"$size": {"$filter": {
                "input": "$messages", "cond": {"$eq": ["$$this.role", "user"]}}}}}},
        ])
        return list(rows)

    def delete(self, thread_id: str) -> None:
        self.col.delete_one({"_id": thread_id})

    def delete_all(self) -> int:
        return self.col.delete_many({}).deleted_count
