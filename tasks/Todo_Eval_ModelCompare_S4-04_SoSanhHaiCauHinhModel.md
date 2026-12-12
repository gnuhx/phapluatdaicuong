# S4-04 · (Tuỳ chọn) So sánh 2 cấu hình model trên cùng bộ test

**Status:** Todo: chưa làm, cần model thứ hai và duyệt chi phí  
**Trello:** https://trello.com/c/Mh3EaWYj

## Requirement

- Làm khi còn thời gian. Mặc định vẫn là OpenAI cho cả chat + embedding.

## Acceptance criteria

- [ ] Cấu hình A: OpenAI chat + OpenAI embedding
- [ ] Cấu hình B: model khác qua factory + cùng embedding
- [ ] Chạy bộ `test_queries.md`, ghi số câu đúng, bịa, số lần gọi tool, thời gian, chi phí
- [ ] Ghi kết quả vào `DECISIONS.md`

## Cách kiểm tra

`.venv/bin/python scripts/run_queries.py --dry-run` (đã có `--mode`, `--fusion`)

## Kết quả (2026-12-12)

- Chưa làm. Cần chọn model thứ hai (model trường cấp hoặc gpt-5.4) và duyệt chi phí khoảng $0,35 mỗi lần chạy cả bộ
