"""Researcher -> Writer -> Verify pipeline with a scripted model (no OpenAI)."""

from langchain_core.messages import ToolMessage
from langchain_core.runnables import RunnableLambda

from src.application.documents.document_service import DocumentService
from src.application.research.events import stream_events
from src.application.research.multi_agent import build_multi_agent
from src.application.research.presenter import phase_of
from src.application.research.session import run_stats
from src.domain.contracts import Finding, LegalAnswer, ResearchNotes
from src.infrastructure.tools.langchain_tools import make_tools
from tests.conftest import FakeEmbedder
from tests.test_agent import BLHS, K1, ScriptedModel, ai, call, draft, repo  # noqa: F401


class RecordingModel(ScriptedModel):
    """Also records what each structured call (notes, writer) was given."""

    inputs: list = []

    def with_structured_output(self, schema, include_raw=False, **kwargs):
        def run(messages):
            self.inputs.append((schema.__name__, messages))
            return {"parsed": self.drafts.pop(0), "raw": ai(tokens=100), "parsing_error": None}
        return RunnableLambda(run)


def notes(*findings, gaps=()):
    return ResearchNotes(findings=[Finding(noi_dung=t, can_cu=list(ids)) for t, ids in findings],
                         gaps=list(gaps))


def run(repo, drafts):  # noqa: F811
    model = RecordingModel(replies=[ai("Tìm tuổi.", call("search_documents", query="tuổi")),
                                    ai("Đủ.")], drafts=drafts, inputs=[])
    tools = make_tools(DocumentService(repo.chunk_store, repo.catalog, FakeEmbedder()))
    graph = build_multi_agent(model, tools, repo.chunk_store)
    return list(stream_events(graph, "Bao nhiêu tuổi chịu TNHS?")), model


def test_researcher_hands_notes_to_writer_who_never_sees_tool_output(repo):  # noqa: F811
    events, model = run(repo, [notes(("Từ đủ 16 tuổi chịu TNHS", [K1]), gaps=["Án lệ"]),
                               draft(("Người từ đủ 16 tuổi chịu TNHS", [K1]))])
    assert [e.type for e in events] == ["thought", "tool_call", "tool_result", "thought",
                                        "handoff", "thought", "verify", "answer"]
    handoff = events[4]
    assert handoff.data["findings"][0]["can_cu"] == [K1] and handoff.data["gaps"] == ["Án lệ"]
    assert "1 phát hiện, 1 chỗ thiếu nguồn" in handoff.content and handoff.tokens == 100

    (_, notes_in), (writer_name, writer_in) = model.inputs
    assert writer_name == "AnswerDraft"
    assert any(isinstance(m, ToolMessage) for m in notes_in)  # Researcher read the tools
    assert not any(isinstance(m, ToolMessage) for m in writer_in)  # Writer only gets notes
    assert "Bao nhiêu tuổi chịu TNHS?" in writer_in[-1].content and K1 in writer_in[-1].content

    answer = LegalAnswer(**events[-1].data)
    assert [c.id for c in answer.can_cu] == [K1]
    steps = [e.to_dict() for e in events]
    assert run_stats(steps)["llm"] == 4  # 2 researcher turns + notes + writer
    assert [phase_of(s) for s in steps] == ["researcher", "researcher", None, "researcher",
                                            "handoff", "writer", None, None]


def test_bad_citation_goes_back_to_writer_once(repo):  # noqa: F811
    events, model = run(repo, [notes(("x", [K1])),
                               draft(("bịa", [f"{BLHS}::D999"])),
                               draft(("đúng", [K1]))])
    assert [name for name, _ in model.inputs] == ["ResearchNotes", "AnswerDraft", "AnswerDraft"]
    assert "D999" in model.inputs[2][1][-1].content  # writer told what was wrong
    assert [c["id"] for c in events[-1].data["can_cu"]] == [K1]


def test_empty_notes_still_produce_an_answer_with_gaps(repo):  # noqa: F811
    events, _ = run(repo, [notes(gaps=["Kho chưa có Luật BHXH"]),
                           draft(tom_tat="Không tìm thấy trong tài liệu.")])
    assert events[-1].type == "answer" and events[-1].data["can_cu"] == []
