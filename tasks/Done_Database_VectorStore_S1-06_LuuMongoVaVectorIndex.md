# S1-06 · Lưu MongoDB + Vector Search index

**Status:** Done  
**Trello:** https://trello.com/c/McL2qSKY

## Requirement

- Một collection `chunks` cho mọi văn bản, tìm được theo vector và lọc theo metadata.

## Acceptance criteria

- [x] Định nghĩa index cosine, đúng số chiều, đủ 4 filter field của card
- [x] Index thường cho so_hieu + path
- [x] Collection `documents` có mục lục và câu gợi ý
- [x] Tạo index và tìm thật trên Atlas (2026-12-12)

## Kết quả chạy thật

- Atlas MongoDB 8.0, DB `phapluatdaicuong`: tạo đủ `documents`, `chunks`, `manifest`, `conversations`
- Vector index `chunks_vector`: `READY`, `queryable: true`, 1536 chiều, cosine, filter `so_hieu`, `loai_van_ban`, `linh_vuc`, `con_hieu_luc`, `source`
- Index thường: `metadata.so_hieu + metadata.path`, `metadata.source`
- Từ container Docker: ghi 5 chunk vector giả, `$vectorSearch` có filter trả đúng chunk (score 1.0), `get_section` đúng, rồi xoá sạch. Không gọi OpenAI

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_ingest.py -k mongo`; chạy thật: `docker compose run --rm ingest` (tạo index nếu chưa có)
