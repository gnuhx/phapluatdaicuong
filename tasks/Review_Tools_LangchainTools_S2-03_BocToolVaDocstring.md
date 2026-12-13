# S2-03 · Bọc tool LangChain + docstring

**Status:** Review: code xong, đã test, chờ người dùng review trước khi commit  
**Trello:** https://trello.com/c/YZkxK8Ku

## Requirement

- LLM chọn tool dựa vào docstring, nên docstring phải nói rõ khi nào dùng và tham số nghĩa là gì.

## Acceptance criteria

- [x] `@tool` cho 4 hàm, docstring tiếng Việt: khi nào dùng, ví dụ tham số
- [x] Output gọn: `id` (dùng để trích dẫn), `van_ban`, `vi_tri` (Điều/Khoản), trích đoạn ngắn, cảnh báo số liệu OCR
- [x] Lỗi trong tool trả về thông báo cho agent, không ném exception

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_tools.py`

## Kết quả (2026-12-12)

- File: `src/infrastructure/tools/langchain_tools.py`
- Output JSON: `id`, `van_ban`, `ten`, `vi_tri` (Chương > Điều > Khoản), `tieu_de`, `trich`, `score`, `sua_doi`, `canh_bao` (số đọc từ bản scan)
- Lỗi tra cứu → `{"loi": "..."}` bằng tiếng Việt; lỗi hệ thống (DB timeout) cũng không làm sập vòng lặp agent
