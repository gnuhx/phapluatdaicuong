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
.venv/bin/python scripts/ask.py "câu hỏi"        # hỏi agent, xem từng bước Thought/Action/Observation
.venv/bin/python scripts/run_queries.py --dry-run   # bộ câu hỏi thử: liệt kê + ước tính chi phí
.venv/bin/pytest -q && .venv/bin/ruff check .    # kiểm tra
```

Bản scan mất vài phút ở lần OCR đầu tiên, sau đó dùng cache trong `.cache/`.

## Tài liệu

- Luật làm việc: `CLAUDE.md` · Quyết định kỹ thuật: `DECISIONS.md`
- Task và tiêu chí nghiệm thu: `tasks/` · Trello board "AI Agents"
- Câu hỏi thử: `tests/test_queries.md` · Giao diện chuẩn: `docs/design/streamlit-prototype.html`
