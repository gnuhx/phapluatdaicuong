# S1-05 · Embed theo batch

**Status:** Done  
**Trello:** https://trello.com/c/WzleIsg3

## Requirement

- Embed nhanh, chịu được rate limit, biết tốn bao nhiêu token.

## Acceptance criteria

- [x] Gọi theo lô 64
- [x] Tự thử lại khi bị rate limit
- [x] Đếm token
- [x] Tên model và số chiều lưu trong manifest
- [x] Chạy thật với OpenAI (2026-12-12)

## Kết quả chạy thật

- `docker compose run --rm ingest`: 6 file, 245 chunk, 113.821 token embed (`text-embedding-3-small`, 1536 chiều), khoảng 1 phút 45 giây
- Ước tính trước khi chạy (tiktoken) khớp đúng số token thật
- Cả buổi (2 lần nạp đủ bộ + các lần thử): khoảng 232k token embed và 23,6k vào / 3k ra token chat, tổng khoảng **$0,04**
- `gpt-5-mini` đã bị OpenAI ngừng (lỗi 404) → mặc định đổi sang `gpt-5.4-mini` (D-013). `ingest.py` in thêm số token chat

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_ingest.py -k 'batch or rate'`; chạy thật `docker compose run --rm ingest`
