# S2-05 · Structured output (3 phần) + Verify trích dẫn

**Status:** Review: code xong, đã test, chờ người dùng review trước khi commit  
**Trello:** https://trello.com/c/wMFatTK6

## Requirement

- Câu trả lời tách rõ: điều văn bản nói (có căn cứ) / nhận định của AI / điều cần thêm nguồn.
- Trích dẫn được kiểm bằng code, không tin LLM.

## Acceptance criteria

- [x] Pydantic `LegalAnswer`: `theo_van_ban` (mỗi ý có căn cứ), `nhan_dinh`, `can_them_nguon`, `can_cu[]`, `cau_hoi_goi_y[]`
- [x] Câu tra cứu đơn giản: `nhan_dinh`, `can_them_nguon` để trống
- [x] Node `verify` (code, không LLM): mỗi chunk id được trích phải có trong MongoDB và đã được tool trả về ở lượt này
- [x] Sai thì sinh lại 1 lần; vẫn sai thì bỏ citation đó và cảnh báo
- [x] Dòng miễn trừ: thông tin tham khảo, không thay tư vấn luật sư

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_agent.py -k verify`

## Kết quả (2026-12-12)

- File: `src/domain/contracts.py` (`AnswerDraft`, `LegalAnswer`, `to_markdown`), `src/domain/citations.py`
- Thêm trường `tom_tat` (trả lời thẳng 1-3 câu) để UI hiện ngay; `can_cu` do code dựng từ DB, không để LLM tự viết
- Verify chặt hơn card: id phải đã được tool trả về trong lượt này (D-016)
- Chạy thật: C3, E1 không có nhận định thừa; B2 có `nhan_dinh` cho phần so sánh
