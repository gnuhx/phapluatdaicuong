# S5-03 · Secrets, S3 lưu file gốc, CloudWatch log

**Status:** Blocked: script xong và đã thử với AWS CLI giả; cần người dùng tạo SSM, S3, IAM role  
**Trello:** https://trello.com/c/HQDOSHDv

## Requirement

- Không chép khoá lên server, không mất file gốc khi thay máy, xem log tập trung.

## Acceptance criteria

- [ ] `OPENAI_API_KEY`, `MONGODB_URI` trong SSM Parameter Store (người dùng tạo; `fetch-secrets.sh` đọc `/phapluat/*`)
- [ ] EC2 dùng IAM role để đọc secrets (policy mẫu `infra/aws/iam-policy.json`; secrets chỉ nằm trong RAM `/run/phapluat/app.env`)
- [ ] Bucket S3 lưu file gốc `data/raw` (`s3-sync.sh` pull lúc khởi động, push mỗi 5 phút)
- [ ] Đẩy log container lên CloudWatch (`infra/docker-compose.aws.yml`, driver awslogs, group `/phapluat`)

## Cách kiểm tra

Đã thử `fetch-secrets.sh` với lệnh `aws` giả: ghi đúng KEY=VALUE (giữ `=`, `&`), quyền 600; compose đọc được qua `ENV_FILE`

## Kết quả (2026-12-12)

- File: `infra/aws/fetch-secrets.sh`, `infra/aws/s3-sync.sh`, `infra/aws/iam-policy.json`, `infra/docker-compose.aws.yml`; `infra/docker-compose.yml` nhận `ENV_FILE` (D-024)
