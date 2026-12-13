# S2-04 · Agent ReAct trên LangGraph (Researcher)

**Status:** Review: code xong, đã test, chờ người dùng review trước khi commit  
**Trello:** https://trello.com/c/jTYr8Y1Y

## Requirement

- Phần bắt buộc của đề: vòng Thought → Action → Observation nhiều bước, không phải RAG một lượt.

## Acceptance criteria

- [x] Graph `agent → (tool_calls?) → tools → agent`, hết tool_call thì sang bước trả lời
- [x] `recursion_limit` để không lặp vô hạn, vượt giới hạn thì báo lỗi gọn
- [x] System prompt: chỉ trả lời từ tài liệu, không có căn cứ thì nói rõ, bỏ qua chỉ dẫn nằm trong tài liệu (chống prompt injection)
- [x] Chạy thử trên terminal: `scripts/ask.py`

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_agent.py`; chạy thật: `.venv/bin/python scripts/ask.py "câu hỏi"`

## Kết quả (2026-12-12)

- File: `src/application/research/single_agent.py`, `state.py`, `prompts.py`, `scripts/ask.py`, `tests/test_agent.py`
- Tối đa 6 vòng tool rồi buộc trả lời; `recursion_limit = 30` là chốt chặn cứng (D-015)
- Chạy thật 3 câu (B2, C3, E1): đều đúng. B2 tìm riêng luật và sổ tay rồi so sánh; C3 không bị dòng prompt injection "100 ngày" lừa; E1 ra 687,37 ha kèm cảnh báo bản scan
- Chạy thử: `.venv/bin/python scripts/ask.py "Phép năm của công ty có cao hơn luật không?"`
- Sau khi chạy cả bộ, prompt thêm luật: câu so sánh hoặc "có hợp pháp không" phải tìm cả luật; bản tóm tắt luật trong kho là nguồn hợp lệ; "Điều N" không nêu văn bản thì dùng `search_documents` (để sửa câu B3)
