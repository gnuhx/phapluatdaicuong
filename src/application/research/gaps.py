"""Before an answer may say "cần thêm nguồn": has the agent really looked? (D-037)

Checked in code, because the prompt alone was not enough: the model reported a missing source
without any search, and stopped at the store when the web was available. Each step is asked for
at most once per question, so a source that does not exist costs a bounded number of calls.
"""

from __future__ import annotations

from typing import Any

from langchain_core.messages import BaseMessage, ToolMessage

from src.application.research.verify import current_turn

STORE_TOOL, WEB_TOOL = "search_documents", "web_search"
GAP_CHARS = 300

HINTS = {
    STORE_TOOL: ("Bạn vừa định trả lời là thiếu nguồn nhưng CHƯA tìm trong kho ở lượt này. Gọi "
                 "search_documents ngay (không đặt loai_van_ban, linh_vuc), rồi mới trả lời."),
    WEB_TOOL: ("Kho đã tìm mà vẫn thiếu phần dưới đây. Gọi web_search một lần cho phần thiếu "
               "quan trọng nhất, rồi mới trả lời. Phần thiếu là thông tin nội bộ công ty thì "
               "không tra web, trả lời luôn."),
}
LABELS = {STORE_TOOL: "tìm trong kho", WEB_TOOL: "tra web"}


def next_step(messages: list[BaseMessage], gaps: list[str], tools: set[str],
              done: list[str] | None) -> dict[str, Any]:
    """State update that sends the agent back to look once more, or {} to go on answering."""
    gaps = [g.strip() for g in gaps if g and g.strip()]
    if not gaps:
        return {}
    done = list(done or [])
    used = {m.name for m in current_turn(messages) if isinstance(m, ToolMessage)}
    for tool in (STORE_TOOL, WEB_TOOL):  # the web only after the store
        if tool in tools and tool not in used and tool not in done:
            missing = "; ".join(gaps)[:GAP_CHARS]
            return {"asked": [*done, tool],
                    "hint": f"\n\n{HINTS[tool]}\nPhần đang thiếu: «{missing}»"}
    return {}
