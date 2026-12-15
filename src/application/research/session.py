"""One chat turn: run the agent, stream its events, persist question + answer + steps.

UI-agnostic: Streamlit iterates a ChatTurn and draws each event as it arrives; React (Phase 2)
can do the same behind an SSE endpoint.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from src.application.research.events import AgentEvent, stream_events
from src.application.research.personas import DEFAULT
from src.domain.ports import ConversationStore

log = logging.getLogger(__name__)
ChartLookup = Callable[[list[str]], dict[str, Any]]  # cited chunk ids -> chart payload

LLM_NODES = {"agent", "researcher", "answer", "writer"}  # a "thought" here = one model call


@dataclass
class TurnOptions:
    mode: str = "single"  # single | multi (Researcher -> Writer)
    fusion: bool = False
    k: int = 5
    web: bool = False  # may use web_search when the store lacks a source
    vai: str = DEFAULT  # reader role, personas.py


def history_from(conversation: dict[str, Any] | None) -> list[BaseMessage]:
    """Earlier turns as messages: each question and the short answer it got."""
    out: list[BaseMessage] = []
    for m in (conversation or {}).get("messages", []):
        if m.get("role") == "user":
            out.append(HumanMessage(m["text"]))
        elif m.get("role") == "assistant" and m.get("answer"):
            out.append(AIMessage(m["answer"].get("tom_tat", "")))
    return out


def run_stats(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Counters shown under each answer: model calls, tool calls, tokens, seconds."""
    return {
        "llm": sum(1 for s in steps if (s["type"] == "thought" and s["node"] in LLM_NODES)
                   or s["type"] == "handoff"),  # the handoff is the note-taking model call
        "tool": sum(1 for s in steps if s["type"] == "tool_call"),
        "tok": sum(s.get("tokens", 0) for s in steps),
        "secs": round(sum(s.get("ms", 0) for s in steps) / 1000, 1),
    }


def checkpoint_key(thread_id: str, mode: str) -> str:
    """Checkpointer thread for one chat: the multi-agent graph keeps its own state (D-023)."""
    return thread_id if mode == "single" else f"{thread_id}:multi"


class ChatTurn:
    """Iterate to get AgentEvents live; afterwards `message` holds what was saved."""

    def __init__(self, graph, store: ConversationStore, thread_id: str, question: str,
                 options: TurnOptions | None = None, charts: ChartLookup | None = None):
        self.graph, self.store, self.thread_id = graph, store, thread_id
        self.charts = charts
        self.question, self.options = question, options or TurnOptions()
        self.message: dict[str, Any] | None = None

    def __iter__(self) -> Iterator[AgentEvent]:
        conversation = self.store.get(self.thread_id)
        if conversation is None:
            self.store.create(self.thread_id, self.question)
        self.store.append(self.thread_id, {"role": "user", "text": self.question})
        # The two graphs have different state, so each mode keeps its own checkpoint; switching
        # mode mid-conversation re-seeds the other one from the saved history.
        key = checkpoint_key(self.thread_id, self.options.mode)
        config = {"configurable": {"thread_id": key}}
        history = None if self._has_state(config) else history_from(conversation)

        steps, answer = [], None
        for event in stream_events(self.graph, self.question, config, history,
                                   self.options.vai):
            if event.type == "answer":
                answer = event.data
                steps.append({**event.to_dict(), "data": {}})  # the answer is stored once
            else:
                steps.append(event.to_dict())
            yield event

        o = self.options
        self.message = {"role": "assistant", "answer": answer, "steps": steps,
                        "meta": {"mode": o.mode, "fusion": o.fusion, "k": o.k, "web": o.web,
                                 "vai": o.vai,
                                 **run_stats(steps)}}
        chart = self._charts(answer)
        if chart:
            self.message["charts"] = chart  # saved with the message: history redraws it
        self.store.append(self.thread_id, self.message)

    def _charts(self, answer: dict[str, Any] | None) -> dict[str, Any]:
        """Look up precomputed charts for the cited chunks. Never breaks the answer."""
        if not (self.charts and answer):
            return {}
        try:
            return self.charts([c["id"] for c in answer.get("can_cu") or []])
        except Exception as exc:  # charts are extra: a database hiccup must not lose the answer
            log.warning("chart lookup failed: %s", exc)
            return {}

    def _has_state(self, config: dict) -> bool:
        """True when the checkpointer already remembers this thread."""
        try:
            return bool(self.graph.get_state(config).values.get("messages"))
        except ValueError:  # graph compiled without a checkpointer
            return False
