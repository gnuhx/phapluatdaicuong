# S1-09 · Human-in-the-loop: 3 điểm duyệt

**Status:** Done  
**Trello:** https://trello.com/c/hw2TNoGK

## Requirement

- Người dùng duyệt ở 3 chỗ dễ sai, phần còn lại tự chạy.

## Acceptance criteria

- [x] ① Sửa được loại, số hiệu, ngày ban hành
- [x] ② Xem ảnh trang cạnh chữ, chọn OCR / bỏ / dừng
- [x] ③ Duyệt nhóm đối tượng một lần mỗi loại văn bản; nhóm lạ vào hàng chờ
- [x] `interrupt()` và `Command(resume=...)` theo thread_id
- [x] Nút Tự duyệt hết, `--auto`
- [x] Ghi log người duyệt sửa gì
- [x] Điểm ③ chạy với LLM thật
- [x] Giao diện xem hàng chờ nhóm mới: khung "🆕 Nhóm mới cần duyệt" trên trang Tài liệu, nút Thêm / Bỏ, có ghi log

## Kết quả chạy thật (2026-12-12)

- DB tạm trống, `labor_law_summary.md`, chế độ hỏi: graph dừng ở ① và ③. Người duyệt sửa tên và thay 1 nhóm → `group_taxonomy` lưu đúng danh sách đã sửa, `review_log` ghi cả 2 bước (changed = true), sinh 9 câu gợi ý. 2 lần gọi chat, 1.466 token vào / 280 ra. Đã xoá DB tạm
- Lần nạp đủ bộ ở chế độ `--auto`: BỘ LUẬT (theo BLHS) và QUYẾT ĐỊNH đã có danh sách; 6 nhóm của `labor_law_summary.md` vào hàng chờ, hiện đúng trên trang Tài liệu

## Cách kiểm tra

`.venv/bin/streamlit run app/streamlit_app.py` → Tài liệu → chọn `qd5400.pdf` → Bắt đầu

## Ghi chú

Danh sách nhóm đang lưu theo loại văn bản, nên Bộ luật Hình sự và Bộ luật Lao động dùng chung danh sách "BỘ LUẬT". Vì vậy các nhóm của luật lao động đang nằm trong hàng chờ. Nên cân nhắc lưu theo lĩnh vực.

Chế độ xem trước chạy được ① và ② mà không cần khoá. Trạng thái chờ duyệt mất khi khởi động lại app (D-010).
