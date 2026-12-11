# S1-04 · Chunk bảng phụ lục

**Status:** Done  
**Trello:** https://trello.com/c/7hbEanU4

## Requirement

- Số liệu trong bảng hỏi được, luôn kèm tên cột.

## Acceptance criteria

- [x] Đất cây xanh công cộng 2050 ra 687,37 ha trong chunk
- [x] Mọi chunk bảng lặp lại dòng tiêu đề cột
- [x] Metadata `kind: table`, `phu_luc`
- [x] Số chưa chắc chắn được gắn cờ `so_lieu_can_kiem`
- [ ] Hỏi qua agent (chờ Sprint 2)

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_real_documents.py -k qd5400`

## Ghi chú

Bản scan không dùng được `find_tables()`, nên tự dò đường kẻ bằng OpenCV. 47 số bị gắn cờ, Phụ lục 01 đọc kém nhất. Nên đối chiếu các số sẽ đem demo với bản gốc.
