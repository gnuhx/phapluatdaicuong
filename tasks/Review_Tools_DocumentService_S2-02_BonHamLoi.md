# S2-02 · DocumentService: 4 hàm lõi

**Status:** Review: code xong, đã test, chờ người dùng review trước khi commit  
**Trello:** https://trello.com/c/DfOpuTMT

## Requirement

- Logic Python thuần, không dính LangChain, để Sprint 4 dùng lại cho MCP server.

## Acceptance criteria

- [x] `list_documents()`: số hiệu, tên, loại, ngày, còn hiệu lực
- [x] `search_documents(query, so_hieu=None, loai_van_ban=None, linh_vuc=None, k=5)`
- [x] `get_section(so_hieu, path)`: nguyên văn Điều / Khoản / Điểm / Mục / Phụ lục, kèm `sua_doi`
- [x] `get_related(so_hieu, path)`: các Điều được dẫn chiếu
- [x] Khớp tên gần đúng: "bo luat hinh su" → `100/2015/QH13`, "quy hoach mui ne" → `5400/QĐ-UBND`, "so tay nhan vien" → `employee_handbook.pdf`

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_document_service.py`

## Kết quả (2026-12-12)

- File: `src/application/documents/document_service.py`, `tests/test_document_service.py` (24 test)
- Vị trí nhỏ không có chunk riêng (vd Khoản của Điều không bị tách) thì trả cả vị trí cha kèm `ghi_chu`. "Điểm c" khớp chunk "Điểm a-d". Hiểu được cả "Mục 5.1.3", "Phụ lục 2", "Bảng trang 26", gõ không dấu
- `get_related` bỏ qua dẫn chiếu sang luật khác ("Điều 1 của Luật số 12/2017"), bắt được cả danh sách "các điều 123, 134, 141"; Điều không có trong kho (Phần riêng BLHS) liệt kê ở `khong_co_trong_kho`
- `search_documents`: đã chỉ định văn bản thì bỏ qua bộ lọc loại/lĩnh vực; lọc rỗng thì tự tìm lại không lọc (D-017)
- Chạy thật trên Atlas: khớp tên đủ 5/5 tên thử; Điều 91 khoản 2 → dẫn chiếu Điều 29, Điều 12 + 7 Điều ngoài kho
- Câu hỏi có "Điều N" thì lấy đúng Điều đó trước kết quả vector (`khop_so_dieu`, D-019), để sửa câu D6
