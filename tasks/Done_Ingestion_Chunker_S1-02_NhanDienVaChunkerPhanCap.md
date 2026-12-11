# S1-02 · Nhận diện loại văn bản + chunker phân cấp

**Status:** Done  
**Trello:** https://trello.com/c/843jv7Xx

## Requirement

- Một chunker dùng chung cho mọi văn bản luật, có fallback cho tài liệu khác.

## Acceptance criteria

- [x] BLHS: 107/107 Điều, 12 Chương
- [x] Không chunk nào quá 2000 ký tự
- [x] Nhận đúng số hiệu, loại, ngày, cơ quan của QĐ 5400
- [x] Id cố định, không trùng
- [x] Câu trích dẫn "Chương XIII và..." không bị nhận nhầm là tiêu đề
- [x] FAQ, sổ tay dùng fallback, ghi `chunk_strategy`

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_chunkers.py tests/test_real_documents.py`

## Ghi chú

Điểm ngắn được gộp trong một id, ví dụ `::K1::a-d`.
