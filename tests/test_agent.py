"""Researcher graph + verify + event stream, driven by a scripted chat model (no OpenAI)."""

from typing import Any

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda

from src.application.documents.document_service import DocumentService
from src.application.research.events import stream_events
from src.application.research.single_agent import MAX_TOOL_ROUNDS, build_researcher
from src.domain.contracts import AnswerDraft, LegalAnswer, Statement, to_markdown
from src.infrastructure.tools.langchain_tools import make_tools
from tests.conftest import FakeEmbedder, FakeStores
from tests.test_document_service import BLHS, chunk


class ScriptedModel(BaseChatModel):
    """Agent turns come from `replies`, structured answers from `drafts`, in order."""

    replies: list[Any] = []
    drafts: list[Any] = []
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        self.calls += 1
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        # fresh copy: LangGraph merges messages that share an id
        fresh = reply.model_copy(update={"id": None})
        return ChatResult(generations=[ChatGeneration(message=fresh)])

    def bind_tools(self, tools, **kwargs):
        return self

    def with_structured_output(self, schema, include_raw=False, **kwargs):
        def run(_):
            raw = AIMessage("", usage_metadata={"input_tokens": 90, "output_tokens": 10,
                                                "total_tokens": 100})
            return {"parsed": self.drafts.pop(0), "raw": raw, "parsing_error": None}
        return RunnableLambda(run)


def call(name, **args):
    return {"name": name, "args": args, "id": f"call_{name}_{len(args)}", "type": "tool_call"}


def ai(text="", *calls, tokens=50):
    return AIMessage(text, tool_calls=list(calls),
                     usage_metadata={"input_tokens": tokens - 5, "output_tokens": 5,
                                     "total_tokens": tokens})


def draft(*statements, tom_tat="Từ đủ 16 tuổi.", nhan_dinh=()):
    return AnswerDraft(tom_tat=tom_tat, nhan_dinh=list(nhan_dinh), can_them_nguon=[],
                       cau_hoi_goi_y=["Người 15 tuổi thì sao?"],
                       theo_van_ban=[Statement(noi_dung=t, can_cu=list(ids))
                                     for t, ids in statements])


K1 = f"{BLHS}::D12::K1"


@pytest.fixture
def repo():
    repo = FakeStores()
    for c in [chunk(K1, ["Điều 12", "Khoản 1"], "1. Người từ đủ 16 tuổi trở lên ..."),
              chunk(f"{BLHS}::D20", ["Điều 20"], "Điều 20. Sự kiện bất ngờ")]:
        repo.chunks[c.id] = c
    repo.doc_rows = {"blhs.pdf": {"so_hieu": BLHS, "ten": "BỘ LUẬT HÌNH SỰ 2015"}}
    return repo


def run(repo, replies, drafts, **config):
    model = ScriptedModel(replies=replies, drafts=drafts)
    tools = make_tools(DocumentService(repo.chunk_store, repo.catalog, FakeEmbedder()))
    graph = build_researcher(model, tools, repo.chunk_store)
    return list(stream_events(graph, "Bao nhiêu tuổi chịu trách nhiệm hình sự?", config)), model


def test_multi_step_react_loop_then_verified_answer(repo):
    events, _ = run(repo, [
        ai("Tìm quy định về tuổi chịu TNHS.", call("search_documents", query="tuổi chịu TNHS")),
        ai("Đọc nguyên văn Điều 12.", call("get_section", so_hieu="blhs", path="Điều 12")),
        ai("Đủ thông tin."),
    ], [draft(("Người từ đủ 16 tuổi chịu TNHS về mọi tội phạm", [K1]))])
    types = [e.type for e in events]
    assert types == ["thought", "tool_call", "tool_result", "thought", "tool_call",
                     "tool_result", "thought", "thought", "verify", "answer"]
    assert events[0].content == "Tìm quy định về tuổi chịu TNHS." and events[0].tokens == 50
    assert events[2].data["ids"]  # observation carries the chunk ids that can be cited
    answer = LegalAnswer(**events[-1].data)
    assert [c.id for c in answer.can_cu] == [K1] and not answer.canh_bao
    assert "không thay thế tư vấn của luật sư" in answer.mien_tru
    assert all(e.ms >= 0 for e in events) and events[7].tokens == 100


