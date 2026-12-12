# S5-02 · Deploy lên EC2 (Streamlit + MCP server)

**Status:** Blocked: cần người dùng thao tác trên AWS console và Atlas (CLAUDE.md luật 8)  
**Trello:** https://trello.com/c/kEpDl7Gs

## Requirement

- 1 instance, 3 container (caddy, app, mcp). Demo chính vẫn chạy local; EC2 là bản online để gửi link.

## Acceptance criteria

- [ ] EC2 nhỏ, Ubuntu, Elastic IP (người dùng tạo; `infra/aws/user-data.sh` cài Docker và chạy stack)
- [ ] Security group: chỉ mở 443 (và 22 cho IP của bạn), không mở thẳng 8501 (người dùng tạo; bản production không mở 8501/8000)
- [ ] Caddy reverse proxy → `app:8501`, tự lấy HTTPS (đã có `infra/Caddyfile`, chạy thử local được)
- [ ] Thêm Elastic IP vào Atlas IP access list (người dùng làm)

## Cách kiểm tra

Làm theo `infra/aws/README.md`, rồi mở `https://<SITE_ADDRESS>`

## Kết quả (2026-12-12)

- File chuẩn bị sẵn: `infra/aws/user-data.sh`, `infra/aws/systemd/*`, `infra/aws/README.md` (9 bước trên console)
