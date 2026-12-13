"""Graph state of the Researcher agent."""

from __future__ import annotations

from typing import Any

from langgraph.graph import MessagesState


class ResearchState(MessagesState):
    draft: dict[str, Any] | None  # AnswerDraft from the model, before verification
    answer: dict[str, Any] | None  # LegalAnswer after verification
    attempts: int  # answer rewrites caused by invalid citations
    feedback: str | None  # why the last draft was rejected
    usage: dict[str, int] | None  # tokens of the last structured-answer call
