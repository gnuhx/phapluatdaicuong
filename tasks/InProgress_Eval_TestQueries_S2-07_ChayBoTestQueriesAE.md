# S2-07 · Chạy bộ test_queries A–E

**Status:** InProgress  
**Trello:** https://trello.com/c/YyKEINSj

## Requirement

- Chạy toàn bộ câu hỏi thử, lưu kết quả + tool đã gọi ra file để chấm thủ công.

## Acceptance criteria

- [x] Script `scripts/run_queries.py` đọc `tests/test_queries.md`, lưu `out/query_runs/*.jsonl` + báo cáo `.md` có cột chấm Đúng/Sai
- [x] Kiểm riêng: prompt injection (C3), không có căn cứ (C1), tên file sai (C2)
- [x] Nhóm D – BLHS: tuổi chịu TNHS; Điều bị sửa bởi Luật 12/2017 (nêu `sua_doi`); so sánh 2 Điều
- [ ] Nhóm E – QĐ 5400: diện tích 28.661,25 ha; số liệu Phụ lục 02; câu phân tích trả lời 3 phần + "cần thêm nguồn" (diện tích và số liệu đã đạt; bộ câu hỏi **chưa có** câu phân tích, đề xuất thêm E7)
- [x] Sửa prompt / docstring cho tới khi nhóm B–E ổn
- [x] Chạy thật cả bộ (chờ người dùng duyệt chi phí)

## Cách kiểm tra

`.venv/bin/python scripts/run_queries.py --dry-run`; chạy thật: `.venv/bin/python scripts/run_queries.py`

## Tiến độ (2026-12-12)

- Chạy thử 3 câu B2, C3, E1: đúng cả 3; 47k token vào / 1,7k ra, khoảng $0,043 (15,8k vào / 570 ra mỗi câu)
- Từ lần thử này đã sửa: bộ lọc đoán sai (D-017), hiểu nhãn "Bảng trang N"
- `tests/test_queries.md`: đổi tên tool cũ (`search_all`, `search_in_document`) sang tên mới; C7 sửa "4 file" thành 6 tài liệu
- Chờ duyệt chi phí chạy cả bộ 28 câu: ước tính khoảng $0,52 (theo số đo thật thì khoảng $0,40)
- Đã duyệt; chạy cả bộ 28 câu (`out/query_runs/20261212-111236.*`): 353k token vào / 16k ra, khoảng $0,34, 3,5 phút
- Tự chấm sơ bộ: **26/28 đúng**. Sai: B3 (agent nói kho không có luật, không tìm Điều 107 của 45/2019/QH14), D6 (tìm ngữ nghĩa không ra Điều 9)
- Chưa trọn: E2 đúng số nhưng trích Phụ lục 02 thay vì Điều 1 khoản 1; D2 không liệt kê các Điều; C2 gọi tool nhiều
- Sửa: `search_documents` khớp chính xác "Điều N" (D-019); thêm luật vào prompt (câu so sánh/"hợp pháp không" phải tìm cả luật; bản tóm tắt luật trong kho là nguồn hợp lệ)
- Chạy lại B3, D6, D1, C2 (`out/query_runs/20261212-111720.*`, khoảng $0,047): **đúng cả 4**. B3 so 30h/180h với 40h/200h (Điều 107), D6 nêu sửa bởi Luật 12/2017/QH14, hiệu lực 01/01/2018
- Tổng chi phí sprint 2: khoảng $0,43
- Người dùng chấm lại cột Đúng/Sai trong file `.md` trước khi chuyển Xong
