"""Connection + schema. The only place in the code base that creates a MongoClient."""

from __future__ import annotations

import time
from typing import Any

from pymongo import MongoClient
from pymongo.errors import CollectionInvalid
from pymongo.operations import SearchIndexModel

from src.domain.errors import MissingConfig
from src.infrastructure.settings import Settings

VECTOR_INDEX = "chunks_vector"
FILTER_FIELDS = ["metadata.so_hieu", "metadata.loai_van_ban", "metadata.linh_vuc",
                 "metadata.con_hieu_luc", "metadata.source"]
COLLECTIONS = ("documents", "chunks", "manifest", "conversations")


class MongoContext:
    """Holds the client and the database; every store receives this, never the raw client."""

    def __init__(self, db: Any, dimensions: int, client: MongoClient | None = None):
        self.db, self.dimensions, self.client = db, dimensions, client

    @classmethod
    def connect(cls, settings: Settings) -> MongoContext:
        uri = settings.mongodb_uri
        if not uri or not uri.get_secret_value():
            raise MissingConfig("Chưa có MONGODB_URI trong file .env.")
        client = MongoClient(uri.get_secret_value(), serverSelectionTimeoutMS=8000)
        return cls(client[settings.mongodb_db], settings.embed_dimensions, client)

    def ensure_indexes(self, wait_seconds: int = 0) -> None:
        """Create collections and indexes. Safe to call many times."""
        for name in COLLECTIONS:
            try:
                self.db.create_collection(name)
            except CollectionInvalid:
                pass  # already exists
        self.db.chunks.create_index([("metadata.so_hieu", 1), ("metadata.path", 1)])
        self.db.chunks.create_index("metadata.source")
        self.db.impacts.create_index("chunk_id")
        self.db.impacts.create_index("source")
        self.db.plan_features.create_index([("source", 1), ("key", 1)])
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
