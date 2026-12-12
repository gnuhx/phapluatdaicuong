"""Shared by every page: cached connections, the agent graph, the sidebar.

Streamlit re-runs the whole script on every click, so anything expensive (MongoDB client,
compiled graph, checkpointer) lives in st.cache_resource and is built once per process.
"""

from __future__ import annotations

from typing import Any

import streamlit as st
from langgraph.checkpoint.memory import InMemorySaver

from src.agents.presenter import ago
from src.agents.session import TurnOptions
from src.config.settings import get_settings
from src.llm.factory import MissingConfig
from src.retrieval.conversation_store import MongoConversationStore
from src.retrieval.mongo_repository import MongoVectorRepository

settings = get_settings()
CHAT_PAGE = "views/chat.py"  # st.switch_page target, relative to streamlit_app.py
MODES = {"single": "Single agent", "multi": "Multi-agent (Researcher → Writer)"}


# ---- cached resources ---------------------------------------------------------------

@st.cache_resource
def get_repo() -> MongoVectorRepository | None:
    try:
        return MongoVectorRepository.connect(settings)
    except MissingConfig:
        return None  # no MONGODB_URI: preview-only mode


@st.cache_resource
def get_store() -> MongoConversationStore | None:
    repo = get_repo()
    return MongoConversationStore(repo.db) if repo else None


@st.cache_resource
def get_checkpointer() -> InMemorySaver:
    # One saver for every graph variant, so changing top-k keeps the conversation memory.
    return InMemorySaver()


@st.cache_resource
def get_researcher(k: int):
    from src.agents.single_agent import build_default_researcher

    return build_default_researcher(settings, get_checkpointer(), repo=get_repo(), k=k)


@st.cache_resource
def get_service():
    """DocumentService for reading sections in the UI (get_section does not embed)."""
    from src.ingestion.embedder import BatchEmbedder
    from src.llm.factory import get_embeddings
    from src.tools.document_service import DocumentService

    return DocumentService(get_repo(), BatchEmbedder(get_embeddings(settings)), settings.top_k)


@st.cache_data(ttl=60, show_spinner=False)
def documents() -> list[dict[str, Any]]:
    repo = get_repo()
    if repo is None:
        return []
    try:
        return sorted(repo.list_documents(), key=lambda d: d["source"])
    except Exception:  # database down: the sidebar shows a note instead of crashing
        return []


@st.cache_data(ttl=600, show_spinner=False)
def chunks_by_id(ids: tuple[str, ...]) -> dict[str, dict[str, Any]]:
    repo = get_repo()
    found = repo.get_by_ids(list(ids)) if repo else []
    return {c.id: {"text": c.text, "metadata": c.metadata} for c in found}


# ---- session state ------------------------------------------------------------------

def init_state() -> None:
    defaults = {"thread_id": None, "pending": None, "draft": None, "session_tokens": 0,
                "fusion": False, "mode": "single", "k": settings.top_k}
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def options() -> TurnOptions:
    s = st.session_state
    return TurnOptions(mode="single", fusion=False, k=s.k)  # Sprint 4 enables the other two


def ask(question: str) -> None:
    """Send a question as if the user typed it (suggestion buttons)."""
    st.session_state.pending = question


def prefill(question: str) -> None:
    """Put a question in the chat composer so the user can edit it before sending."""
    st.session_state.draft = question


def new_chat() -> None:
    st.session_state.thread_id = None
    st.session_state.draft = None


def open_chat(thread_id: str) -> None:
    st.session_state.thread_id = thread_id
    st.session_state.draft = None


# ---- sidebar --------------------------------------------------------------------------

def sidebar() -> None:
    store = get_store()
    with st.sidebar:
        if st.button("➕ Cuộc chat mới", width="stretch", on_click=new_chat):
            st.switch_page(CHAT_PAGE)

        st.markdown("**Lịch sử**")
        history(store)

        st.markdown("**Văn bản đã nạp**")
        docs = documents()
        if not docs:
            st.caption("Chưa có văn bản (hoặc chưa kết nối MongoDB).")
        for d in docs:
            st.caption(f"📄 {d.get('so_hieu') or d['source']} · {d.get('so_chunk', '?')} chunk",
                       help=d.get("ten"))

        st.markdown("**Cài đặt agent**")
        st.toggle("Fusion RAG (multi-query + RRF)", key="fusion", disabled=True,
                  help="Làm ở Sprint 4 (Bonus A).")
        st.radio("Chế độ", list(MODES), key="mode", format_func=MODES.get)
        if st.session_state.mode == "multi":
            st.caption("Multi-agent làm ở Sprint 4 (Bonus C). Tạm thời vẫn chạy Single agent.")
        st.slider("Số chunk mỗi lần search (top-k)", 1, 10, key="k")

        if st.session_state.thread_id and store:
            if st.button("🗑 Xoá cuộc chat đang mở", width="stretch"):
                store.delete(st.session_state.thread_id)
                new_chat()
                st.rerun()

        st.divider()
        st.caption(f"Model: {settings.chat_model} · DB: MongoDB Atlas")
        st.caption(f"Token phiên này: {st.session_state.session_tokens:,}".replace(",", "."))


def history(store) -> None:
    if store is None:
        st.caption("Chưa kết nối MongoDB.")
        return
    try:
        rows = store.recent()
    except Exception as exc:
        st.caption(f"Không đọc được lịch sử ({type(exc).__name__}).")
        return
    if not rows:
        st.caption("Chưa có cuộc chat nào.")
    current = st.session_state.thread_id
    for row in rows:
        label = f"💬 {row['title']}"
        if st.button(label, key=f"hist|{row['_id']}", width="stretch",
                     type="primary" if row["_id"] == current else "secondary",
                     help=f"{ago(row.get('updated_at'))} · {row.get('questions', 0)} câu hỏi",
                     on_click=open_chat, args=(row["_id"],)):
            st.switch_page(CHAT_PAGE)
