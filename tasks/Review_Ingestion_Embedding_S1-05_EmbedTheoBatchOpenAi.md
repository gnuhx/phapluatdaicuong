# S1-05 · Embed theo batch

**Status:** Review: code xong và test bằng mock, chờ chạy thật với khoá API  
**Trello:** https://trello.com/c/WzleIsg3

## Requirement

- Embed nhanh, chịu được rate limit, biết tốn bao nhiêu token.

## Acceptance criteria

- [x] Gọi theo lô 64
- [x] Tự thử lại khi bị rate limit
- [x] Đếm token
- [x] Tên model và số chiều lưu trong manifest
- [ ] Chạy thật với OpenAI

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_ingest.py -k 'batch or rate'`
