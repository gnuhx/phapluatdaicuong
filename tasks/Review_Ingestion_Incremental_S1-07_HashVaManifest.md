# S1-07 · Ingest incremental

**Status:** Review: code xong và test bằng mock, chờ chạy thật với khoá API  
**Trello:** https://trello.com/c/GW0W7nKK

## Requirement

- File không đổi thì không tốn tiền; file đổi thì không để lại chunk mồ côi.

## Acceptance criteria

- [x] So SHA-256 với manifest, không đổi thì bỏ qua
- [x] File đổi: xoá chunk thừa
- [x] Embed lỗi thì bản cũ còn nguyên
- [x] `ingest()` gọi được từ script và giao diện
- [ ] Chạy thật hai lần trên Atlas, lần hai báo skipped

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_ingest.py`; chạy thật `scripts/ingest.py --auto` hai lần
