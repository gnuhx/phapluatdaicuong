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
    MongoIngestWriter(*[Recorder(calls)] * 4).replace_document(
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


def test_conversations_delete_all_empties_the_collection():
    db = MagicMock()
    db.conversations.delete_many.return_value.deleted_count = 4
    assert mongo_stores(MongoContext(db, 3)).conversations.delete_all() == 4
    db.conversations.delete_many.assert_called_once_with({})


def test_delete_document_order_chunks_first_manifest_last():
    calls = []
    MongoIngestWriter(*[Recorder(calls)] * 5).delete_document("a.txt")
    assert calls == [("delete_source", ("a.txt",)), ("delete_impacts", ("a.txt",)),
                     ("delete_plan", ("a.txt",)), ("forget_source", ("a.txt",)),
                     ("delete_document", ("a.txt",)),
                     ("delete_manifest", ("a.txt",))]


def test_delete_document_touches_every_collection_of_the_file():
    db = MagicMock()
    mongo_stores(MongoContext(db, 3)).ingest_writer.delete_document("a.txt")
    db.chunks.delete_many.assert_called_once_with({"metadata.source": "a.txt"})
    db.impacts.delete_many.assert_called_once_with({"source": "a.txt"})
    db.impact_runs.delete_one.assert_called_once_with({"_id": "a.txt"})
    db.plan_features.delete_many.assert_called_once_with({"source": "a.txt"})
    db.plan_runs.delete_one.assert_called_once_with({"_id": "a.txt"})
    db.group_pending.update_many.assert_called_once_with(
        {"sources": "a.txt"}, {"$pull": {"sources": "a.txt"}})
    db.documents.delete_one.assert_called_once_with({"_id": "a.txt"})
    db.manifest.delete_one.assert_called_once_with({"_id": "a.txt"})
    assert not db.group_taxonomy.method_calls  # approved groups stay
