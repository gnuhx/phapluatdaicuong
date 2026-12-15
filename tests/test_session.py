"""ChatTurn: live events, persisted conversation, follow-up memory (no OpenAI, no MongoDB)."""

from langgraph.checkpoint.memory import InMemorySaver

from src.application.documents.document_service import DocumentService
from src.application.research.session import ChatTurn, TurnOptions, history_from, run_stats
from src.application.research.single_agent import build_researcher
from src.infrastructure.llm.embedder import BatchEmbedder
from src.infrastructure.tools.langchain_tools import make_tools
from tests.conftest import FakeConversationStore, FakeEmbedder
from tests.test_agent import K1, ScriptedModel, ai, call, draft, repo  # noqa: F401


def graph_for(repo, replies, drafts, checkpointer=None):  # noqa: F811
    model = ScriptedModel(replies=replies, drafts=drafts)
    tools = make_tools(DocumentService(repo.chunk_store, repo.catalog, FakeEmbedder()))
    return build_researcher(model, tools, repo.chunk_store, checkpointer), model


def script():
    return [ai("Tìm tuổi chịu TNHS.", call("search_documents", query="tuổi")), ai("Đủ.")]


def test_turn_streams_events_and_saves_question_answer_steps(repo):  # noqa: F811
    graph, _ = graph_for(repo, script(), [draft(("Từ đủ 16 tuổi", [K1]))])
    store = FakeConversationStore()
    turn = ChatTurn(graph, store, "t1", "Bao nhiêu tuổi chịu TNHS?", TurnOptions(k=7))
    events = list(turn)

    assert events[-1].type == "answer"
    conv = store.get("t1")
    assert conv["title"] == "Bao nhiêu tuổi chịu TNHS?"
    user, bot = conv["messages"]
    assert user == {"role": "user", "text": "Bao nhiêu tuổi chịu TNHS?"}
    assert bot["answer"]["can_cu"][0]["id"] == K1
    assert [s["type"] for s in bot["steps"]][:3] == ["thought", "tool_call", "tool_result"]
    assert bot["steps"][-1]["type"] == "answer" and bot["steps"][-1]["data"] == {}
    # 2 agent calls + 1 structured answer; 1 tool call; tokens 50 + 50 + 100
    assert bot["meta"] | {"secs": 0} == {"mode": "single", "fusion": False, "k": 7,
                                         "web": False, "vai": "chung",
                                         "llm": 3, "tool": 1, "tok": 200, "secs": 0}


def test_follow_up_uses_checkpointer_memory(repo):  # noqa: F811
    saver = InMemorySaver()
    graph, model = graph_for(repo, script() + script(),
                             [draft(("Từ đủ 16 tuổi", [K1])), draft(("Vẫn 16", [K1]))], saver)
    store = FakeConversationStore()
    list(ChatTurn(graph, store, "t1", "Câu 1?"))
    list(ChatTurn(graph, store, "t1", "Còn câu 2?"))
    texts = [m.content for m in graph.get_state({"configurable": {"thread_id": "t1"}})
             .values["messages"]]
    assert texts.count("Câu 1?") == 1 and "Còn câu 2?" in texts  # not seeded twice
    assert len(store.get("t1")["messages"]) == 4


def test_reopened_conversation_is_seeded_from_history(repo):  # noqa: F811
    store = FakeConversationStore()
    graph, _ = graph_for(repo, script(), [draft(("Từ đủ 16 tuổi", [K1]), tom_tat="16 tuổi.")],
                         InMemorySaver())
    list(ChatTurn(graph, store, "t1", "Câu 1?"))
    # app restarted: a fresh checkpointer knows nothing about t1
    graph2, _ = graph_for(repo, script(), [draft(("x", [K1]))], InMemorySaver())
    list(ChatTurn(graph2, store, "t1", "Câu 2?"))
    texts = [m.content for m in graph2.get_state({"configurable": {"thread_id": "t1"}})
             .values["messages"]]
    assert texts[:3] == ["Câu 1?", "16 tuổi.", "Câu 2?"]


def test_failed_run_is_saved_without_answer(repo):  # noqa: F811
    class Broken:
        def stream(self, *a, **k):
            raise RuntimeError("boom")

        def get_state(self, config):
            raise ValueError("no checkpointer")

    store = FakeConversationStore()
    turn = ChatTurn(Broken(), store, "t1", "Câu?")
    events = list(turn)
    assert [e.type for e in events] == ["error"]
    assert turn.message["answer"] is None and store.get("t1")["messages"][1]["steps"]


def test_history_from_and_run_stats():
    conv = {"messages": [{"role": "user", "text": "Q"},
                         {"role": "assistant", "answer": {"tom_tat": "A"}},
                         {"role": "assistant", "answer": None}]}
    assert [m.content for m in history_from(conv)] == ["Q", "A"]
    assert history_from(None) == []
    steps = [{"type": "thought", "node": "agent", "tokens": 10, "ms": 1500},
             {"type": "tool_call", "node": "agent"},
             {"type": "thought", "node": "answer", "tokens": 5, "ms": 500}]
    assert run_stats(steps) == {"llm": 2, "tool": 1, "tok": 15, "secs": 2.0}


def test_embedder_reports_progress_per_batch():
    class Fake:
        def embed_documents(self, texts):
            return [[0.0] for _ in texts]

    seen = []
    embedder = BatchEmbedder(Fake(), batch_size=2, counter=len)
    embedder.on_progress = lambda done, total: seen.append((done, total))
    embedder.embed(["a", "b", "c"])
    assert seen == [(2, 3), (3, 3)]


def test_charts_are_saved_with_the_answer_and_never_break_it(repo):  # noqa: F811
    store = FakeConversationStore()
    asked = []

    def charts(ids):
        asked.append(ids)
        return {"impacts": [{"rows": ["Người dưới 18 tuổi"]}]}

    graph, _ = graph_for(repo, script(), [draft(("Từ đủ 16 tuổi", [K1]))])
    list(ChatTurn(graph, store, "t1", "Câu 1?", charts=charts))
    assert asked == [[K1]]  # looked up by the cited chunk ids
    assert store.get("t1")["messages"][1]["charts"]["impacts"][0]["rows"] == ["Người dưới 18 tuổi"]

    def broken(ids):
        raise RuntimeError("db down")

    graph, _ = graph_for(repo, script(), [draft(("Từ đủ 16 tuổi", [K1]))])
    list(ChatTurn(graph, store, "t2", "Câu 1?", charts=broken))
    bot = store.get("t2")["messages"][1]
    assert bot["answer"] and "charts" not in bot
