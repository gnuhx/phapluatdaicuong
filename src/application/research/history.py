"""Delete chat history: the saved conversation *and* the agent's memory of it.

`conversations` (MongoDB) is what the sidebar lists; the LangGraph checkpointer is what the
agent remembers. Deleting only the first would let a reused thread id resume the old talk.
Each chat has two checkpoint threads, one per mode (session.checkpoint_key, D-023).
"""

from __future__ import annotations

from collections.abc import Iterable

from langgraph.checkpoint.base import BaseCheckpointSaver

from src.application.research.session import checkpoint_key
from src.domain.ports import ConversationStore

MODES = ("single", "multi")


def delete_conversations(store: ConversationStore, checkpointer: BaseCheckpointSaver | None,
                         thread_ids: Iterable[str]) -> None:
    for thread_id in thread_ids:
        store.delete(thread_id)
        if checkpointer is not None:
            for mode in MODES:
                checkpointer.delete_thread(checkpoint_key(thread_id, mode))


def delete_all_conversations(store: ConversationStore,
                             checkpointer: BaseCheckpointSaver | None) -> int:
    """Everything, for every user (admin only in the UI). Returns conversations removed."""
    removed = store.delete_all()
    if checkpointer is not None:
        threads = {c.config["configurable"]["thread_id"] for c in checkpointer.list(None)}
        for thread in threads:
            checkpointer.delete_thread(thread)
    return removed
