# S0-03 · MongoDB Atlas cluster (AWS Singapore)

**Status:** Blocked: chờ người dùng thao tác  
**Trello:** https://trello.com/c/QcNbhwrm

## Requirement

- Một cluster Atlas có Vector Search, gần region deploy.

## Acceptance criteria

- [ ] **Bạn làm:** tạo cluster AWS `ap-southeast-1`
- [ ] **Bạn làm:** kiểm tra gói free hỗ trợ Vector Search và giới hạn
- [ ] **Bạn làm:** tạo DB user, IP access list, ghi `MONGODB_URI` vào `.env`
- [x] Code tự tạo collections `documents`, `chunks`, `manifest`, `conversations`

## Cách kiểm tra

Điền `.env` xong, chạy lệnh ở S0-02: collections và index được tạo tự động.
