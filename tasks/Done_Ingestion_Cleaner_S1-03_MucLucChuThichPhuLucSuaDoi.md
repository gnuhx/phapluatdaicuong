# S1-03 · Làm sạch theo loại văn bản

**Status:** Done  
**Trello:** https://trello.com/c/vEdab7kI

## Requirement

- Bỏ nhiễu trước khi cắt chunk và ghi lại mọi thứ đã bỏ.

## Acceptance criteria

- [x] Mục lục cuối file bị loại
- [x] Số chú thích bị xoá, số thật giữ nguyên
- [x] Phụ lục sửa đổi chuyển vào metadata `sua_doi`
- [x] Phụ lục 01/02/03 tách thành phần con
- [x] Log phần đã bỏ: `out/dropped.jsonl` và trang Tài liệu

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_cleaner.py`
