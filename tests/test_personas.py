"""Reader roles: prompts change, rules do not (no OpenAI, no MongoDB)."""

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from streamlit.testing.v1 import AppTest

from src.application.documents.document_service import DocumentService
from src.application.research.multi_agent import build_multi_agent
from src.application.research.personas import (
    DEFAULT,
    PERSONAS,
    answer_note,
    persona,
    research_note,
)
from src.application.research.session import ChatTurn, TurnOptions
from src.application.research.single_agent import build_researcher
from src.infrastructure.tools.langchain_tools import make_tools
from tests.conftest import FakeConversationStore, FakeEmbedder
from tests.test_agent import K1, ScriptedModel, ai, call, draft, repo  # noqa: F401
from tests.test_app import APP, texts, ui  # noqa: F401
from tests.test_multi_agent import RecordingModel, notes


class SpyModel(RecordingModel):
    """Also records the system prompt of every agent call."""

    systems: list = []

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.systems.append(messages[0].content)
        return ScriptedModel._generate(self, messages, stop, run_manager, **kwargs)


def spy(repo, build, drafts, turns=1):  # noqa: F811
    replies = [ai("Tìm.", call("search_documents", query="tuổi")), ai("Đủ.")] * turns
    model = SpyModel(replies=replies, drafts=drafts, inputs=[], systems=[])
    tools = make_tools(DocumentService(repo.chunk_store, repo.catalog, FakeEmbedder()))
    return build(model, tools, repo.chunk_store, InMemorySaver()), model


def test_default_role_adds_nothing_and_unknown_roles_fall_back():
    for key in (DEFAULT, None, "vai_da_xoa"):
        assert research_note(key) == "" and answer_note(key) == ""
        assert persona(key) is PERSONAS[DEFAULT]


@pytest.mark.parametrize("key", [k for k in PERSONAS if k != DEFAULT])
def test_every_role_keeps_the_citation_rules(key):
    p = PERSONAS[key]
    assert p.mo_ta and len(p.cau_hoi) == 3
    for note in (research_note(key), answer_note(key)):
        assert p.ten in note and "trích dẫn giữ nguyên" in note


def test_role_reaches_both_prompts_and_can_change_mid_conversation(repo):  # noqa: F811
    graph, model = spy(repo, build_researcher, [draft(("16 tuổi", [K1]))] * 2, turns=2)
    store = FakeConversationStore()
    list(ChatTurn(graph, store, "t", "Câu 1?", TurnOptions(vai="ke_toan")))
    list(ChatTurn(graph, store, "t", "Câu 2?", TurnOptions(vai="luat_su")))
    assert ["Kế toán" in s for s in model.systems] == [True, True, False, False]
    assert ["Luật sư" in s for s in model.systems] == [False, False, True, True]
    first, second = (messages[-1].content for _, messages in model.inputs)
    assert "Viết cho vai: Kế toán" in first and "Viết cho vai: Luật sư" in second
    saved = [m["meta"]["vai"] for m in store.get("t")["messages"] if m["role"] == "assistant"]
    assert saved == ["ke_toan", "luat_su"]


def test_multi_agent_researcher_searches_and_writer_writes_for_the_role(repo):  # noqa: F811
    graph, model = spy(repo, build_multi_agent,
                       [notes(("16 tuổi", [K1])), draft(("16 tuổi", [K1]))])
    list(ChatTurn(graph, FakeConversationStore(), "t", "Câu?",
                  TurnOptions(mode="multi", vai="lap_trinh")))
    (_, notes_in), (_, writer_in) = model.inputs
    assert all("Lập trình viên" in s for s in model.systems)
    assert "Lập trình viên" not in notes_in[0].content  # the handoff stays neutral
    assert "Viết cho vai: Lập trình viên" in writer_in[0].content


def test_invented_citation_is_still_dropped_for_a_role(repo):  # noqa: F811
    bad = draft(("Bịa", ["khong-co"]))
    graph, _ = spy(repo, build_researcher, [bad, bad])
    turn = ChatTurn(graph, FakeConversationStore(), "t", "Câu?", TurnOptions(vai="luat_su"))
    list(turn)
    assert not turn.message["answer"]["can_cu"]


def test_pick_a_role_ask_a_sample_then_ask_again_as_another(ui):  # noqa: F811
    _, store, _ = ui
    at = AppTest.from_file(APP, default_timeout=30).run()
    picker = next(g for g in at.button_group if g.label == "Trả lời cho")
    picker.set_value("ke_toan").run()
    assert not at.exception and at.session_state.vai == "ke_toan"
    sample = PERSONAS["ke_toan"].cau_hoi[0]
    next(b for b in at.button if b.label == sample).click().run()
    assert not at.exception
    assert any("Kế toán" in c.value for c in at.caption)

    at.button(key="ask_as|luat_su").click().run()
    assert not at.exception and at.session_state.vai == "luat_su"
    (conv,) = store.rows.values()
    asked = [m["text"] for m in conv["messages"] if m["role"] == "user"]
    roles = [m["meta"]["vai"] for m in conv["messages"] if m["role"] == "assistant"]
    assert asked == [sample, sample] and roles == ["ke_toan", "luat_su"]

    at.switch_page("views/documents.py").run()  # the choice survives a page change
    at.switch_page("views/chat.py").run()
    assert not at.exception and at.session_state.vai == "luat_su"
