# S5-05 · Ôn vấn đáp + tài liệu kiến trúc

**Status:** Review: tài liệu xong, chờ người dùng đọc  
**Trello:** https://trello.com/c/2arw64Wr

## Requirement

- Trả lời ngắn cho từng câu hỏi vấn đáp, mỗi câu trỏ về code hoặc DECISIONS.

## Acceptance criteria

- [x] Chunk phân cấp theo Điều/Khoản/Điểm, fallback
- [x] PDF scan: kiểm chất lượng chữ → OCR; vì sao không dùng pypdf
- [x] 1 collection + metadata thay vì mỗi luật 1 DB
- [x] Thiết kế 4 tool (`get_section` thay `get_article`), ảnh hưởng của docstring
- [x] Node / edge trong LangGraph, agent dừng khi nào
- [x] Agent khác function / workflow
- [x] Pipeline thay vì supervisor hay peer
- [x] Trả lời 3 phần để chống bịa
- [x] RAG không train model; đổi embedding phải index lại; vì sao OpenAI
- [x] Vì sao Streamlit; thay React không phải sửa agent
- [x] Mở sẵn: kiến trúc tổng thể, `rag-bang-chuyen.html`, `DECISIONS.md` (ghi ở đầu tài liệu)

## Cách kiểm tra

Đọc `docs/van-dap.md`

## Kết quả (2026-12-12)

- File: `docs/van-dap.md`; D-001 đến D-024 trong `DECISIONS.md`
