# S1-08 · Sinh câu gợi ý lúc ingest

**Status:** Done  
**Trello:** https://trello.com/c/Dgus94NA

## Requirement

- Người mới mở app biết nên hỏi gì, và câu nào cũng trả lời được.

## Acceptance criteria

- [x] LLM sinh câu theo 3 tầng
- [x] Câu không có chunk đủ điểm bị loại
- [x] Lưu kèm tier và chunk_ids
- [x] Chỉ sinh lại khi file đổi
- [x] Chạy thật; ngưỡng chỉnh lên 0,68
- [x] Chờ vector index của Atlas nhận chunk mới rồi mới chấm điểm

## Kết quả chạy thật (2026-12-12)

- Lần đầu: 0 câu ở cả 6 file. Nguyên nhân: Atlas cập nhật index chậm vài giây sau khi ghi, nên tìm ngay thì không thấy gì
- Sửa: `wait_until_searchable()` hỏi lại index tới khi thấy chunk của văn bản (tối đa 90 giây)
- Điểm đo được: câu liên quan 0,72 đến 0,84; câu không liên quan ("giá vàng" trên BLHS) 0,63 → ngưỡng 0,68
- Sau khi sửa: giữ 53/54 câu, chia đều 3 tầng. Mỗi câu kèm chunk_ids

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_ingest.py -k suggestions`

## Ghi chú

Ngưỡng 0,68 đặt theo 7 câu thử, cần xem lại khi có thêm văn bản. Chunk căn cứ là chunk khớp nhất, chưa ai kiểm tra từng câu (vd "Quy hoạch này đến năm nào?" trỏ vào bảng Phụ lục 03, không phải Điều 1).
