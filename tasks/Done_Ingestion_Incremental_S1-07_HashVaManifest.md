# S1-07 · Ingest incremental

**Status:** Done  
**Trello:** https://trello.com/c/GW0W7nKK

## Requirement

- File không đổi thì không tốn tiền; file đổi thì không để lại chunk mồ côi.

## Acceptance criteria

- [x] So SHA-256 với manifest, không đổi thì bỏ qua
- [x] File đổi: xoá chunk thừa
- [x] Embed lỗi thì bản cũ còn nguyên
- [x] `ingest()` gọi được từ script và giao diện
- [x] Chạy thật hai lần trên Atlas, lần hai báo skipped (2026-12-12)

## Kết quả chạy thật

- Lần 2: 6/6 file `skipped`, 0 token embed, 0 lần gọi chat, 9 giây
- File đổi nội dung (file tạm, 11 chunk → sửa còn 6 chunk): lần đầu `indexed`, lần lặp `skipped`, sau khi sửa `indexed` với đúng 6 chunk, không còn chunk mồ côi, có chunk của mục mới. Đã xoá file tạm khỏi DB

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_ingest.py`; chạy thật `docker compose run --rm ingest` hai lần
