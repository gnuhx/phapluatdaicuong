"""Shared by every page: cached connections, the agent graph, the sidebar.

Streamlit re-runs the whole script on every click, so anything expensive (MongoDB client,
compiled graph, checkpointer) lives in st.cache_resource and is built once per process.
"""

from __future__ import annotations

import hmac
from typing import Any

import streamlit as st
from langgraph.checkpoint.memory import InMemorySaver

from src.application.documents.deletion import delete_document
from src.application.research.history import delete_all_conversations, delete_conversations
from src.application.research.personas import DEFAULT
from src.application.research.presenter import ago, by_day, clip
from src.application.research.session import TurnOptions
from src.bootstrap import get_settings
from src.domain.errors import MissingConfig
from src.domain.ports import ConversationStore, Stores

settings = get_settings()
CHAT_PAGE = "views/chat.py"  # st.switch_page target, relative to streamlit_app.py
DOCS_PAGE = "views/documents.py"
HISTORY_LIMIT = 30  # conversations listed in the sidebar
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
def get_agent(mode: str, fusion: bool, k: int, web: bool = False):
    """One compiled graph per (mode, fusion, top-k, web); all share the checkpointer."""
    from src.bootstrap import build_agent

    return build_agent(settings, mode, fusion=fusion, k=k, stores=get_stores(),
                       checkpointer=get_checkpointer(), web=web)


@st.cache_resource
def get_service():
    """DocumentService for reading sections in the UI (get_section does not embed)."""
    from src.bootstrap import document_service

    return document_service(settings, get_stores())


@st.cache_resource
def get_charts():
    """Chart data (impact matrix, land-use tables); None without MongoDB."""
    from src.bootstrap import chart_service

    stores = get_stores()
    return chart_service(stores) if stores else None


@st.cache_resource
def get_source_files():
    """Original files in data/raw + their OCR cache + the S3 tombstone list."""
    from src.bootstrap import source_files

    return source_files(settings)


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
def chunks_by_id(ids: tuple[str, ...]) -> dict[str, dict[str, Any]] | None:
    """Chunks still in the store; None without MongoDB (then nothing can be called deleted)."""
    stores = get_stores()
    if stores is None:
        return None
    found = stores.chunk_store.get_by_ids(list(ids))
    return {c.id: {"text": c.text, "metadata": c.metadata} for c in found}


# ---- session state ------------------------------------------------------------------

def init_state() -> None:
    defaults = {"thread_id": None, "pending": None, "draft": None, "session_tokens": 0,
                "delete_request": None,
                "vai": DEFAULT, "fusion": False, "web": False, "web_once": False, "mode": "single",
                "k": settings.top_k}
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def options() -> TurnOptions:
    s = st.session_state
    return TurnOptions(mode=s.mode, fusion=s.fusion, k=s.k, vai=s.vai,
                       web=web_enabled() and bool(s.web or s.web_once))


def ask(question: str) -> None:
    """Send a question as if the user typed it (suggestion buttons)."""
    st.session_state.pending = question


def ask_web(question: str) -> None:
    """Ask with the web on for this one question, whatever the sidebar switch says."""
    st.session_state.web_once = True
    ask(question)


def web_enabled() -> bool:
    """Can the agent search the web at all? Only with a Tavily key (D-032)."""
    return bool(settings.tavily_api_key and settings.tavily_api_key.get_secret_value())


def pick_persona(key: str) -> None:
    """The picker lives on the chat page only and Streamlit drops a widget's value when the
    page changes, so the choice is copied to `vai`. Clicking the active role keeps it."""
    st.session_state.vai = st.session_state.get(key) or st.session_state.vai


def ask_as(question: str, vai: str) -> None:
    """Ask the same question again for another role."""
    st.session_state.vai = vai
    ask(question)


def prefill(question: str) -> None:
    """Put a question in the chat composer so the user can edit it before sending."""
    st.session_state.draft = question


def page_header(icon: str, title: str, description: str) -> None:
    """Same header on every page: icon + title, then one line on what the page is for."""
    st.title(f"{icon} {title}")
    st.caption(description)


