# S3-05 · Streamlit: trang Upload + Chunk inspector

**Status:** InProgress: code xong, đã test; chờ chạy demo upload thật (tốn tiền embed)  
**Trello:** https://trello.com/c/bavq9Rzo

## Requirement

- Nạp tài liệu ngay trong app và xem hệ thống đã cắt thành những chunk nào.

## Acceptance criteria

- [x] `st.file_uploader` (PDF/TXT/MD) → ingest ngay trong tiến trình app, có 3 điểm duyệt (S1-09)
- [x] `st.progress` khi đang embed (`BatchEmbedder.on_progress`)
- [x] Inspector: `st.dataframe` lọc theo văn bản, tìm theo tiêu đề / số Điều; chọn 1 dòng xem nguyên văn + metadata
- [ ] Demo: upload văn bản mới rồi hỏi ngay (có nút "Hỏi ngay về văn bản này"; chưa chạy thật)

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_app.py -k inspector tests/test_session.py -k progress`

## Kết quả (2026-12-12)

- File: `app/views/documents.py` (tab ⬆️), `app/views/inspector.py`, `src/infrastructure/llm/embedder.py`, `src/infrastructure/persistence/mongo/` (`list_chunks`)
- Đã chạy thử trên Atlas (chỉ đọc): inspector hiện 138 chunk BLHS
