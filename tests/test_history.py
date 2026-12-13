"""Deleting chats removes the saved conversation and the agent's checkpoints (both modes)."""

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph

from src.application.research.history import delete_all_conversations, delete_conversations
from tests.conftest import FakeConversationStore


def remembered(saver, *threads):
    graph = StateGraph(MessagesState)
    graph.add_node("echo", lambda s: {"messages": [("ai", "ok")]})
    graph.add_edge(START, "echo")
    graph.add_edge("echo", END)
    app = graph.compile(checkpointer=saver)
    for t in threads:
        app.invoke({"messages": [("user", "hi")]}, {"configurable": {"thread_id": t}})


def threads(saver):
    return {c.config["configurable"]["thread_id"] for c in saver.list(None)}


def test_delete_one_forgets_both_modes_and_keeps_others():
    store, saver = FakeConversationStore(), InMemorySaver()
    for t in ("a", "b"):
        store.create(t, t)
    remembered(saver, "a", "a:multi", "b")
    delete_conversations(store, saver, ["a"])
    assert list(store.rows) == ["b"] and threads(saver) == {"b"}
    delete_conversations(store, saver, ["a"])  # again: no error


def test_delete_all():
    store, saver = FakeConversationStore(), InMemorySaver()
    for t in ("a", "b"):
        store.create(t, t)
    remembered(saver, "a", "b:multi")
    assert delete_all_conversations(store, saver) == 2
    assert not store.rows and not threads(saver)
    assert delete_all_conversations(store, None) == 0
