# Kịch bản demo 7 bước

Chạy local (`docker compose up -d`, mở http://localhost:8501). Trước giờ demo:
- [ ] `docker compose ps`: `app` và `mcp` đều `healthy`
- [ ] Sidebar thấy đủ văn bản (BLHS, 45/2019/QH14, sổ tay, FAQ, IT policy, QĐ 5400)
- [ ] Bấm "➕ Cuộc chat mới" cho màn hình sạch; Chế độ: Single agent; Fusion: tắt; top-k: 5
- [ ] Mở sẵn tab: [DECISIONS.md](../DECISIONS.md), `docs/design/kien-truc-tong-the.html`,
      `docs/explain/rag-bang-chuyen.html`, và một terminal ở thư mục repo
- [ ] Video dự phòng mở sẵn (mất mạng hoặc API lỗi thì chiếu video, vẫn nói theo kịch bản)

| # | Làm gì | Điều cần thấy | Nói gì |
|---|---|---|---|
| 1 | Trang **🔍 Chunk inspector**, chọn `45/2019/QH14`, gõ `Điều 107` | 1 dòng, bấm vào: nguyên văn + metadata (`path`, `so_hieu`, `chunk_strategy`) | Chunk theo đơn vị pháp lý, metadata dùng để lọc và trích dẫn (D-002, D-007) |
| 2 | Chat: **"Điều 113 nói gì?"** | 1 lần gọi tool (`search_documents` trả `khop_so_dieu`), trả lời có căn cứ Điều 113 | Câu đơn giản: agent tự thấy 1 bước là đủ |
| 3 | Ngay sau đó: **"Phép năm của công ty có cao hơn luật không?"** | Nhiều bước: tìm sổ tay, tìm luật, có thể `get_section`; khối 💭 Nhận định so sánh 15 vs 12 ngày | So với bước 2: cùng một agent nhưng số bước khác nhau, vì LLM tự quyết gọi tool nào, bao nhiêu lần. Một *function* thì luôn chạy cùng một đường |
| 4 | Bật **Fusion** ở sidebar, hỏi **"Bị bắt OT quá nhiều thì sao?"** | Trong Observation có 🔀 4 biến thể pháp lý; căn cứ Điều 107 (40 giờ/tháng, 200 giờ/năm) | Fusion là workflow nằm trong tool: viết lại câu hỏi, tìm song song, gộp RRF (D-021). Nói thật: agent đã tự viết câu tìm khá tốt, Fusion tăng độ phủ cho câu văn nói |
| 5 | Tắt Fusion, hỏi **"Nghỉ thai sản được mấy tháng?"** | Khối ❓ Cần thêm nguồn; không bịa con số | Không có căn cứ thì nói không có. Verify bằng code bỏ mọi trích dẫn chưa đọc (D-016) |
| 6 | Trang **📂 Tài liệu → ⬆️ Nạp tài liệu**: tải một file mới, bỏ chọn "Chỉ xem trước", duyệt 3 bước, rồi bấm "Hỏi ngay về văn bản này" | Thanh tiến độ embed; sidebar thêm văn bản; hỏi được ngay | RAG không train model: nạp xong là hỏi được (chỉ tốn tiền embed) |
| 7 | Terminal: `docker compose logs mcp --tail 5`, rồi `APP_MCP_URL=http://mcp:8000/mcp docker compose up -d app`, hỏi lại một câu | Sidebar ghi 🔌 Tool lấy từ MCP server; log `mcp` có request | Tool chạy ở server riêng, agent tự khám phá tool lúc khởi động; agent chỉ nhận 4 tool đọc (D-022) |

Thêm nếu còn giờ: chọn **Multi-agent** ở sidebar và hỏi lại câu 3, để thấy 3 khung
🔎 Researcher → 📋 Bàn giao (JSON) → ✍️ Writer (D-023).

Sau bước 7, trả app về chế độ thường: `docker compose up -d app`.

## Chuẩn bị cho bước 6

Chọn sẵn một file nhỏ chưa có trong kho (TXT hoặc MD vài trang, hoặc PDF có lớp chữ) và một câu hỏi
trả lời được bằng file đó. Tránh PDF scan dài: OCR lần đầu mất vài phút.

## Video dự phòng (bạn tự quay)

Quay màn hình cả 7 bước một lượt (OBS hoặc công cụ có sẵn của máy), khoảng 5 phút, lưu ngoài repo.
Quay sau khi đã chạy thử, để câu trả lời giống lúc demo thật.
