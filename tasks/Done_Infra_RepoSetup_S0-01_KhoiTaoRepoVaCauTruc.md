# S0-01 · Khởi tạo repo & cấu trúc thư mục

**Status:** Done  
**Trello:** https://trello.com/c/KtWuX6NL

## Requirement

- Monorepo theo Ports & Adapters, chạy được trên máy mới chỉ với README.
- Secrets và dữ liệu không bao giờ vào git.

## Acceptance criteria

- [x] `pyproject.toml`, môi trường Python tạo bằng uv
- [x] `ruff check .` và `pytest -q` qua
- [x] `.gitignore` chặn `.env` và `data/`
- [x] README có cách chạy, dùng tên dự án mới
- [x] `DECISIONS.md` có lý do từng lựa chọn

## Cách kiểm tra

```bash
.venv/bin/ruff check . && .venv/bin/pytest -q
git check-ignore .env data/raw/blhs.pdf
```
