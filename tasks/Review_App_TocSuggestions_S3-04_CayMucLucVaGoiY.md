# S3-04 · Streamlit: cây mục lục + câu gợi ý theo từng văn bản

**Status:** Review: code xong, đã test, chờ người dùng review trước khi commit  
**Trello:** https://trello.com/c/qKv6xu3d

## Requirement

- Giúp user "manh nha" câu hỏi thay vì phải tự nghĩ.

## Acceptance criteria

- [x] Trang `Tài liệu`: chọn 1 văn bản → mục lục nhóm theo Chương (`st.expander` mỗi Chương, mỗi Điều là 1 nút; Streamlit không cho lồng expander) lấy từ `documents.muc_luc`
- [x] Bấm 1 Điều → hộp thoại nguyên văn (gọi `get_section`; mục không theo mẫu luật thì mở chunk gốc)
- [x] Bên cạnh: câu gợi ý chia 3 tab **Tra cứu / Giải thích / Phân tích**
- [x] Bấm câu gợi ý → chuyển sang Chat, câu hỏi nằm trong ô soạn sẵn, sửa được rồi bấm Gửi

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_app.py -k documents`

## Kết quả (2026-12-12)

- File: `app/views/documents.py` (tab 📚), `src/application/research/presenter.py` (`toc_groups`, `suggestion_tiers`)
- `st.chat_input` không điền sẵn được, nên dùng ô soạn sẵn (`st.text_area` + Gửi/Huỷ) phía trên ô chat (D-020)
