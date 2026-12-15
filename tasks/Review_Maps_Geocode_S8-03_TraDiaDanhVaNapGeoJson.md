# S8-03 · Gắn toạ độ: tra địa danh qua VietMap (backend) + nạp GeoJSON số hoá

**Status:** Review: code xong, test với VietMap giả; VietMap thật đang từ chối key (423), chưa tra được vị trí nào  
**Trello:** https://trello.com/c/uOUHrdWy

## Requirement

Văn bản chỉ có tên, không có toạ độ hay ranh giới. Không vẽ ranh giới bịa như thật.

## Acceptance criteria

- [x] Backend gọi Search v4 → Place v4 (lat/lng theo `ref_id`), `focus` quanh phạm vi quyết định; cache trong `geocode_cache`
- [x] Mục chỉ có điểm tra cứu vẽ là vùng ước lượng, ghi "vị trí theo địa danh, chưa phải ranh giới quy hoạch"; mục không tra được chỉ liệt kê
- [x] Mỗi đối tượng có `nguon`: `van_ban` / `geocode` / `so_hoa`
- [x] Nạp GeoJSON ở tab Bản đồ, ghép theo tên, người duyệt sửa/tích từng cặp trước khi lưu
- [x] Chỉ admin (`ADMIN_TOKEN`) được nạp GeoJSON và bấm tra lại; tra lần đầu tự chạy sau khi trích (đổi 2026-12-15, D-035)
- [ ] Tra thành công với VietMap thật: cần `VIETMAP_SERVICES_KEY` đúng loại, rồi `scripts/extract_impacts.py qd5400.pdf --geocode`
- [x] Test: mock VietMap; 401/403/423/rỗng không sập trang; cache hoạt động

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_plan_map.py -k "vietmap or geocod or geojson" tests/test_app.py -k geocode`

## Kết quả (2026-12-14)

- File: `src/infrastructure/maps/vietmap.py`, `src/application/documents/plan_geo.py`, `app/map_view.py` (`admin_tools`), `src/domain/errors.py` (`GeocodeError`)
- Bước duyệt GeoJSON (data_editor + file_uploader) chưa có AppTest vì AppTest không giả lập được upload; logic ghép/lưu có test riêng
