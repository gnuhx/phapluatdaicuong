"""LLM query rewriting for Fusion RAG: everyday Vietnamese -> legal search phrases."""

from __future__ import annotations

import logging
from collections.abc import Callable

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

log = logging.getLogger(__name__)

REWRITE_PROMPT = """Bạn giúp tìm kiếm trong kho văn bản pháp luật Việt Nam.
Viết lại câu hỏi của người dùng thành {n} câu tìm kiếm khác nhau:
- Dùng từ ngữ pháp lý mà văn bản luật hay dùng (vd "bị bắt OT quá nhiều" -> "giới hạn số giờ \
làm thêm", "thỏa thuận làm thêm giờ với người lao động").
- Mỗi câu nhìn vấn đề từ một góc khác (quy định chung, giới hạn, quyền của người lao động, chế tài).
- Ngắn gọn, không trả lời câu hỏi, không bịa số Điều."""


class Variants(BaseModel):
    bien_the: list[str] = Field(description="Các câu tìm kiếm viết lại, mỗi câu dưới 20 từ")


def make_rewriter(llm: BaseChatModel, n: int = 4) -> Callable[[str], list[str]]:
    model = llm.with_structured_output(Variants)
    system = SystemMessage(REWRITE_PROMPT.format(n=n))

    def rewrite(query: str) -> list[str]:
        try:
            out = model.invoke([system, HumanMessage(query)])
        except Exception:  # rewriting is an optimisation: fall back to the plain query
            log.exception("query rewrite failed")
            return []
        seen, variants = {query.strip().lower()}, []
        for v in (out.bien_the if out else []):
            v = " ".join(v.split())
            if v and v.lower() not in seen:
                seen.add(v.lower())
                variants.append(v)
        return variants[:n]

    return rewrite
