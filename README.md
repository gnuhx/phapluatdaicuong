# Trợ lý văn bản pháp luật

Document-aware AI Agent: RAG + LangGraph + MongoDB Atlas + Streamlit.

## Chạy bằng Docker Compose (khuyên dùng)

```bash
cp .env.example .env                          # điền OPENAI_API_KEY và MONGODB_URI (Mongo ở xa)
docker compose up -d --build                  # app: http://localhost:8501 · MCP: http://localhost:8000/mcp
APP_MCP_URL=http://mcp:8000/mcp docker compose up -d   # app lấy tool qua MCP server (Bonus B)
docker compose run --rm ingest --preview      # xem chunk, không tốn tiền
docker compose run --rm ingest                # nạp thật (--auto), cần OPENAI_API_KEY
docker compose run --rm test                  # ruff + pytest trong container
docker compose run --rm --entrypoint python ingest scripts/ask.py "Phép năm của công ty có cao hơn luật không?"
docker compose logs -f app                    # xem log
docker compose down                           # dừng
```

Bản production (Caddy HTTPS, MCP chỉ mạng nội bộ), chạy thử ngay trên máy: `docker compose -f compose.yaml -f infra/docker-compose.prod.yml up -d --build` rồi mở https://localhost.
Deploy EC2 (SSM, S3, CloudWatch) và CI/CD (push lên `main` là test rồi tự deploy, [.github/workflows/ci.yml](.github/workflows/ci.yml)): xem [infra/aws/README.md](infra/aws/README.md). Kịch bản demo: [docs/demo-script.md](docs/demo-script.md) · ôn vấn đáp: [docs/van-dap.md](docs/van-dap.md).

Compose không chạy MongoDB: app kết nối Mongo ở xa (Atlas) bằng `MONGODB_URI` trong `.env` (xem D-012).
Nếu Atlas bật IP access list, thêm IP của máy chạy Docker.
Tài liệu đặt trong `data/raw/` được mount vào container.

## Cài đặt không dùng Docker

```bash
pip install uv
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e '.[dev]'
bash scripts/setup_ocr.sh        # dữ liệu OCR tiếng Việt, khoảng 12 MB
cp .env.example .env             # rồi điền OPENAI_API_KEY và MONGODB_URI
```

Đặt tài liệu (PDF, TXT, MD) vào `data/raw/` (thư mục này không đưa lên git).

## Chạy

```bash
.venv/bin/python scripts/ingest.py --preview     # xem chunk, không cần khoá, không tốn tiền
.venv/bin/python scripts/ingest.py --auto        # nạp thật vào MongoDB, không hỏi
.venv/bin/streamlit run app/streamlit_app.py     # giao diện: Chat · Tài liệu · Chunk inspector
.venv/bin/python -m mcp_server.server            # MCP server (Bonus B), cổng 8000
.venv/bin/python scripts/ask.py --mode multi --fusion "Bị bắt OT quá nhiều thì sao?"
.venv/bin/python scripts/ask.py --vai ke_toan "Lương thử việc ở công ty so với luật?"   # trả lời cho một vai (D-036)
.venv/bin/python scripts/ask.py "câu hỏi"        # hỏi agent, xem từng bước Thought/Action/Observation
.venv/bin/python scripts/run_queries.py --dry-run   # bộ câu hỏi thử: liệt kê + ước tính chi phí
.venv/bin/pytest -q && .venv/bin/ruff check .    # kiểm tra
```

Bản scan mất vài phút ở lần OCR đầu tiên, sau đó dùng cache trong `.cache/`.

## Bản đồ định hướng phát triển (VietMap, tuỳ chọn)

Tab **🗺️ Bản đồ** ở trang Tài liệu (cạnh heatmap của một quyết định quy hoạch) cần key VietMap.
Không có key thì tab ẩn, app chạy như cũ. VietMap phân 2 loại key, đặt cả hai trong `.env`
(trên EC2: SSM `/phapluat/VIETMAP_TILE_KEY`, `/phapluat/VIETMAP_SERVICES_KEY`):

| Biến | Dùng ở đâu | Lộ ra trình duyệt? |
|---|---|---|
| `VIETMAP_TILE_KEY` | nền bản đồ (`style.json`, tile) | **Có**, bắt buộc: thư viện bản đồ chạy trong trình duyệt |
| `VIETMAP_SERVICES_KEY` | tra địa danh (Search v4 → Place v4), chỉ backend gọi | **Không bao giờ** (có test kiểm) |

Vì key bản đồ nằm trong trang, phải khoá nó trên https://maps.vietmap.vn → **Manage API Key**:

1. Chọn key bản đồ → giới hạn theo **HTTP referer**: thêm domain của app (vd
   `https://13-229-10-20.sslip.io/*` hoặc tên miền của bạn) và `http://localhost:8501/*` để chạy máy nhà.
   Người khác chép key sang trang của họ sẽ bị VietMap từ chối (401/403).
2. Đặt **rate limit theo IP** cho key bản đồ (vd vài trăm request/phút/IP) để một máy không đốt hết quota.
3. Key tra cứu: không cần referer (gọi từ server), nhưng nên giới hạn theo IP của EC2 (Elastic IP) nếu
   VietMap cho phép, và đặt hạn mức theo ngày.

Tạo bản đồ: trang Tài liệu → chọn quyết định → tab 📊 Biểu đồ → nút trích (một lần bấm ra cả heatmap
lẫn dữ liệu bản đồ), hoặc `scripts/extract_impacts.py qd5400.pdf --map`. App tự tra vị trí gần đúng ngay sau
khi trích; đã trích rồi thì tra lại bằng `scripts/extract_impacts.py qd5400.pdf --geocode` (không gọi LLM).
Nếu VietMap báo 423, `VIETMAP_SERVICES_KEY` đang là key bản đồ hoặc đã hết quota. Vị trí lấy theo địa danh là
**ước lượng**; ranh giới thật phải số hoá từ bản vẽ quy hoạch (QGIS → GeoJSON) rồi nạp ở tab 🗺️ Bản đồ.

## Tài liệu

- Luật làm việc: `CLAUDE.md` · Quyết định kỹ thuật: `DECISIONS.md`
- Task và tiêu chí nghiệm thu: `tasks/` · Trello board "AI Agents"
- Câu hỏi thử: `tests/test_queries.md` · Giao diện chuẩn: `docs/design/streamlit-prototype.html`
