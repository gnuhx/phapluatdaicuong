"""Citation check in plain code (no LLM): a cited id must exist and must have been read.

Which ids were read is worked out from the message history in application/research/verify.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.domain.contracts import AnswerDraft, Citation, LegalAnswer
from src.domain.ports import ChunkStore
from src.domain.text import excerpt


@dataclass
class VerifyResult:
    found: dict[str, Any] = field(default_factory=dict)  # id -> Chunk
    problems: dict[str, str] = field(default_factory=dict)  # id -> reason (Vietnamese)

    @property
    def ok(self) -> bool:
        return not self.problems


def check(draft: AnswerDraft, chunks: ChunkStore, seen: set[str]) -> VerifyResult:
    cited = list(dict.fromkeys(i for s in draft.theo_van_ban for i in s.can_cu))
    result = VerifyResult(found={c.id: c for c in chunks.get_by_ids(cited)} if cited else {})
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
    answer = LegalAnswer(**draft.model_dump(exclude={"theo_van_ban"}),
                         theo_van_ban=kept, can_cu=citations, canh_bao=warnings)
    if order and all(result.found[i].metadata.get("loai_van_ban") == "KHÁC" for i in order):
        answer.mien_tru = ""  # only internal documents (handbook, FAQ): no lawyer disclaimer
    return answer
