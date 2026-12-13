"""Fusion RAG: query rewriting, parallel search, RRF (no OpenAI, no MongoDB)."""

import asyncio
import json

import pytest

from src.application.documents.document_service import DocumentService
from src.application.documents.fusion import RRF_K, FusionRetriever, rrf, run_sync
from src.application.documents.query_rewriter import Variants, make_rewriter
from src.application.research.events import _summarize
from src.domain.models import Chunk, SearchHit
from tests.conftest import FakeChunkStore, FakeStores
from tests.test_document_service import BLHS, chunk


def hit(cid, score=0.5):
    return SearchHit(Chunk(cid, cid, {"path": [cid]}), score)


def test_rrf_rewards_chunks_found_by_several_queries():
    merged = rrf([[hit("a"), hit("b"), hit("c")], [hit("c"), hit("d")], [hit("c"), hit("a")]], 3)
    assert [h.chunk.id for h in merged] == ["c", "a", "b"]
    assert merged[0].score == pytest.approx(1 / (RRF_K + 3) + 2 / (RRF_K + 1))


class IndexEmbedder:
    """Query i -> vector [i], so the fake repo can return a different ranking per query."""

    def __init__(self):
        self.tokens_used, self.batches = 0, []

    def embed(self, texts):
        self.batches.append(list(texts))
        return [[float(i)] for i in range(len(texts))]


class RankingChunks(FakeChunkStore):
    def search(self, vector, k, filters=None):
        self.db.calls.append((vector[0], k, filters))
        return self.db.rankings[int(vector[0])][:k]


class RankingRepo(FakeStores):
    def __init__(self, rankings):
        super().__init__()
        self.rankings, self.calls = rankings, []
        self.chunk_store = RankingChunks(self)


def test_retriever_embeds_once_searches_each_phrasing_and_fuses():
    repo = RankingRepo([[hit("a"), hit("b")], [hit("b"), hit("c")], [hit("b")]])
    embedder = IndexEmbedder()
    fusion = FusionRetriever(repo.chunk_store, embedder, lambda q: ["biến thể 1", "biến thể 2", q])
    result = fusion.search("bị bắt OT quá nhiều", 2, {"source": "x"})
    assert result.variants == ["biến thể 1", "biến thể 2"]  # the original is not repeated
    assert embedder.batches == [["bị bắt OT quá nhiều", "biến thể 1", "biến thể 2"]]
    assert sorted(c[0] for c in repo.calls) == [0.0, 1.0, 2.0]
    assert all(c[2] == {"source": "x"} for c in repo.calls)
    assert [h.chunk.id for h in result.hits] == ["b", "a"]


def test_run_sync_works_inside_a_running_event_loop():
    async def inner():
        async def value():
            return 42
        return run_sync(value)  # the MCP server calls tools from inside its loop

    assert asyncio.run(inner()) == 42


def test_document_service_fusion_output_has_variants_and_exact_article():
    repo = RankingRepo([[]])
    d12 = chunk(f"{BLHS}::D12", ["Điều 12"], "Điều 12. Tuổi chịu trách nhiệm hình sự")
    repo.chunks[d12.id] = d12
    repo.rankings = [[SearchHit(d12, 0.8)], [SearchHit(d12, 0.7)]]
    repo.doc_rows = {"blhs.pdf": {"so_hieu": BLHS, "ten": "Bộ luật Hình sự"}}
    service = DocumentService(repo.chunk_store, repo.catalog, IndexEmbedder(),
                              fusion=FusionRetriever(repo.chunk_store, IndexEmbedder(),
                                                     lambda q: ["tuổi"]))
    out = service.search_documents("Điều 12 nói gì")
    assert out["bien_the"] == ["tuổi"]
    assert [h["id"] for h in out["ket_qua"]] == [d12.id] and out["ket_qua"][0]["khop_so_dieu"]
    summary, data = _summarize(type("M", (), {"content": json.dumps(out)})())
    assert summary.startswith("Fusion RAG: 1 biến thể") and data["variants"] == ["tuổi"]
    assert data["ids"] == [d12.id]


def test_plain_mode_output_is_unchanged_list():
    repo = RankingRepo([[hit("faq::C1")]])
    service = DocumentService(repo.chunk_store, repo.catalog, IndexEmbedder())
    out = service.search_documents("giờ làm việc")
    assert isinstance(out, list) and out[0]["id"] == "faq::C1"


class FakeLLM:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.seen = result, error, None

    def with_structured_output(self, schema):
        assert schema is Variants
        return self

    def invoke(self, messages):
        self.seen = messages
        if self.error:
            raise self.error
        return self.result


def test_rewriter_cleans_dedupes_and_caps():
    llm = FakeLLM(Variants(bien_the=["  giới hạn  giờ làm thêm ", "Bị bắt OT quá nhiều",
                                     "giới hạn giờ làm thêm", "thỏa thuận làm thêm", "a", "b"]))
    rewrite = make_rewriter(llm, n=3)
    assert rewrite("bị bắt OT quá nhiều") == ["giới hạn giờ làm thêm", "thỏa thuận làm thêm", "a"]
    assert "3 câu tìm kiếm" in llm.seen[0].content


def test_rewriter_failure_falls_back_to_plain_query():
    assert make_rewriter(FakeLLM(error=RuntimeError("down")))("x") == []


# ---- "kho thiếu" only after a legal-term retry (Sprint 7) ----------------------------------

D12 = f"{BLHS}::D12"


def weak_then_strong(weak, strong):
    """Plain search: query 0 -> weak hit. Retry: rewrites are queries 1.. -> strong hit."""
    repo = RankingRepo([[hit("faq::C1", weak)], [SearchHit(chunk(D12, ["Điều 12"], "Điều 12. "
                                                                  "Tuổi chịu TNHS"), strong)]])
    rewrites = []

    def rewriter(q):
        rewrites.append(q)
        return ["tuổi chịu trách nhiệm hình sự"]

    retry = FusionRetriever(repo.chunk_store, IndexEmbedder(), rewriter)
    service = DocumentService(repo.chunk_store, repo.catalog, IndexEmbedder(), retry=retry,
                              weak_score=0.7)
    return service, rewrites


def test_weak_everyday_question_is_retried_in_legal_terms():
    service, rewrites = weak_then_strong(weak=0.6, strong=0.82)
    out = service.search_documents("trẻ 5 tuổi gây tai nạn rồi bỏ trốn")
    assert rewrites == ["trẻ 5 tuổi gây tai nạn rồi bỏ trốn"]
    assert out["bien_the"] == ["tuổi chịu trách nhiệm hình sự"]
    assert D12 in [h["id"] for h in out["ket_qua"]] and "thuật ngữ pháp lý" in out["ghi_chu"]
    assert "kho_co_the_thieu" not in out


def test_still_weak_after_retry_flags_a_possible_gap():
    service, _ = weak_then_strong(weak=0.6, strong=0.62)
    out = service.search_documents("bồi thường khi con nhỏ gây tai nạn")
    assert out["kho_co_the_thieu"] is True and "kho có thể không có" in out["ghi_chu"]


def test_strong_search_is_not_retried_and_stays_a_list():
    service, rewrites = weak_then_strong(weak=0.9, strong=0.95)
    out = service.search_documents("nghỉ phép năm")
    assert isinstance(out, list) and not rewrites  # no extra LLM call
