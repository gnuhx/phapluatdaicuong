# S5-06 · CI/CD: push lên main → test → tự deploy lên EC2

**Status:** Review: code xong, đã kiểm ở local (giả lập AWS); phần chạy thật chờ người dùng tạo EC2, role OIDC và biến trên GitHub  
**Trello:** chưa có card (việc thêm theo yêu cầu ngày 2026-12-12)

## Requirement

- Merge hoặc push lên `main` thì tự chạy test, qua thì tự deploy bản mới lên EC2; không lưu khoá AWS hay SSH trên GitHub.

## Acceptance criteria

- [x] `.github/workflows/ci.yml`: job `test` (ruff + pytest) cho pull request và push `main`; job `deploy` chỉ chạy sau `test`, chỉ trên `main`, tự bỏ qua khi chưa khai báo biến
- [x] Xác thực AWS bằng OIDC; role chỉ được `ssm:SendCommand` tới một instance (`infra/aws/github-deploy-trust.json`, `github-deploy-policy.json`)
- [x] `infra/aws/deploy.sh` trên EC2: checkout đúng commit, đọc lại secrets, build trong lúc bản cũ vẫn chạy, chờ healthy, không healthy thì quay về commit cũ
- [x] `infra/aws/trigger-deploy.sh` trên runner: gửi lệnh SSM, chờ, in log của máy, job đỏ nếu deploy lỗi
- [x] Hướng dẫn các bước console trong `infra/aws/README.md` (mục CI/CD), quyết định D-025
- [ ] Chạy thật một lần: push lên `main` → job deploy xanh → `SITE_URL` trả 200 (cần người dùng làm các bước AWS/GitHub)

## Cách kiểm tra

```bash
pytest -q tests/test_infra.py      # deploy.sh chạy thật với git + docker/systemctl/aws giả
docker run --rm -v "$PWD":/repo -w /repo rhysd/actionlint:latest
```

## Kết quả (2026-12-12)

- actionlint sạch; shellcheck sạch cho các script mới
- Giả lập: commit lỗi → rollback về commit cũ, exit 1; commit tốt → exit 0; sha không có trên main / sai dạng / máy có sửa tay → từ chối
- `trigger-deploy.sh` với `aws` giả chạy đúng lệnh từ xa trên máy giả lập: Success khi tốt, Failed (job đỏ) khi rollback
- Bộ test chạy trong container `python:3.12` sạch (không `.env`, không `data/`): ruff qua, pytest qua, các test cần file thật tự bỏ qua
- Sửa kèm: dry run phát hiện `/etc/default/phapluat` không đọc được bằng bash (giá trị có dấu cách); đã thêm ngoặc kép trong `user-data.sh` và cho `deploy.sh` đọc file theo kiểu systemd
