from unittest.mock import MagicMock

import httpx
import openai
import pytest
from langgraph.types import Command
from tenacity import wait_none

from src.application.ingestion.groups import GroupList, unique
from src.application.ingestion.review_graph import build_ingest_graph
from src.application.ingestion.suggestions import (
    Suggestion,
    SuggestionList,
    suggest,
    wait_until_searchable,
)
from src.bootstrap import ingest, ingest_deps, mongo_stores, prepare
from src.domain.errors import MissingConfig
from src.domain.models import Chunk, DocumentMeta, PreparedDocument
from src.infrastructure.documents.loaders import UnsupportedFile, load
from src.infrastructure.documents.reader import FileReader
from src.infrastructure.llm.embedder import BatchEmbedder
from src.infrastructure.llm.factory import get_llm
from src.infrastructure.llm.usage import TokenUsage
from src.infrastructure.persistence.mongo.context import MongoContext
from src.infrastructure.settings import Settings

LAW = "BỘ LUẬT THỬ\nLuật số 1/2026/QH15\n" + "\n".join(
    f"Điều {n}. Tên {n}\nNội dung điều {n}." for n in range(1, 6))


@pytest.fixture
def law(tmp_path):
    path = tmp_path / "law.txt"
    path.write_text(LAW, encoding="utf-8")
    return path


# ---- incremental ingest --------------------------------------------------------


def test_unchanged_file_costs_nothing(law, repo, embedder, settings):
    assert ingest(law, repo, embedder, settings).status == "indexed"
    again = ingest(law, repo, embedder, settings)
    assert again.status == "skipped" and embedder.calls == 1


def test_changed_file_leaves_no_orphans(law, repo, embedder, settings):
    ingest(law, repo, embedder, settings)
    assert "1/2026/QH15::D5" in repo.chunks
    law.write_text(LAW.rsplit("\n", 2)[0], encoding="utf-8")
    ingest(law, repo, embedder, settings)
    assert "1/2026/QH15::D5" not in repo.chunks and "1/2026/QH15::D4" in repo.chunks


def test_changing_embed_model_forces_reindex(law, repo, embedder, settings):
    ingest(law, repo, embedder, settings)
    other = settings.model_copy(update={"embed_model": "khac"})
    assert ingest(law, repo, embedder, other).status == "indexed"


def test_failed_embedding_keeps_old_version(law, repo, embedder, settings):
    ingest(law, repo, embedder, settings)
    before = dict(repo.chunks)
    law.write_text(LAW + "\nthêm", encoding="utf-8")
    broken = MagicMock(tokens_used=0)
    broken.embed.side_effect = RuntimeError("OpenAI sập")
    with pytest.raises(RuntimeError):
        ingest(law, repo, broken, settings)
    assert repo.chunks == before


def test_same_so_hieu_in_two_files_does_not_overwrite(law, repo, embedder, settings):
    ingest(law, repo, embedder, settings)
    twin = law.with_name("tom_tat.txt")
    twin.write_text(LAW, encoding="utf-8")
    result = ingest(twin, repo, embedder, settings)
    assert "1/2026/QH15::D1" in repo.chunks and "1/2026/QH15@tom_tat.txt::D1" in repo.chunks
    assert any("trùng" in w for w in result.warnings)


def test_unsupported_file(tmp_path):
    path = tmp_path / "a.docx"
    path.write_bytes(b"x")
    with pytest.raises(UnsupportedFile):
        load(path)


# ---- embedding -----------------------------------------------------------------


def test_batches_and_token_count():
    model = MagicMock()
    model.embed_documents.side_effect = lambda b: [[1.0]] * len(b)
    e = BatchEmbedder(model, 64, counter=lambda t: 2)
    assert len(e.embed(["x"] * 130)) == 130
    assert [len(c.args[0]) for c in model.embed_documents.call_args_list] == [64, 64, 2]
    assert e.tokens_used == 260


def test_rate_limit_is_retried():
    response = httpx.Response(429, request=httpx.Request("POST", "http://x"))
    error = openai.RateLimitError("chậm lại", response=response, body=None)
    model = MagicMock()
    model.embed_documents.side_effect = [error, error, [[1.0]]]
    e = BatchEmbedder(model, counter=lambda t: 1, wait=wait_none())
    assert e.embed(["x"]) == [[1.0]]


