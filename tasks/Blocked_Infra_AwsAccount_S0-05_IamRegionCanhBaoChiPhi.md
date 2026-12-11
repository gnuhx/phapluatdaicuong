# S0-05 · AWS account: IAM, region, cảnh báo chi phí

**Status:** Blocked: chờ người dùng thao tác  
**Trello:** https://trello.com/c/7FDUKzXv

## Requirement

- Tài khoản AWS an toàn, không phát sinh chi phí bất ngờ.

## Acceptance criteria

- [ ] **Bạn làm:** bật AWS Budgets, cảnh báo email
- [ ] **Bạn làm:** IAM user/role quyền tối thiểu
- [ ] **Bạn làm:** chọn region `ap-southeast-1`
- [ ] **Bạn làm:** cài và cấu hình AWS CLI

## Cách kiểm tra

`aws sts get-caller-identity` (không phải root).

## Ghi chú

Không chặn Sprint 1–4, cần trước Sprint 5.
