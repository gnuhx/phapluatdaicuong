# S4-02 · Bonus B – MCP server cho bộ tool

**Status:** InProgress: chạy được trong container; còn 1 mục chờ người dùng quyết định (D-022)  
**Trello:** https://trello.com/c/qWnzjdZr

## Requirement

- Bộ tool chạy thành server riêng; agent tự khám phá tool qua MCP.

## Acceptance criteria

- [x] `mcp_server/` dùng FastMCP, expose 4 tool + `ingest_file`
- [ ] Chỉ MCP server được đọc/ghi MongoDB (tool của agent đã đi qua MCP; app vẫn đọc Mongo cho lịch sử chat, mục lục, inspector, verify, xem D-022)
- [x] Transport streamable HTTP, container riêng `mcp` trong Docker Compose (cổng 8000)
- [x] Backend dùng `langchain-mcp-adapters`, tự khám phá tool khi khởi động (`MCP_URL`)
- [x] Demo: đã chạy server trong container, client lấy được danh sách 5 tool và gọi `list_documents`, `get_section` trên Atlas

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_mcp.py`; chạy: `docker compose up -d mcp`, app dùng MCP: `APP_MCP_URL=http://mcp:8000/mcp docker compose up -d`

## Kết quả (2026-12-12)

- File: `mcp_server/server.py`, `src/infrastructure/tools/mcp_client.py`, `src/bootstrap.py`, `infra/docker-compose.yml`, `Dockerfile`, `pyproject.toml` (+ `mcp`, `langchain-mcp-adapters`)
- Agent chỉ nhận 4 tool đọc; `ingest_file` bị lọc ra (chống prompt injection ghi vào kho)
- Test end-to-end: server HTTP thật trong test, agent khám phá tool và gọi được
