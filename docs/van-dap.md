# Ôn vấn đáp: câu hỏi hay gặp và câu trả lời ngắn

Mỗi câu: trả lời 2–4 ý, kèm chỗ trong code hoặc quyết định trong [DECISIONS.md](../DECISIONS.md) để mở ra khi
được hỏi sâu. Mở sẵn: `docs/design/kien-truc-tong-the.html`, `docs/explain/rag-bang-chuyen.html`, DECISIONS.md.

## Indexing và chunking

**Vì sao chunk phân cấp theo Điều/Khoản/Điểm? Fallback ra sao?**
- Một Điều là một đơn vị pháp lý trọn vẹn, nên 1 Điều = 1 chunk thì trích dẫn chính xác ("Điều 12 khoản 2").
  Cắt cố định 800 ký tự dễ cắt ngang một Điều (D-002).
- Điều dài hơn 2000 ký tự mới tách xuống Khoản → mục → Điểm; mỗi mảnh lặp lại breadcrumb, tên Điều và câu dẫn
  để không mất nghĩa. Không cần overlap vì ranh giới là ranh giới pháp lý (D-007).
- Tài liệu không có "Điều" (sổ tay, FAQ): Markdown header nếu có tiêu đề, không thì Recursive 800/150.
  Bảng phụ lục: mỗi dòng bảng kèm dòng tiêu đề. Code: `src/domain/legal/chunkers.py` (`LegalChunker`,
  `FallbackChunker`, `TableChunker`); cột `cách cắt` trong Chunk inspector.

**PDF scan xử lý thế nào? Vì sao không dùng pypdf?**
- Mỗi trang được chấm `text_quality` (tỉ lệ chữ có dấu × tỉ lệ từ là âm tiết tiếng Việt hợp lệ), dưới 0,6 thì
  coi là scan và OCR bằng Tesseract (`tesserocr`, dữ liệu `vie`), có cache theo hash ảnh (D-005).
- Người duyệt quyết định: OCR, bỏ trang, hay dừng (điểm duyệt thứ 2).
- Số trong bảng scan: so OCR với lớp chữ ẩn, khác nhau thì gắn cờ `so_lieu_can_kiem`, agent phải nói rõ khi dùng
  (D-006).
- pypdf (và cả `get_text()` của PyMuPDF) nuốt dấu cách sau chữ có dấu ("Bộluật"); mình dựng lại chữ từ toạ độ
  ký tự (D-004).

**Vì sao 1 collection + metadata chứ không mỗi luật 1 DB?**
- Câu hỏi hay cần nhiều nguồn cùng lúc (sổ tay so với luật): một index, lọc bằng metadata (`so_hieu`,
  `loai_van_ban`, `linh_vuc`, `source`) là đủ, khỏi gộp kết quả từ nhiều DB.
- Thêm văn bản không phải tạo index mới; filter của `$vectorSearch` chạy ngay trong Atlas.
- Code: `src/infrastructure/persistence/mongo/` (`FILTER_FIELDS`, `search`).

**Nạp lại có tốn tiền không?** File không đổi thì bỏ qua nhờ so SHA-256 trong `manifest`; manifest lưu cả
tên model embedding, số chiều, `PIPELINE_VERSION`, nên đổi một trong số đó là tự index lại (D-009).

## Tool

**Vì sao 4 tool như vậy? `get_section` thay `get_article`?**
- `list_documents` (kho có gì, tên mơ hồ), `search_documents` (tìm theo nghĩa), `get_section` (nguyên văn một
  vị trí), `get_related` (Điều được dẫn chiếu). Mỗi tool một việc rõ ràng, nên LLM dễ chọn.
- `get_section` nhận mọi vị trí: Điều, Khoản, Điểm, Mục 5.1, Phụ lục 02, "Bảng trang 26". Không phải tài liệu
  nào cũng chia theo Điều; vị trí nhỏ không có chunk riêng thì trả vị trí cha kèm ghi chú.
- Tên văn bản khớp gần đúng ("bo luat hinh su" → `100/2015/QH13`); lỗi trả về thành tin nhắn cho agent đọc,
  không ném exception.
- Code: `src/application/documents/document_service.py` (Python thuần), `src/infrastructure/tools/langchain_tools.py` (adapter).

**Docstring ảnh hưởng gì?** LLM chọn tool và điền tham số chỉ dựa vào tên + docstring. Ví dụ thật: docstring
cho biết lọc theo loại văn bản, model đoán `loai_van_ban="LUẬT"` cho một "BỘ LUẬT" và tìm ra rỗng; mình sửa cả
docstring lẫn code (D-017). Docstring cũng là thứ MCP server công bố cho client (D-022).

