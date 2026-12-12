# S3-01 · Streamlit: khung app + sidebar + toggle

**Status:** Review: code xong, đã test, chờ người dùng review trước khi commit  
**Trello:** https://trello.com/c/fFO7y5tj

## Requirement

- `app/streamlit_app.py` gọi thẳng graph LangGraph, không có API ở giữa.

## Acceptance criteria

- [x] Multipage: `Chat`, `Tài liệu`, `Chunk inspector` (dùng `st.navigation`, trang nằm trong `app/views/`)
- [x] Sidebar: danh sách văn bản đã nạp (số hiệu + số chunk)
- [x] Toggle Fusion RAG, chọn Single / Multi-agent, slider top-k (top-k chạy thật; Fusion và Multi-agent có nút nhưng Sprint 4 mới nối vào)
- [x] Graph, kết nối MongoDB, checkpointer bọc trong `@st.cache_resource`
- [x] Trạng thái trong `st.session_state` (thread_id, top-k, token phiên)
- [x] `.streamlit/config.toml`: màu, font, bảng màu sáng + tối

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_app.py`; chạy: `docker compose up -d --build` rồi mở http://localhost:8501

## Kết quả (2026-12-12)

- File: `app/streamlit_app.py`, `app/common.py`, `.streamlit/config.toml`
- `get_researcher(k)` cache theo top-k; mọi biến thể dùng chung 1 checkpointer nên đổi top-k không mất ngữ cảnh (D-020)
