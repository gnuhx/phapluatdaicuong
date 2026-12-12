---
description: Làm các card của một sprint trên Trello (board phapluatdaicuong)
argument-hint: <số sprint, vd 3>
---
Làm Sprint $ARGUMENTS trên board Trello **phapluatdaicuong**.

1. Đọc list "Sprint $ARGUMENTS · ..." (trelloReadCard `list_by_list`). Bỏ qua card đã complete.
2. Với từng card, theo thứ tự trong list:
   - Làm theo checklist trong mô tả card và luật trong CLAUDE.md
   - Viết test; chạy `pytest -q` và `ruff check .`
   - Sửa mô tả card: `- [ ]` → `- [x]` cho mục đã xong
   - Xong (code chạy, test pass) → `trelloWriteCard` action `mark_done`, rồi `add_comment`: đã làm gì, file nào, lệnh test
   - Làm dở / bị chặn (thiếu key, thiếu DB, cần thao tác console...) → KHÔNG mark_done; comment lý do bị chặn rồi qua card khác
3. KHÔNG chuyển card sang list khác ("🔨 Đang làm", "✅ Xong" hay list sprint khác). Card luôn nằm yên trong list sprint của nó.
4. Không commit/push trước khi người dùng review.
5. Hết sprint: không chuyển card nào. DỪNG, liệt kê card nào complete, card nào bị chặn (kèm lý do), rồi chờ review.