def test_invalid_citation_triggers_one_rewrite(repo):
    events, _ = run(repo, [ai("", call("search_documents", query="tuổi")), ai("ok")], [
        draft(("bịa", [f"{BLHS}::D999"])),
        draft(("Từ đủ 16 tuổi", [K1])),
    ])
    verify = [e for e in events if e.type == "verify"]
    assert "viết lại" in verify[0].content and "không có trong cơ sở dữ liệu" in \
        verify[0].data["feedback"]
    assert [c["id"] for c in events[-1].data["can_cu"]] == [K1]


def test_still_invalid_after_rewrite_drops_citation_and_warns(repo):
    events, _ = run(repo, [ai("", call("search_documents", query="tuổi")), ai("ok")], [
        draft(("bịa", [f"{BLHS}::D999"]), ("đúng", [K1])),
        draft(("bịa", [f"{BLHS}::D999"]), ("đúng", [K1])),
    ])
    answer = LegalAnswer(**events[-1].data)
    assert [s.noi_dung for s in answer.theo_van_ban] == ["đúng"]
    assert any("D999" in w for w in answer.canh_bao)


def test_real_chunk_not_read_this_turn_is_rejected(repo):
    # D20 exists in the database, but no tool returned it: the model made the id up
    events, _ = run(repo, [ai("", call("get_section", so_hieu=BLHS, path="Điều 12")), ai("ok")],
                    [draft(("x", [f"{BLHS}::D20"])), draft(("x", [f"{BLHS}::D20"]))])
    assert "chưa được tool trả về" in events[-3].data.get("feedback", "") or \
        any("D20" in w for w in events[-1].data["canh_bao"])
    assert events[-1].data["can_cu"] == []


def test_greeting_answers_without_tools(repo):
    events, model = run(repo, [ai("Xin chào! Tôi tra cứu văn bản pháp luật.")],
                        [draft(tom_tat="Xin chào! Tôi tra cứu văn bản pháp luật.")])
    assert not [e for e in events if e.type.startswith("tool")]
    assert events[-1].type == "answer" and model.calls == 1


def test_tool_rounds_are_capped(repo):
    loop = ai("Tìm tiếp.", call("search_documents", query="tuổi"))
    events, _ = run(repo, [loop], [draft(("Từ đủ 16 tuổi", [K1]))])
    assert len([e for e in events if e.type == "tool_call"]) == MAX_TOOL_ROUNDS + 1
    assert events[-1].type == "answer"


def test_recursion_limit_becomes_an_error_event(repo):
    loop = ai("Tìm tiếp.", call("search_documents", query="tuổi"))
    events, _ = run(repo, [loop], [], recursion_limit=4)
    assert events[-1].type == "error" and "số bước" in events[-1].content


def test_markdown_numbers_citations_and_keeps_disclaimer():
    answer = LegalAnswer(**draft(("Từ đủ 16 tuổi", [K1]), nhan_dinh=["x"]).model_dump(),
                         can_cu=[{"id": K1, "van_ban": BLHS, "vi_tri": "Điều 12 > Khoản 1"}])
    md = to_markdown(answer)
    assert "Từ đủ 16 tuổi [1]" in md and "[1] 100/2015/QH13 · Điều 12 > Khoản 1" in md
    assert "Nhận định của AI" in md and "luật sư" in md


def test_query_file_parses_every_group():
    from scripts.run_queries import load_queries, select

    rows = load_queries()
    assert {r["group"] for r in rows} == set("ABCDEF")
    a3 = next(r for r in rows if r["id"] == "A3")
    assert "employee_handbook" in a3["hint"] and a3["expected"].startswith("800.000")
    assert [r["id"] for r in select(rows, "b1, c3", None)] == ["B1", "C3"]
