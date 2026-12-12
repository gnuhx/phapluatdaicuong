"""Citation check in plain code (no LLM): a cited id must exist and must have been read."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import BaseMessage, HumanMessage, ToolMessage

from src.agents.contracts import AnswerDraft, Citation, LegalAnswer
from src.core.interfaces import VectorRepository
from src.tools.document_service import excerpt


@dataclass
class VerifyResult:
    found: dict[str, Any] = field(default_factory=dict)  # id -> Chunk
    problems: dict[str, str] = field(default_factory=dict)  # id -> reason (Vietnamese)

    @property
    def ok(self) -> bool:
        return not self.problems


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


def check(draft: AnswerDraft, repo: VectorRepository, seen: set[str]) -> VerifyResult:
    cited = list(dict.fromkeys(i for s in draft.theo_van_ban for i in s.can_cu))
    result = VerifyResult(found={c.id: c for c in repo.get_by_ids(cited)} if cited else {})
    for i in cited:
        if i not in result.found:
            result.problems[i] = "không có trong cơ sở dữ liệu"
        elif i not in seen:
            result.problems[i] = "chưa được tool trả về trong lượt này"
    for s in draft.theo_van_ban:
        if not s.can_cu:
            result.problems[f"«{s.noi_dung[:40]}…»"] = "ý theo văn bản nhưng không có căn cứ"
    return result


def finalize(draft: AnswerDraft, result: VerifyResult) -> LegalAnswer:
    """Drop invalid citations (and statements left without any), resolve the rest."""
    warnings, kept = [], []
    for s in draft.theo_van_ban:
        valid = [i for i in s.can_cu if i in result.found and i not in result.problems]
        if valid:
            kept.append(s.model_copy(update={"can_cu": valid}))
        else:
            warnings.append(f"Đã bỏ ý không có căn cứ hợp lệ: «{s.noi_dung}»")
    dropped = [i for i in result.problems if not i.startswith("«")]
    if dropped:
        warnings.append("Đã bỏ trích dẫn không hợp lệ: " + ", ".join(dropped))
    order = list(dict.fromkeys(i for s in kept for i in s.can_cu))
    citations = []
    for i in order:
        m = result.found[i].metadata
        citations.append(Citation(id=i, van_ban=m.get("so_hieu") or m.get("source"),
                                  ten=m.get("ten"), vi_tri=" > ".join(m.get("path", [])),
                                  trich=excerpt(result.found[i].text, 300)))
    if any(result.found[i].metadata.get("so_lieu_can_kiem") for i in order):
        warnings.append("Có số liệu đọc từ bản scan chưa chắc chắn: nên đối chiếu bản gốc.")
    return LegalAnswer(**draft.model_dump(exclude={"theo_van_ban"}),
                       theo_van_ban=kept, can_cu=citations, canh_bao=warnings)