def is_admin() -> bool:
    """ADMIN_TOKEN set in .env/SSM and typed in the sidebar. No login: this is the only gate."""
    token = settings.admin_token.get_secret_value() if settings.admin_token else ""
    typed = st.session_state.get("admin_input") or ""
    return bool(token) and hmac.compare_digest(typed.encode(), token.encode())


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

        docs = documents()
        with st.expander(f"📄 Văn bản đã nạp ({len(docs)})", expanded=False):
            if not docs:
                st.caption("Chưa có văn bản (hoặc chưa kết nối MongoDB).")
            for d in docs:
                document_row(d)
            if docs and not is_admin():
                st.caption("🔐 " + delete_locked())

        st.markdown("**Cài đặt agent**")
        st.toggle("Fusion RAG (multi-query + RRF)", key="fusion", disabled=bool(settings.mcp_url),
                  help="Mỗi lần search, LLM viết lại câu hỏi thành vài câu dùng từ pháp lý, "
                       "tìm song song rồi gộp bằng RRF. Tốn thêm 1 lần gọi LLM mỗi lần search.")
        st.radio("Chế độ", list(MODES), key="mode", format_func=MODES.get)
        st.toggle("🌐 Tra web khi kho thiếu", key="web", disabled=not web_enabled(),
                  help="Tìm trong kho trước; còn thiếu nguồn thì agent tự tra internet. Mỗi lần "
                       "tra tốn thêm token và lượt Tavily.")
        if not web_enabled():
            st.caption("Cần `TAVILY_API_KEY` trong `.env` để bật tra web.")
        st.slider("Số chunk mỗi lần search (top-k)", 1, 10, key="k")
        if settings.mcp_url:
            st.caption(f"🔌 Tool lấy từ MCP server ({settings.mcp_url}); Fusion do server quyết "
                       "định (FUSION_RAG).")

        if st.session_state.thread_id and store and store.get(st.session_state.thread_id):
            st.button("🗑 Xoá cuộc chat đang mở", width="stretch", on_click=ask_delete,
                      args=([st.session_state.thread_id], "cuộc chat đang mở"))

        if settings.admin_token:
            with st.expander("🔐 Quản trị"):
                st.text_input("Mã quản trị", type="password", key="admin_input",
                              help="ADMIN_TOKEN trong .env (hoặc SSM trên EC2).")
                if st.session_state.get("admin_input"):
                    st.caption("✅ Đã mở quyền quản trị." if is_admin() else "❌ Sai mã.")

        st.divider()
        st.caption(f"Model: {settings.chat_model} · DB: MongoDB Atlas")
        st.caption(f"Token phiên này: {st.session_state.session_tokens:,}".replace(",", "."))

        if done := st.session_state.pop("deleted_doc", None):
            st.success(f"Đã xoá {done[0]} khỏi kho ({done[1]} file trên đĩa).")

    if st.session_state.get("delete_request") and store:  # one dialog at a time
        confirm_delete(store)
    elif st.session_state.get("doc_to_delete") and is_admin():
        confirm_delete_doc(st.session_state.doc_to_delete)


def delete_locked() -> str:
    """Why 🗑 is greyed out (D-030: no token, no deleting; the online demo is public)."""
    if not settings.admin_token:
        return "Đặt `ADMIN_TOKEN` trong `.env` rồi khởi động lại app để xoá được tài liệu."
    return "Nhập mã ở mục Quản trị bên dưới để xoá được tài liệu."


def document_row(d: dict[str, Any]) -> None:
    left, right = st.columns([6, 1], gap="small", vertical_alignment="center")
    left.caption(f"{d.get('so_hieu') or d['source']} · {d.get('so_chunk', '?')} chunk",
                 help=d.get("ten"))
    right.button("🗑", key=f"del_doc|{d['source']}", disabled=not is_admin(),
                 help=f"Xoá {d['source']} khỏi kho" if is_admin() else delete_locked(),
                 on_click=ask_delete_doc, args=(d["source"],))


def ask_delete_doc(source: str) -> None:
    st.session_state.doc_to_delete = source


