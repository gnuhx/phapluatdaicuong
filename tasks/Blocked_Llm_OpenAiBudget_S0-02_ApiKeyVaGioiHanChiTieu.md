# S0-02 · OpenAI: API key + chặn chi tiêu $5

**Status:** Blocked: chờ người dùng thao tác  
**Trello:** https://trello.com/c/bDpvjQ3U

## Requirement

- Có khoá OpenAI riêng cho dự án, không thể tiêu quá 5 USD.
- Theo dõi được số token đã dùng.

## Acceptance criteria

- [ ] **Bạn làm:** tạo API key, ghi vào `.env`
- [ ] **Bạn làm:** đặt giới hạn chi tiêu trong trang Billing
- [ ] **Bạn làm:** xác nhận tên và giá model trong `.env` còn đúng trên trang pricing
- [x] Callback đếm token chat (`src/infrastructure/llm/usage.py`)
- [x] Chỉ embed lại khi file đổi (S1-07)

## Cách kiểm tra

`cp .env.example .env`, điền `OPENAI_API_KEY`, rồi chạy `.venv/bin/python scripts/ingest.py data/raw/company_faq.txt --auto` (2 chunk). Cần cả S0-03.

## Ghi chú

Model mặc định: `gpt-5.4-mini` (chat, $0,75 / $4,50 cho 1 triệu token) và `text-embedding-3-small` ($0,02 cho 1 triệu token), đã đối chiếu trang pricing ngày 2026-12-12. `gpt-5-mini` đã bị OpenAI ngừng (D-013).
