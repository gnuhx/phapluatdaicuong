"""Which chunk ids the tools returned in this turn: the `seen` set for domain.citations.check."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import BaseMessage, HumanMessage, ToolMessage


def current_turn(messages: list[BaseMessage]) -> list[BaseMessage]:
    """Messages after the latest user question."""
    for i in range(len(messages) - 1, -1, -1):
        if isinstance(messages[i], HumanMessage):
            return messages[i:]
    return messages


def seen_ids(messages: list[BaseMessage]) -> set[str]:
    """Every chunk id that a tool returned during this turn."""
    ids: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            if isinstance(value.get("id"), str):
                ids.add(value["id"])
            for v in value.values():
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)

    for m in current_turn(messages):
        if isinstance(m, ToolMessage):
            try:
                walk(json.loads(m.content))
            except (TypeError, ValueError):
                continue
    return ids
