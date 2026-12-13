"""Drawing agent steps and answers. Used live (while streaming) and when reopening history."""

from __future__ import annotations

import json
from typing import Any

import streamlit as st

from app.common import ask, chunks_by_id
from src.application.research.presenter import PHASES, STEP_ICONS, cite_label, meta_line, phase_of
from src.domain.text import strip_breadcrumb

LONG_JSON = 400  # tool output longer than this goes into a collapsed st.json


# ---- steps (Thought / Action / Observation) ------------------------------------------

def step(ev: dict[str, Any]) -> None:
    """One event inside the st.status box."""
    kind, data = ev["type"], ev.get("data") or {}
    icon = STEP_ICONS.get(kind, "•")
    timing = " · ".join(x for x in (f"{ev['ms']} ms" if ev.get("ms") else "",
                                    f"{ev['tokens']} token" if ev.get("tokens") else "") if x)
    suffix = f"  :gray[{timing}]" if timing else ""
    if kind == "thought":
        st.markdown(f"{icon} **Thought** · {ev['content']}{suffix}")
    elif kind == "tool_call":
        st.markdown(f"{icon} **Action** · `{ev['content']}`")
    elif kind == "tool_result":
        st.markdown(f"{icon} **Observation** · {ev['content']}{suffix}")
        if data.get("variants"):
            lines = "\n".join(f"- {v}" for v in data["variants"])
            st.markdown(f"🔀 **Biến thể (Fusion RAG)**\n{lines}")
        payload = {k: v for k, v in data.items() if k not in ("name", "ids", "variants")}
        if payload and len(json.dumps(payload, ensure_ascii=False)) > LONG_JSON:
            st.json(payload, expanded=False)
    elif kind == "verify":
        st.markdown(f"{icon} **Verify** · {ev['content']}{suffix}")
    elif kind == "handoff":
        st.markdown(f"{icon} {ev['content']}{suffix}")
        if data:
            st.json(data, expanded=True)
    elif kind == "error":
        st.error(ev["content"])


class StepWriter:
    """Draws steps in order. Multi-agent runs get one bordered box per agent:
    🔎 Researcher, 📋 Bàn giao (the ResearchNotes JSON), ✍️ Writer."""

    def __init__(self):
        self.phase: str | None = None
        self.box = None

    def __call__(self, ev: dict[str, Any]) -> None:
        phase = phase_of(ev)
        if phase and phase != self.phase:
            self.phase, self.box = phase, st.container(border=True)
            self.box.markdown(f"**{PHASES[phase]}**")
        if self.box is None:
            step(ev)
        else:
            with self.box:
                step(ev)


def steps_box(steps: list[dict[str, Any]], meta: dict[str, Any] | None) -> None:
    """Replay of a finished run: a collapsed st.status with every step."""
    failed = any(s["type"] == "error" for s in steps)
    label = "Quá trình suy luận" + (f" · {meta_line(meta)}" if meta else "")
    with st.status(label, state="error" if failed else "complete", expanded=False):
        draw = StepWriter()
        for s in steps:
            if s["type"] != "answer":
                draw(s)


# ---- answer --------------------------------------------------------------------------

def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {x}" for x in items)


def warnings(items: list[str]) -> None:
    """One warning stays a warning; several fold into one closed box (not half the screen)."""
    if len(items) == 1:
        st.warning(items[0], icon="⚠️")
    elif items:
        with st.expander(f"⚠️ {len(items)} cảnh báo khi kiểm tra trích dẫn"):
            st.markdown(_bullets(items))


def answer(ans: dict[str, Any] | None, key: str) -> None:
    """Three blocks (empty ones hidden) + citations + disclaimer + follow-up buttons."""
    if not ans:
        st.warning("Không tạo được câu trả lời. Xem các bước ở trên để biết lý do.")
        return
    citations = ans.get("can_cu") or []
    index = {c["id"]: i for i, c in enumerate(citations, 1)}
    st.markdown(ans.get("tom_tat", ""))

    if ans.get("theo_van_ban"):
        with st.container(border=True):
            st.markdown("**📘 Theo văn bản**")
            lines = []
            for s in ans["theo_van_ban"]:
                refs = "".join(f"[{index[i]}]" for i in s.get("can_cu", []) if i in index)
                lines.append(f"- {s['noi_dung']} {refs}".rstrip())
            st.markdown("\n".join(lines))
    if ans.get("nhan_dinh"):
        st.info("**💭 Nhận định** (suy luận của AI, không phải nội dung văn bản)\n\n"
                + _bullets(ans["nhan_dinh"]))
    if ans.get("can_them_nguon"):
        st.warning("**❓ Cần thêm nguồn** (tài liệu trong kho không nói tới)\n\n"
                   + _bullets(ans["can_them_nguon"]))

    if citations:
        st.markdown("**Căn cứ**")
        full = chunks_by_id(tuple(c["id"] for c in citations))
        for c in citations:
            with st.expander(f"[{index[c['id']]}] {cite_label(c)}"):
                chunk = (full or {}).get(c["id"])
                st.caption(c.get("ten") or "")
                if chunk is None and full is not None:
                    st.caption("🗑 Tài liệu chứa đoạn này đã bị xoá khỏi kho; dưới đây là trích "
                               "đoạn lưu lúc trả lời.")
                st.markdown(strip_breadcrumb(chunk["text"]) if chunk else c.get("trich", ""))
                for note in (chunk or {}).get("metadata", {}).get("sua_doi") or []:
                    st.caption(f"✏️ Sửa đổi: {note}")
    warnings(ans.get("canh_bao") or [])
    if ans.get("mien_tru"):
        st.caption(f"_{ans['mien_tru']}_")

    follow = (ans.get("cau_hoi_goi_y") or [])[:3]
    if follow:
        cols = st.columns(len(follow))
        for i, (col, q) in enumerate(zip(cols, follow, strict=True)):
            col.button(q, key=f"{key}|goi_y|{i}", on_click=ask, args=(q,), width="stretch")


def assistant_message(msg: dict[str, Any], key: str) -> None:
    from app.charts import answer_charts

    steps_box(msg.get("steps") or [], msg.get("meta"))
    answer(msg.get("answer"), key)
    answer_charts(msg.get("charts"), key)
