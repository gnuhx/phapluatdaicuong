# S5-01 · Docker hoá: Streamlit app + MCP server + docker-compose

**Status:** Review: code xong, đã chạy thật trên máy local, chờ người dùng review trước khi commit  
**Trello:** https://trello.com/c/k0G5CeiR

## Requirement

- Một lệnh chạy được cả stack production trên máy local trước khi lên AWS.

## Acceptance criteria

- [x] `Dockerfile` cho Streamlit app (UI + agents) và MCP server (một image, hai lệnh chạy)
- [x] Compose: `app` (8501), `mcp` (chỉ mạng nội bộ ở bản production), Caddy (HTTPS), file `infra/docker-compose.prod.yml` + `infra/Caddyfile`
- [x] Chạy được bằng 1 lệnh trên máy local: `docker compose -f compose.yaml -f infra/docker-compose.prod.yml up -d --build`

## Cách kiểm tra

Chạy lệnh trên, mở https://localhost; `curl -sk https://localhost/_stcore/health`

## Kết quả (2026-12-12)

- Đã chạy thật 2026-12-12: https://localhost trả 200, websocket `/_stcore/stream` trả 101, cổng 8501/8000 không vào thẳng được; app trong container gọi `http://mcp:8000/mcp` thấy 5 tool
- Sửa kèm: đường dẫn trong file overlay tính từ gốc repo (lần đầu Docker tạo nhầm thư mục `Caddyfile` rỗng, đã xoá)
