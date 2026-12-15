# Trợ lý Luật Lao động – Document-aware AI Agent

Bài thi cuối kỳ: hệ thống RAG + agent nhiều bước. Đề bài: `docs/de-thi.txt`.
Phần được chấm: indexing + chunking giải thích được, tool tự thiết kế, agent nhiều bước (không phải RAG một lượt),
hiển thị quá trình suy luận khi demo live, và vấn đáp về kiến trúc.

## Nguồn task
- Task nằm trên Trello, board **AI Agents** (MCP server `trello`). Mỗi card có checklist dạng `- [ ]` trong mô tả.
- Thứ tự: Sprint 0 → 1 → 2 → 3 → 4 → 5. Không đụng list "📌 Backlog" trừ khi được yêu cầu.

## Stack (đã chốt, không tự đổi)
- Python 3.11+, LangGraph + langchain-core, langchain-openai
- LLM + embedding: OpenAI qua `src/infrastructure/llm/factory.py` (đổi model chỉ bằng `.env`)
- Vector store + dữ liệu: **MongoDB Atlas** (Vector Search `$vectorSearch`). KHÔNG dùng Chroma.
  Collections: `documents`, `chunks` (text + embedding + metadata), `manifest`, `conversations`
- UI: **Streamlit** (multipage: Chat, Tài liệu, Chunk inspector). React chỉ là Phase 2 trong backlog.
- Bonus: Fusion RAG (multi-query + RRF), MCP server (FastMCP + langchain-mcp-adapters), multi-agent Researcher → Writer → Verify
- Deploy: Docker Compose trên EC2, file gốc trên S3, secrets ở SSM

## Kiến trúc (Clean Architecture: domain / application / infrastructure, D-029)
```
src/domain/          models, ports (Protocol), errors, text, contracts, citations, impacts (luật thuần)
  legal/             detect, cleaner, tables, quality, land_use, chunkers (cắt theo Điều/Khoản)
src/application/     use case, KHÔNG đọc DB/file/HTTP trực tiếp, KHÔNG import Settings
  ingestion/         pipeline (prepare/ingest), review_graph (3 điểm duyệt), groups, suggestions, impacts
  research/          single_agent (ReAct), multi_agent, verify, state, prompts, session, presenter, events
  documents/         DocumentService, fusion (RRF), query_rewriter, charts
src/infrastructure/  adapter: persistence/mongo (context + store), llm (factory, embedder, tokens, usage),
                     documents (loaders, ocr, reader, fallback_chunker), tools (langchain, mcp_client), settings.py
src/bootstrap.py     composition root: nơi DUY NHẤT trong src/ tạo class cụ thể
app/                 Streamlit (streamlit_app.py + views/)     ┐ điểm vào, nằm ngoài src/,
mcp_server/          FastMCP bọc DocumentService               │ chỉ lấy adapter qua src.bootstrap
scripts/             ingest.py (--preview), run_queries.py...  ┘
tests/
```
Phụ thuộc: bootstrap → application → domain; infrastructure → domain. Domain cấm pymongo, langchain*,
langgraph, openai, pymupdf, cv2, numpy, plotly. Kiểm bằng `lint-imports` (pyproject) + `tests/test_imports.py`.
Thêm adapter mới: Protocol trong `src/domain/ports.py`, class trong `src/infrastructure/`, nối trong `src/bootstrap.py`.

## Tài liệu chuẩn (đọc trước khi làm phần liên quan)
- Giao diện: `docs/streamlit-prototype.html`. Bật nút "Hiện component" để thấy tên hàm `st.*` cho từng phần tử.
- Luồng dữ liệu, agent vs workflow vs function: `docs/rag-bang-chuyen.html` (file này vẽ trước khi đổi stack: chỗ nào ghi Chroma thì hiểu là MongoDB Atlas)
- Mẫu chunker theo Điều: `docs/reference/legal_chunker.py`
- Bộ câu hỏi thử + đáp án mong đợi: `tests/test_queries.md`

## Luật làm việc
1. **Không đọc, in, hay commit `.env`** hay bất kỳ secret nào. Chỉ sửa `.env.example`.
2. Test không gọi OpenAI hay MongoDB thật: dùng mock hoặc `--preview`. Chỉ gọi API thật khi được yêu cầu.
3. Trước khi coi một card là xong: `pytest -q`, `ruff check .` và `lint-imports` phải qua.
4. Mỗi card: một commit, message dạng `feat(sprint1): <tên card>`.
5. Quyết định kỹ thuật quan trọng (chọn thư viện, tham số, đánh đổi) → ghi vào `DECISIONS.md`, kèm lý do.
6. Docstring của tool viết kỹ: LLM chọn tool dựa vào đó.
7. Code và comment tiếng Anh; nội dung hiển thị cho người dùng và prompt tiếng Việt.
8. Việc cần tài khoản, tiền, hay thao tác trên AWS/Atlas console: **dừng lại, liệt kê cho người dùng tự làm.**

## Quy trình mỗi card Trello
Card luôn nằm yên trong list sprint của nó. KHÔNG chuyển card sang "🔨 Đang làm" hay "✅ Xong".
1. Làm theo checklist trong mô tả card và các luật ở trên
2. Viết test, chạy pytest + ruff
3. Sửa mô tả card: đổi `- [ ]` thành `- [x]` cho mục đã xong
4. Xong card (code chạy, test pass) → `trelloWriteCard` action `mark_done`, rồi comment ngắn: đã làm gì, file nào, lệnh test
5. Card làm dở hoặc bị chặn (thiếu key, thiếu DB...) → KHÔNG mark_done; comment lý do bị chặn rồi qua card khác
6. Commit chỉ sau khi người dùng review (`feat(sprintN): <tên card>`)
7. Hết sprint: không chuyển card nào; DỪNG, tóm tắt và chờ người dùng review
- docs/design/heatmap-tac-dong.html: chuẩn heatmap + schema impacts (dữ liệu trong file là minh hoạ, KHÔNG dùng làm dữ liệu thật)
- docs/design/quy-hoach-vietmap.html: chuẩn tab Bản đồ (VietMap, Sprint 8); phân khu/đường/trọng tâm trong file là minh hoạ
