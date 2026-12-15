# S8-01 · Cấu hình VietMap: key trong .env, tách key bản đồ và key tra cứu

**Status:** Review: code xong, đã test, chờ người dùng review trước khi commit; tạo key + SSM là việc trên console  
**Trello:** https://trello.com/c/kkmfHox0

## Requirement

Key bản đồ (tilemap) bắt buộc lộ ra trình duyệt; key tra cứu (Search/Place) chỉ backend gọi. Thiếu key thì app chạy như cũ.

## Acceptance criteria

- [x] `.env.example` + `Settings`: `VIETMAP_TILE_KEY`, `VIETMAP_SERVICES_KEY`, `VIETMAP_STYLE` (mặc định `lm`)
- [x] SSM `/phapluat/VIETMAP_TILE_KEY`, `/phapluat/VIETMAP_SERVICES_KEY`: `fetch-secrets.sh` đã đọc mọi tham số dưới `/phapluat/`; bảng tham số trong `infra/aws/README.md` có thêm 2 dòng
- [x] Thiếu key: tab bản đồ ẩn, không lỗi trang (`bootstrap.map_config` / `bootstrap.geocoder` trả None)
- [x] Test: services key không bao giờ có trong HTML/JS gửi xuống trình duyệt (cả qua AppTest)
- [x] README: giới hạn key bản đồ theo HTTP referer + rate limit theo IP trên Manage API Key
- [x] DECISIONS.md D-035

## Việc người dùng tự làm

1. Tạo 2 key trên https://maps.vietmap.vn, giới hạn referer cho key bản đồ (README, mục Bản đồ).
2. Ghi vào `.env` máy nhà, và tạo 2 tham số SSM SecureString trên EC2.

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_plan_map.py -k "key or page" tests/test_app.py -k map`

## Kết quả (2026-12-14)

- File: `src/infrastructure/settings.py`, `src/bootstrap.py` (`map_config`, `geocoder`), `.env.example`, `README.md`, `infra/aws/README.md`
