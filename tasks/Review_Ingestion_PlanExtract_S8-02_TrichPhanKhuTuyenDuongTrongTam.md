# S8-02 · Trích dữ liệu không gian từ quyết định (phân khu, tuyến đường, trọng tâm, giai đoạn)

**Status:** Review: code xong, test với LLM giả; chưa chạy LLM thật  
**Trello:** https://trello.com/c/EfJAJUhe

## Requirement

Cùng nút "Tạo heatmap" của một quyết định: một lần bấm ra cả ma trận tác động lẫn dữ liệu bản đồ.

## Acceptance criteria

- [x] LLM (structured output `PlanItemList`) đọc từng Điều, liệt kê phân khu, tuyến đường (hiện trạng/mở mới/nâng cấp), trọng tâm, địa danh, giai đoạn hiện trạng/2030/2050
- [x] Code kiểm như D-026: `chunk_id` phải là đoạn đã đưa; `trich` nguyên văn ≥ 12 ký tự; sai thì **bỏ** (lý do trong D-035)
- [x] Số liệu quy mô (tổng diện tích, dân số theo mốc, cơ cấu đất) đọc từ chunk/bảng, không qua LLM
- [x] `plan_runs` + `plan_features` theo `sha256`; lỗi giữa chừng không lưu hash; trích lại giữ hình học đã có
- [x] Ước tính token hiện trước khi bấm, cộng chung với heatmap
- [x] `scripts/extract_impacts.py --map` / `--map-only`, có `--estimate`, `--force`
- [x] Test với chunk giả QĐ 5400 (LLM giả): trích đúng được giữ, trích bịa bị bỏ

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_plan_map.py`  
Chạy thật (tốn tiền, người dùng tự chạy): `.venv/bin/python scripts/extract_impacts.py qd5400.pdf --map-only --estimate` rồi bỏ `--estimate`.

## Kết quả (2026-12-14)

- File: `src/domain/plan_map.py`, `src/application/ingestion/plan_map.py`, `src/infrastructure/persistence/mongo/plan_store.py`, `src/domain/ports.py` (`PlanStore`), `app/views/documents.py` (`extract`), `scripts/extract_impacts.py`
- Kiểm số liệu trên QĐ 5400 thật (không LLM): 28.661,25 ha; dân số 332.709 / 490.800 / 850.000; ước tính bản đồ 12 lần gọi, ~25k token vào (thô)