# ---- config / llm --------------------------------------------------------------


def test_model_comes_from_config():
    s = Settings(_env_file=None, openai_api_key="sk-test", chat_model="model-cua-truong")
    assert get_llm(s).model_name == "model-cua-truong"


def test_missing_key_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(MissingConfig, match="OPENAI_API_KEY"):
        get_llm(Settings(_env_file=None))


def test_token_usage_callback():
    usage = TokenUsage()
    message = MagicMock(usage_metadata={"input_tokens": 10, "output_tokens": 3})
    usage.on_llm_end(MagicMock(generations=[[MagicMock(message=message)]]))
    assert usage.total == 13


# ---- MongoDB adapter -----------------------------------------------------------


def make_doc():
    chunk = Chunk("A::D1", "chữ", {"source": "a.txt"})
    return PreparedDocument("a.txt", "sha", DocumentMeta("A", so_hieu="A"), [chunk])


def test_mongo_writes_manifest_last_and_removes_orphans():
    db = MagicMock()
    mongo_stores(MongoContext(db, 3)).ingest_writer.replace_document(
        make_doc(), [[1, 2, 3]], {"sha256": "sha"})
    db.chunks.delete_many.assert_called_once_with(
        {"metadata.source": "a.txt", "_id": {"$nin": ["A::D1"]}})
    names = [c[0] for c in db.mock_calls]
    assert names.index("manifest.replace_one") > names.index("chunks.bulk_write")


def test_mongo_vector_search_pipeline():
    db = MagicMock()
    db.chunks.aggregate.return_value = [
        {"_id": "A::D1", "text": "t", "metadata": {}, "score": 0.8}]
    hits = mongo_stores(MongoContext(db, 3)).chunk_store.search([1, 2, 3], 5, {"so_hieu": "A"})
    stage = db.chunks.aggregate.call_args.args[0][0]["$vectorSearch"]
    assert stage["filter"] == {"metadata.so_hieu": "A"} and stage["limit"] == 5
    assert hits[0].score == 0.8


def test_mongo_index_definition():
    db = MagicMock()
    db.chunks.list_search_indexes.return_value = []
    MongoContext(db, 1536).ensure_indexes()
    fields = db.chunks.create_search_index.call_args.args[0].document["definition"]["fields"]
    assert fields[0] == {"type": "vector", "path": "embedding", "numDimensions": 1536,
                         "similarity": "cosine"}
    assert {"metadata.so_hieu", "metadata.loai_van_ban", "metadata.linh_vuc",
            "metadata.con_hieu_luc"} <= {f["path"] for f in fields}


# ---- suggestions ---------------------------------------------------------------


def llm_returning(**by_schema):
    """Fake chat model: with_structured_output(Schema) returns by_schema[Schema.__name__]."""
    llm = MagicMock()
    llm.with_structured_output.side_effect = lambda schema: MagicMock(
        invoke=MagicMock(return_value=by_schema[schema.__name__]))
    return llm


QUESTIONS = SuggestionList(items=[Suggestion(tier="tra_cuu", question="Điều 1 nói gì?")])


def test_only_answerable_suggestions_are_kept(law, repo, embedder, settings):
    ingest(law, repo, embedder, settings)
    doc = prepare(law, settings)
    llm = llm_returning(SuggestionList=QUESTIONS)
    kept = suggest(doc, llm, embedder, repo.chunk_store, 0.65)
    assert kept[0]["tier"] == "tra_cuu" and kept[0]["chunk_ids"]
    repo.score = 0.2
    assert suggest(doc, llm, embedder, repo.chunk_store, 0.65) == []


def test_suggestions_wait_for_vector_index_to_sync(law, repo, embedder, settings):
    """Atlas indexes new chunks a few seconds late: the first searches return nothing."""
    ingest(law, repo, embedder, settings)
    doc = prepare(law, settings)
    real_search, calls = repo.chunk_store.search, []

    def lagging_search(vector, k, filters=None):
        calls.append(1)
        return [] if len(calls) <= 2 else real_search(vector, k, filters)

    repo.chunk_store.search = lagging_search
    kept = suggest(doc, llm_returning(SuggestionList=QUESTIONS), embedder, repo.chunk_store,
                   0.65,
                   wait_seconds=5)
    assert kept and kept[0]["chunk_ids"]