def close_delete_doc() -> None:
    st.session_state.doc_to_delete = None
    st.session_state.pop("delete_doc_typed", None)
    documents.clear()
    chunks_by_id.clear()


@st.dialog("Xoá tài liệu khỏi kho?", on_dismiss=close_delete_doc)
def confirm_delete_doc(source: str) -> None:
    st.markdown(f"Sắp xoá **{source}**: mọi chunk, mục lục, câu gợi ý, ma trận tác động, "
                "file gốc, cache OCR và bản trên S3. Agent sẽ không trích được nữa. "
                "Không hoàn tác được.")
    typed = st.text_input("Gõ lại tên file để xác nhận", key="delete_doc_typed",
                          placeholder=source)
    yes, no = st.columns(2)
    if yes.button("Xoá vĩnh viễn", type="primary", key="confirm_delete_doc",
                  disabled=typed.strip() != source, width="stretch"):
        if is_admin():  # re-checked on the click itself
            result = delete_document(source, get_stores().ingest_writer, get_source_files())
            st.session_state.deleted_doc = (source, len(result.files))
        close_delete_doc()
        st.rerun()
    if no.button("Huỷ", key="cancel_delete_doc", width="stretch"):
        close_delete_doc()
        st.rerun()


def history(store) -> None:
    if store is None:
        st.caption("Chưa kết nối MongoDB.")
        return
    try:
        rows = store.recent(HISTORY_LIMIT)
    except Exception as exc:
        st.caption(f"Không đọc được lịch sử ({type(exc).__name__}).")
        return
    if not rows:
        st.caption("Chưa có cuộc chat nào. Gõ câu hỏi ở trang 💬 Chat để bắt đầu.")
    current = st.session_state.thread_id
    for day, items in by_day(rows):
        st.caption(day)
        for row in items:
            history_row(row, current)
    if rows and is_admin():
        many = f"{len(rows)}+" if len(rows) >= HISTORY_LIMIT else str(len(rows))
        st.button("🗑 Xoá tất cả lịch sử", key="del_all", width="stretch",
                  on_click=ask_delete, args=(None, f"toàn bộ {many} cuộc chat (của mọi người)"))


def history_row(row: dict[str, Any], current: str | None) -> None:
    label = f"💬 {clip(row['title'])}"
    left, right = st.columns([6, 1], gap="small", vertical_alignment="center")
    with left:
        if st.button(label, key=f"hist|{row['_id']}", width="stretch",
                     type="primary" if row["_id"] == current else "secondary",
                     help=f"{row['title']} · {ago(row.get('updated_at'))} · "
                          f"{row.get('questions', 0)} câu hỏi",
                     on_click=open_chat, args=(row["_id"],)):
            st.switch_page(CHAT_PAGE)
    right.button("🗑", key=f"del|{row['_id']}", help="Xoá cuộc chat này",
                 on_click=ask_delete, args=([row["_id"]], f"«{row['title']}»"))


def ask_delete(thread_ids: list[str] | None, label: str) -> None:
    """Open the confirmation dialog; None means every conversation."""
    st.session_state.delete_request = {"ids": thread_ids, "label": label}


@st.dialog("Xoá lịch sử chat?")
def confirm_delete(store: ConversationStore) -> None:
    request = st.session_state.delete_request
    st.markdown(f"Sắp xoá **{request['label']}**: cả nội dung đã lưu lẫn trí nhớ của agent. "
                "Không hoàn tác được.")
    yes, no = st.columns(2)
    if yes.button("Xoá", type="primary", key="confirm_delete", width="stretch"):
        ids = request["ids"]
        if ids is None:
            if is_admin():  # re-checked: the token may have been cleared meanwhile
                delete_all_conversations(store, get_checkpointer())
                new_chat()
        else:
            delete_conversations(store, get_checkpointer(), ids)
            if st.session_state.thread_id in ids:
                new_chat()
        st.session_state.delete_request = None
        st.rerun()
    if no.button("Huỷ", key="cancel_delete", width="stretch"):
        st.session_state.delete_request = None
        st.rerun()
