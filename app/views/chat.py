"""Chat: question -> live agent steps in st.status -> 3-part answer with citations."""

from __future__ import annotations

import random
import uuid

import streamlit as st

from app import render
from app.common import (
    ask,
    ask_as,
    get_agent,
    get_charts,
    get_store,
    get_stores,
    options,
    page_header,
    pick_persona,
    settings,
)
from src.application.research.personas import DEFAULT, PERSONAS, persona
from src.application.research.presenter import meta_line, suggestion_tiers
from src.application.research.session import ChatTurn
from src.domain.errors import MissingConfig

WELCOME_SUGGESTIONS = 6


def persona_picker() -> None:
    """Who the answer is for. Applies to the next question; earlier answers keep their role."""
    # The key holds the current role: a change made elsewhere (ask_as) redraws the picker right.
    key = f"vai_pick|{st.session_state.vai}"
    st.pills("Trả lời cho", list(PERSONAS), default=st.session_state.vai, key=key,
             format_func=lambda k: PERSONAS[k].label, on_change=pick_persona, args=(key,))
    st.caption(persona(st.session_state.vai).mo_ta)


def other_roles(question: str, vai: str | None) -> None:
    """Under the last answer: the same question for another role, to compare."""
    with st.popover("🎭 Hỏi lại câu này với vai khác"):
        st.caption("Agent trả lời lại từ đầu (tốn thêm token).")
        for k, p in PERSONAS.items():
            if k != (vai or DEFAULT):
                st.button(p.label, key=f"ask_as|{k}", on_click=ask_as, args=(question, k),
                          width="stretch")


def welcome() -> None:
    stores = get_stores()
    try:
        pool = stores.catalog.all_suggestions() if stores else []
    except Exception:
        pool = []
    if not pool:
        st.info("Kho chưa có tài liệu nào để hỏi. Bước tiếp theo: vào **📂 Tài liệu → ⬆️ Nạp "
                "tài liệu**, nạp một văn bản, rồi quay lại đây.", icon="📭")
        st.page_link("views/documents.py", label="Mở trang Tài liệu", icon="📂")
        return
    st.markdown("Chọn một câu gợi ý hoặc gõ câu hỏi ở ô bên dưới.")
    if samples := persona(st.session_state.vai).cau_hoi:
        for i, q in enumerate(samples):
            st.button(q, key=f"sample|{st.session_state.vai}|{i}", on_click=ask, args=(q,),
                      width="stretch")
        return
    # Mix tiers and documents, stable within a session so buttons do not jump around.
    rng = random.Random(st.session_state.setdefault("welcome_seed", random.random()))
    tiers = suggestion_tiers(pool)
    picked = []
    for questions in tiers.values():
        picked += rng.sample(questions, min(2, len(questions)))
    cols = st.columns(2)
    for i, q in enumerate(picked[:WELCOME_SUGGESTIONS]):
        cols[i % 2].button(q, key=f"welcome|{i}", on_click=ask, args=(q,), width="stretch")


def composer_draft() -> str | None:
    """A question prefilled from the Tài liệu page: editable before it is sent."""
    draft = st.session_state.draft
    if not draft:
        return None
    with st.container(border=True):
        text = st.text_area("Câu hỏi soạn sẵn (sửa rồi gửi)", draft, key="draft_text")
        send, cancel = st.columns([1, 1])
        if send.button("Gửi", type="primary", width="stretch"):
            st.session_state.draft = None
            return text.strip() or None
        if cancel.button("Huỷ", width="stretch"):
            st.session_state.draft = None
            st.rerun()
    return None


def run(question: str) -> None:
    store = get_store()
    if st.session_state.thread_id is None:
        st.session_state.thread_id = uuid.uuid4().hex
    opts = options()
    st.session_state.web_once = False  # the button turns the web on for one question only
    try:
        graph = get_agent(opts.mode, opts.fusion, opts.k, opts.web)
    except MissingConfig as exc:
        st.error(f"{exc} Điền theo .env.example rồi chạy lại.")
        return
    except Exception as exc:  # e.g. MCP server not reachable
        st.error(f"Không khởi tạo được agent ({type(exc).__name__}: {exc}). "
                 + (f"Kiểm tra MCP server ở {settings.mcp_url}." if settings.mcp_url else ""))
        return
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        charts = get_charts()
        turn = ChatTurn(graph, store, st.session_state.thread_id, question, opts,
                        charts=charts.for_answer if charts else None)
        with st.status("Đang suy luận…", expanded=True) as status:
            draw = render.StepWriter()
            for ev in turn:
                if ev.type != "answer":
                    draw(ev.to_dict())
            meta = turn.message["meta"]
            failed = turn.message["answer"] is None
            who = "" if opts.vai == DEFAULT else f"{persona(opts.vai).label} · "
            status.update(label=f"{who}Quá trình suy luận · {meta_line(meta)}",
                          state="error" if failed else "complete", expanded=False)
    st.session_state.session_tokens += meta["tok"]
    st.rerun()  # redraw from the database: sidebar history, buttons with stable keys


page_header("⚖️", "Trợ lý văn bản pháp luật", "Hỏi về các văn bản trong kho. Agent tự tra "
            "cứu, trích dẫn Điều/Khoản và hiện từng bước suy luận.")
store = get_store()
if store is None:
    st.error("Chưa kết nối MongoDB (thiếu MONGODB_URI trong .env). Bước tiếp theo: điền "
             "MONGODB_URI vào .env rồi chạy lại; trang 📂 Tài liệu vẫn xem trước chunk được.")
    st.stop()

persona_picker()
conversation = store.get(st.session_state.thread_id) if st.session_state.thread_id else None
messages = (conversation or {}).get("messages", [])
if conversation:
    st.markdown(f"**💬 {conversation['title']}**")
else:
    welcome()

for i, msg in enumerate(messages):
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            st.markdown(msg["text"])
        else:
            asked = messages[i - 1].get("text") if i and messages[i - 1]["role"] == "user" else None
            role = (msg.get("meta") or {}).get("vai")
            if role and role != DEFAULT:
                st.caption(f"Trả lời cho vai **{persona(role).label}**")
            render.assistant_message(msg, key=f"{st.session_state.thread_id}|{i}", question=asked)
            if asked and i == len(messages) - 1:
                other_roles(asked, role)

question = composer_draft()
typed = st.chat_input("Nhập câu hỏi về văn bản pháp luật…")
pending, st.session_state.pending = st.session_state.pending, None
question = question or typed or pending
if question:
    run(question)

st.caption(f"Model {settings.chat_model} · câu trả lời tổng hợp từ tài liệu trong kho.")
