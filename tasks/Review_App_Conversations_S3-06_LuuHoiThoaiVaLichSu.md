# S3-06 · Lưu hội thoại vào MongoDB + lịch sử chat ở sidebar

**Status:** Review: code xong, đã test, chờ người dùng review trước khi commit  
**Trello:** https://trello.com/c/cE1cGrsi

## Requirement

- Mở lại cuộc chat cũ vẫn thấy đủ câu trả lời và các bước suy luận.

## Acceptance criteria

- [x] Mỗi câu hỏi/trả lời ghi thêm vào `messages`; tiêu đề = câu hỏi đầu (cắt 40 ký tự theo từ)
- [x] Lưu cả `steps` (Thought/Action/Observation) và `meta` {mode, fusion, k, llm, tool, tok, secs}
- [x] Sidebar: "➕ Cuộc chat mới", lịch sử sắp theo `updated_at`, bấm để mở lại
- [x] Nút "🗑 Xoá cuộc chat đang mở"
- [x] `thread_id` trong `st.session_state`; checkpointer dùng cùng `thread_id` để hỏi nối tiếp; app khởi động lại thì nạp lại lịch sử từ `conversations` (D-020)

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_session.py tests/test_app.py`

## Kết quả (2026-12-12)

- File: `src/infrastructure/persistence/mongo/conversations.py`, `src/domain/ports.py` (`ConversationStore`), `src/application/research/session.py`
- Đã chạy thử trên Atlas: tạo, ghi, đọc lịch sử, xoá 1 cuộc chat tạm
