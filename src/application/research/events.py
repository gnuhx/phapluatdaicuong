"""Agent run -> a flat stream of events (Thought / Action / Observation / Answer).

The UI (Streamlit now, React later) and the terminal only consume AgentEvent, never LangGraph
internals. Uses graph.stream(stream_mode="updates"): one update per finished node, which is
exactly one reasoning step, so each event carries that step's duration and tokens.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.errors import GraphRecursionError

from src.application.research.gaps import LABELS
from src.application.research.single_agent import new_turn

EventType = Literal["thought", "tool_call", "tool_result", "web", "verify", "handoff",
                    "answer", "error"]
RECURSION_LIMIT = 30  # hard stop for the graph; the agent itself answers after 6 tool rounds


@dataclass
class AgentEvent:
    type: EventType
    node: str
    content: str
    data: dict[str, Any] = field(default_factory=dict)
    tokens: int = 0  # tokens of the model call behind this step (0 for tools / code)
    ms: int = 0  # wall time of the step

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def stream_events(graph, question: str, config: dict | None = None,
                  history: list | None = None, vai: str | None = None) -> Iterator[AgentEvent]:
    config = {"recursion_limit": RECURSION_LIMIT, **(config or {})}
    start = time.perf_counter()
    try:
        turn = new_turn(question, history, vai)
        for update in graph.stream(turn, config, stream_mode="updates"):
            now = time.perf_counter()
            ms, start = int((now - start) * 1000), now
            for node, out in update.items():
                yield from _events(node, out or {}, ms)
    except GraphRecursionError:
        yield AgentEvent("error", "graph", "Vượt quá số bước cho phép, dừng lại để tránh lặp "
                                           "vô hạn. Hãy hỏi cụ thể hơn.")
    except Exception as exc:  # surface every failure as an event, the UI must not crash
        yield AgentEvent("error", "graph", f"{type(exc).__name__}: {exc}"[:500])


def _events(node: str, out: dict[str, Any], ms: int) -> Iterator[AgentEvent]:
    if node in ("agent", "researcher"):
        msg: AIMessage = out["messages"][-1]
        tokens = (msg.usage_metadata or {}).get("total_tokens", 0)
        text = _text(msg.content)
        if msg.tool_calls:
            yield AgentEvent("thought", node, text or "Cần tra cứu thêm.", tokens=tokens, ms=ms)
            for call in msg.tool_calls:
                yield AgentEvent("tool_call", node, _call_label(call),
                                 data={"name": call["name"], "args": call["args"],
                                       "id": call["id"]})
        else:
            yield AgentEvent("thought", node, "Đã đủ thông tin, soạn câu trả lời.",
                             data={"draft": text}, tokens=tokens, ms=ms)
    elif node == "tools":
        for msg in out["messages"]:
            if isinstance(msg, ToolMessage) and msg.name == "web_search":
                summary, data = _summarize_web(msg)
                yield AgentEvent("web", node, summary, data={"name": msg.name, **data}, ms=ms)
            elif isinstance(msg, ToolMessage):
                summary, data = _summarize(msg)
                yield AgentEvent("tool_result", node, summary,
                                 data={"name": msg.name, **data}, ms=ms)
    elif node == "notes":
        notes = out.get("notes") or {}
        usage = out.get("usage") or {}
        if out.get("hint"):
            yield AgentEvent("thought", "researcher", _look_again(out),
                             tokens=usage.get("total_tokens", 0), ms=ms)
            return
        yield AgentEvent("handoff", node, f"Researcher bàn giao cho Writer: "
                                          f"{len(notes.get('findings', []))} phát hiện, "
                                          f"{len(notes.get('gaps', []))} chỗ thiếu nguồn.",
                         data=notes, tokens=usage.get("total_tokens", 0), ms=ms)
    elif node == "writer":
        usage = out.get("usage") or {}
        yield AgentEvent("thought", node, "Writer viết câu trả lời 3 phần chỉ từ ghi chú bàn "
                                          "giao (không có tool).",
                         tokens=usage.get("total_tokens", 0), ms=ms)
    elif node == "answer":
        usage = out.get("usage") or {}
        yield AgentEvent("thought", node, "Viết câu trả lời 3 phần (theo văn bản / nhận định / "
                                          "cần thêm nguồn).",
                         tokens=usage.get("total_tokens", 0), ms=ms)
    elif node == "verify":
        if out.get("answer"):
            answer = out["answer"]
            n = len(answer.get("can_cu", []))
            warn = answer.get("canh_bao") or []
            web = len(answer.get("tu_web") or [])
            yield AgentEvent("verify", node, f"Kiểm tra trích dẫn: {n} căn cứ hợp lệ"
                             + (f", {web} trích dẫn web khớp nguyên văn" if web else "")
                             + (f", {len(warn)} cảnh báo." if warn else "."),
                             data={"warnings": warn}, ms=ms)
            yield AgentEvent("answer", node, answer.get("tom_tat", ""), data=answer)
        elif out.get("hint"):
            yield AgentEvent("verify", node, _look_again(out), ms=ms)
        else:
            yield AgentEvent("verify", node, "Trích dẫn không hợp lệ, viết lại câu trả lời.",
                             data={"feedback": out.get("feedback")}, ms=ms)


def _look_again(out: dict[str, Any]) -> str:
    return f"Còn thiếu nguồn, quay lại {LABELS[out['asked'][-1]]} trước khi trả lời."


def _text(content: Any) -> str:
    if isinstance(content, list):  # content blocks
        return " ".join(b.get("text", "") for b in content if isinstance(b, dict)).strip()
    return str(content or "").strip()


def _call_label(call: dict) -> str:
    args = ", ".join(f"{k}={v!r}" for k, v in call["args"].items() if v not in (None, ""))
    return f"{call['name']}({args})"


def _summarize(msg: ToolMessage) -> tuple[str, dict[str, Any]]:
    try:
        value = json.loads(msg.content)
    except (TypeError, ValueError):
        return str(msg.content)[:200], {}
    if isinstance(value, dict) and "loi" in value:
        return f"Lỗi: {value['loi']}", {"error": value["loi"]}
    if isinstance(value, dict) and "ket_qua" in value:  # Fusion RAG
        hits, variants = value["ket_qua"], value.get("bien_the", [])
        top = ", ".join(v["id"] for v in hits[:3])
        summary = (f"Fusion RAG: {len(variants)} biến thể · {len(hits)} đoạn sau RRF, cao nhất: "
                   f"{top}")
        if value.get("kho_co_the_thieu"):
            summary = "⚠️ Kho có thể thiếu · " + summary
        elif value.get("ghi_chu"):
            summary = "🔁 Tìm lại bằng thuật ngữ pháp lý · " + summary
        return summary, {"ids": [v["id"] for v in hits], "variants": variants, "hits": hits,
                         "note": value.get("ghi_chu")}
    if isinstance(value, list) and value and "score" in value[0]:
        top = ", ".join(f"{v['id']} ({v['score']})" for v in value[:3])
        return f"{len(value)} đoạn, cao nhất: {top}", {"ids": [v["id"] for v in value],
                                                      "hits": value}
    if isinstance(value, list):
        return f"{len(value)} tài liệu: " + ", ".join(str(v.get("van_ban")) for v in value), \
            {"documents": value}
    if isinstance(value, dict) and "chunks" in value:
        return (f"{value['van_ban']} · {value['vi_tri']}: {len(value['chunks'])} đoạn"
                + (f" ({value['ghi_chu']})" if value.get("ghi_chu") else "")), \
            {"ids": [c["id"] for c in value["chunks"]], "section": value}
    if isinstance(value, dict) and "dan_chieu" in value:
        refs = [r["vi_tri"].rsplit(" > ", 1)[-1] for r in value["dan_chieu"]]
        return (f"Dẫn chiếu: {', '.join(refs)}" if refs else value.get("ghi_chu", "")), \
            {"ids": [r["id"] for r in value["dan_chieu"]], "related": value}
    return str(value)[:200], {"value": value}


def _summarize_web(msg: ToolMessage) -> tuple[str, dict[str, Any]]:
    """web_search result -> 'Web: 3 trang (2 chính thức): vbpl.vn, ...' plus the page list."""
    try:
        value = json.loads(msg.content)
    except (TypeError, ValueError):
        return "Web: " + str(msg.content)[:200], {}
    if "loi" in value:
        return f"Lỗi tra web: {value['loi']}", {"error": value["loi"]}
    pages = value.get("ket_qua_web", [])
    official = sum(1 for p in pages if p.get("chinh_thuc"))
    hosts = ", ".join(p.get("ten_mien", "") for p in pages)
    summary = (f"Tra web (ngoài kho): {len(pages)} trang, {official} chính thức"
               + (f": {hosts}" if hosts else ""))
    if any(p.get("nghi_chen_lenh") for p in pages):
        summary += " · ⚠️ có trang chứa câu ra lệnh cho trợ lý, đã cắt"
    links = [{k: p.get(k) for k in ("tieu_de", "url", "ten_mien", "chinh_thuc",
                                    "nguon_tham_khao", "nghi_chen_lenh") if p.get(k) is not None}
             for p in pages]
    return summary, {"query": value.get("truy_van"), "pages": links}


# ---- terminal ----------------------------------------------------------------------

STYLES = {"thought": ("💭", "cyan"), "tool_call": ("🔧", "yellow"),
          "tool_result": ("📄", "green"), "web": ("🌐", "bright_blue"), "verify": ("✅", "magenta"),
          "handoff": ("🤝", "blue"), "answer": ("💬", "bold white"), "error": ("❌", "red")}


def print_events(events: Iterator[AgentEvent], console=None) -> AgentEvent | None:
    """Colour log with rich: the fallback demo view if the UI breaks. Returns the answer."""
    from rich.console import Console
    from rich.markdown import Markdown
    from rich.panel import Panel

    from src.domain.contracts import LegalAnswer, to_markdown

    console = console or Console()
    total_tokens, total_ms, final = 0, 0, None
    for ev in events:
        total_tokens += ev.tokens
        total_ms += ev.ms
        icon, style = STYLES[ev.type]
        meta = " · ".join(x for x in (f"{ev.ms} ms" if ev.ms else "",
                                      f"{ev.tokens} token" if ev.tokens else "") if x)
        if ev.type == "answer":
            final = ev
            console.print(Panel(Markdown(to_markdown(LegalAnswer(**ev.data))),
                                title="💬 Trả lời", border_style="white"))
        else:
            console.print(f"{icon} [{style}]{ev.type:<11}[/] {ev.content}"
                          + (f"  [dim]({meta})[/]" if meta else ""))
    console.print(f"[dim]Tổng: {total_ms / 1000:.1f} s · {total_tokens} token chat[/]")
    return final
