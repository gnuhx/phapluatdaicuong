# S1-09 · Human-in-the-loop: 3 điểm duyệt

**Status:** Review: code xong và test bằng mock, chờ chạy thật với khoá API  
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
- [ ] Điểm ③ chạy với LLM thật
- [ ] Giao diện xem hàng chờ nhóm mới (hiện chỉ lưu DB)

## Cách kiểm tra

`.venv/bin/streamlit run app/streamlit_app.py` → Tài liệu → chọn `qd5400.pdf` → Bắt đầu

## Ghi chú

Chế độ xem trước chạy được ① và ② mà không cần khoá. Trạng thái chờ duyệt mất khi khởi động lại app (D-010).
