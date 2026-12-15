# S8-04 · Tab "Bản đồ" cạnh heatmap: heatmap, lộ trình 2030/2050, đường mới, trọng tâm

**Status:** Blocked: code xong, test pass; còn ảnh chụp trước/sau cần key VietMap + dữ liệu thật  
**Trello:** https://trello.com/c/82yzRof4

## Requirement

Chuẩn giao diện: `docs/design/quy-hoach-vietmap.html` (đã commit).

## Acceptance criteria

- [x] Trang Tài liệu: quyết định có tab "🗺️ Bản đồ" cạnh 📊 Biểu đồ
- [x] Nhúng trang bản đồ (`st.iframe`, xem D-035 vì `components.v1.html` đã hết hạn ở Streamlit 1.68); dữ liệu dựng từ Mongo, key lấy từ `.env`, không có ô nhập key
- [x] Lớp: heatmap theo giai đoạn, phân khu, đường liền/đứt, trọng tâm, khối 3D; thanh lộ trình + nút chạy
- [x] Panel số liệu: quy mô, cơ cấu đất 2030 → 2050, xu hướng tính từ số liệu; số OCR có ⚠
- [x] Băng "MINH HOẠ · vị trí ước lượng"; popup ghi nguồn + căn cứ, bấm căn cứ mở nguyên văn chunk
- [x] `setStyle(..., { diff: false })`
- [x] Màu không là kênh duy nhất; light/dark; màn hình hẹp
- [x] Không key / chưa có dữ liệu: hướng dẫn bước tiếp theo
- [x] Test (AppTest): tab hiện khi có key, ẩn khi thiếu; trang nhúng không chứa services key
- [ ] Chụp ảnh trước/sau với nền bản đồ thật, ghi vào DECISIONS.md (cần key VietMap + Atlas)

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_app.py -k map tests/test_plan_map.py -k payload`

## Kết quả (2026-12-14)

- File: `app/templates/plan_map.html`, `app/map_view.py`, `src/application/documents/plan_view.py`, `app/views/documents.py`, `docs/design/quy-hoach-vietmap.html`
- Render thử bằng Chrome headless với dữ liệu test (không tile): không có lỗi JS
