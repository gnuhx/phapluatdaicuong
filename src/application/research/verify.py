"""What the tools returned in this turn: chunk ids (`seen`, for domain.citations.check) and
web pages (`seen_pages`, for domain.citations.check_web)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta, timezone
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


def seen_pages(messages: list[BaseMessage]) -> dict[str, dict[str, Any]]:
    """url -> page dict for every page web_search returned during this turn.

    The page text is the trimmed `noi_dung` the model actually read, so a quote must come from
    what was in its context, not from the part of the page that was cut away.
    """
    pages: dict[str, dict[str, Any]] = {}
    for m in current_turn(messages):
        if not isinstance(m, ToolMessage) or m.name != "web_search":
            continue
        try:
            value = json.loads(m.content)
        except (TypeError, ValueError):
            continue
        for page in value.get("ket_qua_web", []) if isinstance(value, dict) else []:
            if isinstance(page, dict) and page.get("url"):
                pages.setdefault(page["url"], page)
    return pages


def today() -> str:
    """Access date stamped on web citations, in Vietnam time (the server runs in UTC)."""
    return datetime.now(UTC).astimezone(timezone(timedelta(hours=7))).date().isoformat()
