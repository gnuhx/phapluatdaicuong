# Trợ lý văn bản pháp luật

Document-aware AI Agent: RAG + LangGraph + MongoDB Atlas + Streamlit.

## Chạy bằng Docker Compose (khuyên dùng)

```bash
cp .env.example .env                          # điền OPENAI_API_KEY; MONGODB_URI để trống = dùng Mongo local
docker compose up -d --build                  # app: http://localhost:8501, MongoDB: localhost:27017
docker compose run --rm ingest --preview      # xem chunk, không tốn tiền
docker compose run --rm ingest                # nạp thật (--auto), cần OPENAI_API_KEY
docker compose run --rm test                  # ruff + pytest trong container
docker compose logs -f app                    # xem log
docker compose down                           # dừng (thêm -v để xoá dữ liệu Mongo)
```

MongoDB local là image `mongodb/mongodb-atlas-local`, có `$vectorSearch` giống Atlas trên cloud.
Muốn dùng cluster thật thì ghi `MONGODB_URI=mongodb+srv://...` vào `.env` (xem D-012).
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
.venv/bin/streamlit run app/streamlit_app.py     # giao diện
.venv/bin/pytest -q && .venv/bin/ruff check .    # kiểm tra
```

Bản scan mất vài phút ở lần OCR đầu tiên, sau đó dùng cache trong `.cache/`.

## Tài liệu

- Luật làm việc: `CLAUDE.md` · Quyết định kỹ thuật: `DECISIONS.md`
- Task và tiêu chí nghiệm thu: `tasks/` · Trello board "AI Agents"
- Câu hỏi thử: `tests/test_queries.md` · Giao diện chuẩn: `docs/design/streamlit-prototype.html`
