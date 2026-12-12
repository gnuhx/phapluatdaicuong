# S3-02 · Streamlit: chat + st.status hiện từng bước agent

**Status:** InProgress: phần single agent xong; khung riêng cho multi-agent chờ Sprint 4  
**Trello:** https://trello.com/c/3KPSFx40

## Requirement

- Phần giám khảo nhìn nhiều nhất: hiện Thought → Action → Observation ngay khi tới.

## Acceptance criteria

- [x] `st.chat_input` + `st.chat_message`
- [x] Đọc event từ `stream_events()` (`graph.stream`, D-018), mỗi bước ghi vào `st.status` ngay khi tới
- [x] Hiện Thought, tên tool + input, output (`st.json` thu gọn cho dữ liệu dài)
- [ ] Multi-agent: 3 khung riêng 🔎 Researcher / 📋 Bàn giao / ✍️ Writer (cần multi-agent ở Sprint 4; event `handoff` đã có chỗ hiển thị)
- [x] Bộ đếm: số lần gọi LLM, gọi tool, token, thời gian (dưới mỗi câu trả lời + token cả phiên ở sidebar)

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_app.py tests/test_session.py`

## Kết quả (2026-12-12)

- File: `app/views/chat.py`, `app/render.py`, `src/agents/session.py` (`ChatTurn`, `run_stats`)
- Chạy xong thì `st.rerun()` để vẽ lại từ DB: lịch sử ở sidebar cập nhật, key của nút ổn định
