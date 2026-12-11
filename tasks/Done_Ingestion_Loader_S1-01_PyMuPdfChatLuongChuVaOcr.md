# S1-01 · Loader PyMuPDF + chất lượng chữ + OCR

**Status:** Done  
**Trello:** https://trello.com/c/lM6VsdoL

## Requirement

- Đọc đúng chữ Việt từ PDF có chữ và PDF scan; biết trang nào không đọc được.

## Acceptance criteria

- [x] BLHS không dính chữ
- [x] QĐ 5400 báo `needs_ocr` 37/37 trang
- [x] OCR tiếng Việt chạy không cần sudo, có cache
- [x] Bỏ footer lặp, số trang, watermark
- [x] Metadata có source, page, ocr, text_quality

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_real_documents.py`

## Ghi chú

Khác giả định của card: PyMuPDF cũng dính chữ trên BLHS, xem D-004.
