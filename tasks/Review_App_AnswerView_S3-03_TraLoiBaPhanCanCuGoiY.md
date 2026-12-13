# S3-03 · Streamlit: câu trả lời 3 phần + căn cứ + nút câu gợi ý

**Status:** Review: code xong, đã test, chờ người dùng review trước khi commit  
**Trello:** https://trello.com/c/cBEY9Mtz

## Requirement

- Câu trả lời tách rõ phần văn bản nói, phần AI nhận định, phần còn thiếu nguồn.

## Acceptance criteria

- [x] 3 khối: 📘 Theo văn bản / 💭 Nhận định / ❓ Cần thêm nguồn (khối trống thì ẩn)
- [x] Mỗi căn cứ là `st.expander("[1] Điều 12 khoản 2 · 100/2015/QH13")`, mở ra xem nguyên văn đọc từ DB + ghi chú sửa đổi
- [x] 3 câu hỏi tiếp theo bằng `st.button`, bấm là gửi như user tự nhắn (cùng cuộc chat)
- [x] Màn hình chat trống: 6 câu gợi ý từ `documents.suggestions`, trộn 3 mức
- [x] Dòng miễn trừ

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_app.py tests/test_presenter.py`

## Kết quả (2026-12-12)

- File: `app/render.py`, `src/application/research/presenter.py` (`cite_label`, `short_position`, …)
- Nhãn căn cứ bỏ Chương, viết thường khoản/điểm cho giống cách trích dẫn luật
