"""MongoDB stores on a MagicMock database (no Atlas): write order, collections, indexes."""

from unittest.mock import MagicMock

from src.bootstrap import mongo_stores
from src.domain.models import Chunk, DocumentMeta, PreparedDocument
from src.infrastructure.persistence.mongo.context import MongoContext
from src.infrastructure.persistence.mongo.ingest_writer import MongoIngestWriter


def doc():
    chunks = [Chunk("A::D1", "một", {"source": "a.txt"}),
              Chunk("A::D2", "hai", {"source": "a.txt"})]
    return PreparedDocument("a.txt", "sha", DocumentMeta("A", so_hieu="A"), chunks)


class Recorder:
    """Fake chunk store + catalog that write down the order of every call."""

    def __init__(self, calls):
        self.calls = calls

    def __getattr__(self, name):
        return lambda *args: self.calls.append((name, args))


def test_writer_keeps_d009_order_manifest_last():
    calls = []
    MongoIngestWriter(Recorder(calls), Recorder(calls)).replace_document(
        doc(), [[1.0], [2.0]], {"sha256": "sha", "indexed_at": "2026-12-13T00:00:00+00:00"})
    assert [name for name, _ in calls] == ["upsert", "delete_stale", "upsert_document",
                                           "save_manifest"]
    assert calls[1][1] == ("a.txt", ["A::D1", "A::D2"])  # keeps only the new version's ids
    assert calls[2][1][1] == "2026-12-13T00:00:00+00:00"


def test_each_store_owns_its_collections():
    db = MagicMock()
    stores = mongo_stores(MongoContext(db, 3))
    stores.catalog.manifest("a.txt")
    stores.taxonomy_repo.groups("BỘ LUẬT")
    stores.impact_store.impact_run("a.txt")
    stores.conversations.get("t1")
    stores.chunk_store.get_by_ids(["A::D1"])
    names = {c[0].split(".")[0] for c in db.mock_calls}
    assert names == {"manifest", "group_taxonomy", "impact_runs", "conversations", "chunks"}


def test_indexes_cover_impacts():
    db = MagicMock()
    db.chunks.list_search_indexes.return_value = [{"name": "chunks_vector"}]
    MongoContext(db, 3).ensure_indexes()
    db.impacts.create_index.assert_any_call("chunk_id")
    db.impacts.create_index.assert_any_call("source")
