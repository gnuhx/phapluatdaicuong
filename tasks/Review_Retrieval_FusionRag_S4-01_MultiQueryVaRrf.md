# S4-01 · Bonus A – Fusion RAG (multi-query + RRF)

**Status:** Review: code xong, đã test, đã chạy thật; chờ người dùng review trước khi commit  
**Trello:** https://trello.com/c/TuV7pDcT

## Requirement

- Đặt bên trong `search_documents` (workflow, không phải agent).

## Acceptance criteria

- [x] LLM viết lại câu hỏi thành 4 biến thể dùng từ ngữ pháp lý (`src/application/documents/query_rewriter.py`)
- [x] Search song song (`asyncio.gather` + `asyncio.to_thread`), embed 5 câu trong 1 lần gọi
- [x] RRF: điểm = Σ 1/(60 + hạng), lấy top-k (`src/application/documents/fusion.py`)
- [x] Trả về cả các biến thể (`bien_the`) để UI hiển thị (🔀 trong khung suy luận)
- [x] Demo: bật/tắt với câu văn nói "bị bắt OT quá nhiều" (chạy thật bằng `scripts/ask.py`, có và không có `--fusion`)

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_fusion.py`; thử: `.venv/bin/python scripts/ask.py --fusion "Bị bắt OT quá nhiều thì sao?"`

## Kết quả (2026-12-12)

- File: `src/application/documents/fusion.py`, `src/application/documents/query_rewriter.py`, `src/application/documents/document_service.py`, `src/application/research/events.py`
- Sửa kèm lỗi top-k: tool khai báo `k=5` nên slider không có tác dụng (D-021)
- Chạy thật 2026-12-12, câu "Bị bắt OT quá nhiều thì sao?" (khoảng $0,03 cho cả 3 cấu hình):
  - Tắt Fusion: 1 lần search, top D107 (0,81) → D98 → D114; 8,7k token
  - Bật Fusion: 4 biến thể ("Giới hạn số giờ làm thêm…", "Quyền người lao động từ chối làm thêm giờ", "Chế tài vi phạm…"), top D107 → D114 → D113; 8,7k token
  - Multi-agent: handoff 1 phát hiện + 2 chỗ thiếu nguồn, Writer trích D107; 9,0k token
  - Cả 3 đều đúng, trích Điều 107. Với câu này Fusion không đổi kết quả nhiều, vì agent đã tự viết câu tìm bằng từ pháp lý ("làm thêm giờ giới hạn…") trước khi gọi tool