## Agent và LangGraph

**Node / edge, agent dừng khi nào?**
- Single agent: `agent ⇄ tools → answer → verify` (`src/application/research/single_agent.py`). `agent` gọi LLM có gắn
  tool; edge có điều kiện: còn `tool_calls` thì sang `tools`, hết thì sang `answer`.
- Dừng khi: LLM không gọi tool nữa (tự thấy đủ); hoặc quá 6 vòng tool thì buộc trả lời; `recursion_limit = 30`
  là chốt chặn cứng (D-015).
- `answer` viết câu trả lời có cấu trúc; `verify` là code thuần, sai thì quay lại `answer` 1 lần.

**Agent khác function / workflow ở đâu?**
- Function: đầu vào cố định, đường đi cố định (vd `rrf()`).
- Workflow: nhiều bước nhưng thứ tự viết sẵn trong code: ingest (D-010), Fusion RAG (D-021).
- Agent: LLM tự quyết bước tiếp theo. Demo bước 2 rồi 3: cùng agent, câu dễ 1 bước, câu so sánh nhiều bước.

**Vì sao pipeline chứ không phải supervisor hay peer?** Chỉ 2 agent, thứ tự luôn là tìm → viết → kiểm, nên
graph cố định làm quản lý là đủ. Supervisor tốn thêm lượt gọi LLM để quyết định điều mình đã biết; peer/swarm
khó đoán và dễ lặp vòng (D-003, D-023). Writer chỉ thấy `ResearchNotes`, không thấy kết quả tool thô, nên kiểm
được Writer có bịa không.

## Chống bịa

**Trả lời 3 phần để làm gì?** Tách 📘 *Theo văn bản* (mỗi ý bắt buộc có id chunk), 💭 *Nhận định* (suy luận của
AI, ghi rõ), ❓ *Cần thêm nguồn* (kho không có). Người đọc biết câu nào là luật nói, câu nào là AI nghĩ.
Verify bằng code: id phải có trong DB **và** đã được tool trả về ở lượt này, vì id có quy luật nên model có
thể đoán ra một id có thật mà chưa hề đọc (D-016). Prompt injection trong tài liệu: prompt coi kết quả tool là
dữ liệu; agent không có tool ghi (D-022).

## RAG và model

- RAG không train model: tài liệu được embed và lưu; lúc hỏi thì tìm đoạn liên quan rồi đưa vào prompt. Nạp
  văn bản mới là hỏi được ngay (demo bước 6).
- Đổi embedding model thì phải index lại toàn bộ: vector của hai model không so được với nhau, số chiều có thể
  khác. Manifest tự phát hiện việc này (D-009).
- Vì sao OpenAI: một nhà cung cấp cho cả chat và embedding, một khoá, dễ tính chi phí. Mọi chỗ tạo model đi qua
  `src/infrastructure/llm/factory.py`, nên đổi model hay cổng (`OPENAI_BASE_URL`) chỉ cần sửa `.env` (D-013).

## Giao diện và kiến trúc

**Vì sao Streamlit?** Đề chấm phần thấy được quá trình suy luận, không chấm UI; `st.status` hiện từng bước
ngay khi tới. Agent không biết gì về Streamlit: UI chỉ đọc `AgentEvent` (`src/application/research/events.py`), nên thay
bằng React chỉ cần một API stream cùng các event đó (D-001, D-018).

**Ba tầng (D-029):** `src/domain` (model, port, luật thuần) ← `src/application` (use case: ingest, agent,
DocumentService) ← `src/infrastructure` (MongoDB, OpenAI, OCR, adapter tool); `src/bootstrap.py` nối tất cả.
`lint-imports` trong CI chặn import sai chiều. Nhờ vậy cùng `DocumentService` chạy được trong app, trong MCP
server và trong test với store giả (không gọi OpenAI hay MongoDB). MongoDB tách thành store nhỏ theo nhóm
collection, ghi một file đi qua Unit of Work giữ thứ tự manifest-sau-cùng (D-028).

**Deploy:** Docker Compose; bản production có Caddy (HTTPS, websocket) đứng trước, MCP chỉ ở mạng nội bộ;
EC2 đọc secrets từ SSM bằng IAM role, file gốc đồng bộ S3, log lên CloudWatch (D-024,
[infra/aws/README.md](../infra/aws/README.md)).
