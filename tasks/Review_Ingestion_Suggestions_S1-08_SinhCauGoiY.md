# S1-08 · Sinh câu gợi ý lúc ingest

**Status:** Review: code xong và test bằng mock, chờ chạy thật với khoá API  
**Trello:** https://trello.com/c/Dgus94NA

## Requirement

- Người mới mở app biết nên hỏi gì, và câu nào cũng trả lời được.

## Acceptance criteria

- [x] LLM sinh câu theo 3 tầng
- [x] Câu không có chunk đủ điểm bị loại
- [x] Lưu kèm tier và chunk_ids
- [x] Chỉ sinh lại khi file đổi
- [ ] Chạy thật; chỉnh ngưỡng 0,65

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_ingest.py -k suggestions`

## Ghi chú

Ngưỡng `suggestion_min_score` là ước lượng, cần chỉnh với dữ liệu thật. Ngay sau lần nạp đầu, Atlas có thể chưa index xong nên danh sách có thể rỗng: chạy lại với `--force`.