def test_wait_until_searchable_gives_up(repo):
    store = repo.chunk_store
    store.search = lambda vector, k, filters=None: []
    assert wait_until_searchable(store, [0.0], "x.txt", 1, wait_seconds=0, interval=0) is False


# ---- human review graph --------------------------------------------------------


def make_graph(repo, embedder, settings):
    llm = llm_returning(SuggestionList=QUESTIONS,
                        GroupList=GroupList(groups=["Người lao động", "người lao động", "Cư dân"]))
    return build_ingest_graph(ingest_deps(settings, repo, embedder, llm))


def test_auto_mode_asks_nothing(law, repo, embedder, settings):
    state = make_graph(repo, embedder, settings).invoke(
        {"path": str(law), "auto": True}, {"configurable": {"thread_id": "1"}})
    assert state["status"] == "indexed" and "__interrupt__" not in state
    assert repo.suggestions["law.txt"]


def test_review_pauses_resumes_and_logs_changes(law, repo, embedder, settings):
    graph, config = make_graph(repo, embedder, settings), {"configurable": {"thread_id": "2"}}
    state = graph.invoke({"path": str(law)}, config)
    assert state["__interrupt__"][0].value["step"] == "meta"
    assert not repo.chunks  # nothing is stored before approval
    state = graph.invoke(Command(resume={"meta": {"so_hieu": "99/2026/QH15"}}), config)
    question = state["__interrupt__"][0].value
    assert question["step"] == "groups" and question["groups"] == ["Người lao động", "Cư dân"]
    state = graph.invoke(Command(resume={"groups": ["Người lao động"]}), config)
    assert state["status"] == "indexed"
    assert "99/2026/QH15::D1" in repo.chunks
    assert repo.taxonomy == {"BỘ LUẬT": ["Người lao động"]}
    assert [r["changed"] for r in repo.reviews] == [True, True]


def test_groups_are_approved_once_then_new_ones_wait(law, repo, embedder, settings):
    repo.taxonomy["BỘ LUẬT"] = ["Người lao động"]
    make_graph(repo, embedder, settings).invoke(
        {"path": str(law), "auto": True}, {"configurable": {"thread_id": "3"}})
    assert repo.taxonomy["BỘ LUẬT"] == ["Người lao động"]
    assert repo.pending == [("BỘ LUẬT", "Cư dân", "law.txt")]


def test_quality_checkpoint_can_cancel(law, repo, embedder, settings, monkeypatch):
    real = FileReader.load

    def bad_load(self, path, ocr=True):
        doc = real(self, path, ocr)
        doc.pages[0].needs_ocr = True
        return doc

    monkeypatch.setattr(FileReader, "load", bad_load)
    graph, config = make_graph(repo, embedder, settings), {"configurable": {"thread_id": "4"}}
    graph.invoke({"path": str(law)}, config)
    state = graph.invoke(Command(resume={"ok": True}), config)
    assert state["__interrupt__"][0].value["message"] == "1/1 trang cần OCR."
    state = graph.invoke(Command(resume={"choice": "cancel"}), config)
    assert state["status"] == "cancelled" and not repo.chunks


def test_preview_needs_no_credentials(law, settings):
    graph = build_ingest_graph(ingest_deps(settings))
    state = graph.invoke({"path": str(law), "auto": True}, {"configurable": {"thread_id": "5"}})
    assert state["status"] == "preview" and state["chunks"] == 5


def test_unique_groups():
    assert unique(["Cư dân", " cư  dân", "", "Cu dan"]) == ["Cư dân"]


def test_meta_checkpoint_warns_when_the_so_hieu_is_already_in_the_store(law, repo, embedder,
                                                                         settings):
    graph = make_graph(repo, embedder, settings)
    graph.invoke({"path": str(law), "auto": True}, {"configurable": {"thread_id": "dup1"}})
    again = graph.invoke({"path": str(law), "force": True}, {"configurable": {"thread_id": "dup2"}})
    assert again["__interrupt__"][0].value["trung_so_hieu"] is None  # same file: no warning
    copy = law.with_name("law_copy.txt")
    copy.write_text(law.read_text(encoding="utf-8"), encoding="utf-8")
    state = graph.invoke({"path": str(copy)}, {"configurable": {"thread_id": "dup3"}})
    assert state["__interrupt__"][0].value["trung_so_hieu"] == "law.txt"
