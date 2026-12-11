# S1-06 · Lưu MongoDB + Vector Search index

**Status:** Review: code xong và test bằng mock, chờ chạy thật với khoá API  
**Trello:** https://trello.com/c/McL2qSKY

## Requirement

- Một collection `chunks` cho mọi văn bản, tìm được theo vector và lọc theo metadata.

## Acceptance criteria

- [x] Định nghĩa index cosine, đúng số chiều, đủ 4 filter field của card
- [x] Index thường cho so_hieu + path
- [x] Collection `documents` có mục lục và câu gợi ý
- [ ] Tạo index và tìm thật trên Atlas

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_ingest.py -k mongo`; chạy thật: `.venv/bin/python scripts/ingest.py --auto`
