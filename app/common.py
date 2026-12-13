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
from src.core.interfaces import ConversationStore, Stores
from src.llm.factory import MissingConfig

settings = get_settings()
CHAT_PAGE = "views/chat.py"  # st.switch_page target, relative to streamlit_app.py
MODES = {"single": "Single agent", "multi": "Multi-agent (Researcher → Writer)"}


# ---- cached resources ---------------------------------------------------------------

@st.cache_resource
def get_stores() -> Stores | None:
    """Every MongoDB store on one connection (built in src/bootstrap.py)."""
    from src.bootstrap import connect_stores

    try:
        return connect_stores(settings)
    except MissingConfig:
        return None  # no MONGODB_URI: preview-only mode


@st.cache_resource
def get_store() -> ConversationStore | None:
    stores = get_stores()
    return stores.conversations if stores else None


@st.cache_resource
def get_checkpointer() -> InMemorySaver:
    # One saver for every graph variant, so changing top-k keeps the conversation memory.
    return InMemorySaver()


@st.cache_resource
def get_agent(mode: str, fusion: bool, k: int):
    """One compiled graph per (mode, fusion, top-k); all share the checkpointer."""
    from src.agents.wiring import build_agent

    return build_agent(settings, mode, fusion=fusion, k=k, stores=get_stores(),
                       checkpointer=get_checkpointer())


@st.cache_resource
def get_service():
    """DocumentService for reading sections in the UI (get_section does not embed)."""
    from src.ingestion.embedder import BatchEmbedder
    from src.llm.factory import get_embeddings
    from src.tools.document_service import DocumentService

    stores = get_stores()
    return DocumentService(stores.chunk_store, stores.catalog,
                           BatchEmbedder(get_embeddings(settings)), settings.top_k)


@st.cache_resource
def get_charts():
    """Chart data (impact matrix, land-use tables); None without MongoDB."""
    from src.tools.charts import ChartService

    stores = get_stores()
    return ChartService(stores.impact_store, stores.chunk_store) if stores else None


@st.cache_data(ttl=60, show_spinner=False)
def documents() -> list[dict[str, Any]]:
    stores = get_stores()
    if stores is None:
        return []
    try:
        return sorted(stores.catalog.list_documents(), key=lambda d: d["source"])
    except Exception:  # database down: the sidebar shows a note instead of crashing
        return []


@st.cache_data(ttl=600, show_spinner=False)
def chunks_by_id(ids: tuple[str, ...]) -> dict[str, dict[str, Any]]:
    stores = get_stores()
    found = stores.chunk_store.get_by_ids(list(ids)) if stores else []
    return {c.id: {"text": c.text, "metadata": c.metadata} for c in found}


# ---- session state ------------------------------------------------------------------

def init_state() -> None:
    defaults = {"thread_id": None, "pending": None, "draft": None, "session_tokens": 0,
                "fusion": False, "mode": "single", "k": settings.top_k}
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def options() -> TurnOptions:
    s = st.session_state
    return TurnOptions(mode=s.mode, fusion=s.fusion, k=s.k)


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
        st.toggle("Fusion RAG (multi-query + RRF)", key="fusion", disabled=bool(settings.mcp_url),
                  help="Mỗi lần search, LLM viết lại câu hỏi thành vài câu dùng từ pháp lý, "
                       "tìm song song rồi gộp bằng RRF. Tốn thêm 1 lần gọi LLM mỗi lần search.")
        st.radio("Chế độ", list(MODES), key="mode", format_func=MODES.get)
        st.slider("Số chunk mỗi lần search (top-k)", 1, 10, key="k")
        if settings.mcp_url:
            st.caption(f"🔌 Tool lấy từ MCP server ({settings.mcp_url}); Fusion do server quyết "
                       "định (FUSION_RAG).")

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
