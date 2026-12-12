# S2-01 · MongoVectorRepository ($vectorSearch + filter)

**Status:** Review: code xong, đã test, chờ người dùng review trước khi commit  
**Trello:** https://trello.com/c/5Fuc3Dct

## Requirement

- Tầng Repository (Ports & Adapters): agent và DocumentService không biết DB là gì.
- Tìm theo vector có lọc metadata, lấy chunk theo id và theo vị trí (Điều/Khoản/Mục/Phụ lục).

## Acceptance criteria

- [x] Interface `VectorRepository` trong `src/core/interfaces.py` (chỉ phần đọc)
- [x] `MongoVectorRepository.search`: `$vectorSearch` + `filter` theo `so_hieu` / `loai_van_ban` / `linh_vuc` / `source`
- [x] `get_by_ids`, `get_section(van_ban, labels)`, `list_documents()`
- [x] Kết quả tìm kiếm có `score` để hiển thị trên UI
- [x] Test bằng mock; chạy thật (chỉ đọc) trên Atlas

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_document_service.py`

## Kết quả (2026-12-12)

- File: `src/core/interfaces.py` (thêm `VectorRepository`), `src/retrieval/mongo_repository.py` (`get_by_ids`, `get_section(van_ban, labels)` nhận cả số hiệu lẫn tên file, `list_documents`), `tests/conftest.py`
- Chạy thật trên Atlas (chỉ đọc): `list_documents` ra 6 văn bản; `get_section` đúng với Điều, Khoản, Điểm, Phụ lục; `search` lọc theo `source` trả score 0,76 đến 0,81
