# Deploy lên AWS (EC2 + SSM + S3 + CloudWatch)

Một EC2, ba container: `caddy` (HTTPS, cổng 443) → `app` (Streamlit) → `mcp` (tool, chỉ mạng nội bộ).
Dữ liệu ở MongoDB Atlas; file gốc ở S3; secrets ở SSM; log ở CloudWatch.
Demo chính vẫn chạy local cho chắc; EC2 là bản online để gửi link.

Thử bản production ngay trên máy mình trước:

```bash
docker compose -f compose.yaml -f infra/docker-compose.prod.yml up -d --build
# mở https://localhost (trình duyệt cảnh báo chứng chỉ vì là CA nội bộ của Caddy, bấm tiếp tục)
docker compose -f compose.yaml -f infra/docker-compose.prod.yml down
```

## Các bước bạn tự làm trên AWS console (region ap-southeast-1, Singapore)

Ước tính chi phí: t3.small khoảng 0,026 USD/giờ (khoảng 19 USD/tháng nếu chạy liên tục; tắt máy khi
không dùng). Elastic IP miễn phí khi gắn vào máy đang chạy, tính phí khi máy tắt. S3 và CloudWatch vài cent.

1. **SSM Parameter Store** (Systems Manager → Parameter Store → Create parameter), tạo 4 tham số (thêm `TAVILY_API_KEY` nếu muốn bật tra web, `VIETMAP_*` nếu muốn bật bản đồ):
   | Tên | Loại | Giá trị |
   |---|---|---|
   | `/phapluat/OPENAI_API_KEY` | SecureString | khoá OpenAI |
   | `/phapluat/MONGODB_URI` | SecureString | chuỗi kết nối Atlas |
   | `/phapluat/MONGODB_DB` | String | tên database (giống `.env` ở máy bạn) |
   | `/phapluat/ADMIN_TOKEN` | SecureString | mã quản trị (xoá lịch sử, xoá tài liệu); bỏ qua thì ẩn các nút đó |
   | `/phapluat/TAVILY_API_KEY` | SecureString | khoá Tavily cho tool `web_search` (D-032); bỏ qua thì tool tắt, agent chỉ dùng kho |
   | `/phapluat/VIETMAP_TILE_KEY` | SecureString | key bản đồ VietMap (D-035); key này **lộ ra trình duyệt**, phải giới hạn HTTP referer theo domain sslip/Elastic IP (xem README gốc) |
   | `/phapluat/VIETMAP_SERVICES_KEY` | SecureString | key tra cứu VietMap (Search/Place), chỉ backend dùng; bỏ qua thì không tra được toạ độ |

   Có thể thêm tham số khác dạng `/phapluat/CHAT_MODEL`, `/phapluat/FUSION_RAG`...: mọi tham số dưới
   `/phapluat/` đều thành biến môi trường của container.
2. **S3**: tạo bucket private (Block all public access), vd `phapluat-raw-<tên bạn>`.
3. **IAM**: tạo policy từ [`iam-policy.json`](iam-policy.json) (thay `ACCOUNT_ID` và `BUCKET_NAME`),
   rồi tạo role cho EC2 gắn policy đó **và** `AmazonSSMManagedInstanceCore` (bắt buộc cho CI/CD: GitHub
   gửi lệnh deploy qua SSM; cũng cho phép vào máy bằng Session Manager thay SSH).
4. **Security group**: inbound `443/tcp` và `443/udp` từ 0.0.0.0/0; `22/tcp` chỉ từ IP của bạn
   (bỏ nếu dùng Session Manager). Không mở 8501 hay 8000. Mở thêm `80/tcp` nếu muốn tự chuyển
   http → https (Caddy vẫn lấy được chứng chỉ chỉ với cổng 443).
5. **Elastic IP**: allocate một địa chỉ. Chưa có tên miền thì dùng `sslip.io`: IP `13.229.10.20` có
   sẵn tên `13-229-10-20.sslip.io`, Let's Encrypt cấp chứng chỉ được cho tên này.
6. **EC2**: Ubuntu Server 24.04, `t3.small` (2 GB RAM; t3.micro 1 GB dễ thiếu RAM khi OCR), ổ 20 GB,
   chọn role ở bước 3, security group ở bước 4. Ở *Advanced details → User data*, dán
   [`user-data.sh`](user-data.sh) sau khi sửa `S3_BUCKET` và `SITE_ADDRESS`. Repo private thì đổi
   `REPO_URL` sang dạng có token chỉ đọc, hoặc clone tay sau khi vào máy.
7. Gắn Elastic IP vào máy.
8. **Atlas** → Network Access → thêm Elastic IP.
9. Chờ khoảng 10 phút (build image lần đầu), mở `https://<SITE_ADDRESS>`.

## Kiểm tra trên máy EC2

```bash
systemctl status phapluat                       # stack đã lên chưa
sudo docker compose -f compose.yaml -f infra/docker-compose.prod.yml ps
aws logs tail /phapluat --follow --region ap-southeast-1   # log trên CloudWatch
```

Cập nhật code: tự động khi push lên `main` (mục CI/CD bên dưới). Làm tay:
`sudo /opt/phapluat/infra/aws/deploy.sh $(git -C /opt/phapluat ls-remote origin main | cut -f1)`.

## CI/CD: push lên `main` là tự deploy

[`.github/workflows/ci.yml`](../../.github/workflows/ci.yml):

```
pull request ─► test (ruff + pytest, mock, không cần secret)
push main    ─► test ─► deploy: GitHub đăng nhập AWS bằng OIDC
                         ─► SSM Run Command trên EC2: infra/aws/deploy.sh <commit>
                              git checkout commit → đọc lại secrets → compose up -d --build
                              → chờ app healthy; không healthy thì quay về commit cũ, job đỏ
                         ─► curl https://<SITE_URL>/_stcore/health
```

Chưa khai báo biến `EC2_INSTANCE_ID` và `AWS_ROLE_ARN` trên GitHub thì job deploy tự bỏ qua (CI vẫn chạy).

Các bước bạn tự làm (sau khi đã có EC2 ở trên):

1. **IAM → Identity providers → Add provider**: OpenID Connect, URL
   `https://token.actions.githubusercontent.com`, audience `sts.amazonaws.com`.
2. **IAM → Roles → Create role → Custom trust policy**: dán
   [`github-deploy-trust.json`](github-deploy-trust.json) (thay `ACCOUNT_ID`). Gắn inline policy
   [`github-deploy-policy.json`](github-deploy-policy.json) (thay `ACCOUNT_ID`, `INSTANCE_ID`). Đặt tên
   vd `phapluat-github-deploy`. Role này chỉ được gửi lệnh tới đúng một máy, và chỉ GitHub Actions
   của repo này, ở environment `production`, mới nhận được nó.
3. Role của EC2 có `AmazonSSMManagedInstanceCore` (bước 3 ở trên). Kiểm tra: Systems Manager →
   Fleet Manager thấy máy ở trạng thái Online.
4. **GitHub → Settings → Environments → New environment** `production` → Deployment branches:
   chỉ `main`. (Tuỳ chọn: Required reviewers nếu muốn bấm duyệt trước mỗi lần deploy.)
5. **GitHub → Settings → Secrets and variables → Actions → Variables** (không phải secret, không có gì
   bí mật):
   | Biến | Giá trị |
   |---|---|
   | `AWS_ROLE_ARN` | `arn:aws:iam::<account>:role/phapluat-github-deploy` |
   | `EC2_INSTANCE_ID` | `i-0...` |
   | `AWS_REGION` | `ap-southeast-1` (bỏ trống cũng được) |
   | `SITE_URL` | `https://<SITE_ADDRESS>` |
6. **Repo private:** máy EC2 cần `git fetch` được. Tạo deploy key chỉ đọc (Settings → Deploy keys),
   đặt private key ở `/root/.ssh/` trên máy và đổi remote:
   `sudo git -C /opt/phapluat remote set-url origin git@github.com:gnuhx/phapluatdaicuong.git`.
7. (Nên làm) **Settings → Branches → rule cho `main`**: Require status checks → chọn `test`, để code
   chưa qua test không vào được `main`.

Deploy lại bằng tay: tab Actions → CI/CD → Run workflow. Mỗi lần deploy mất khoảng 1–3 phút (build
image ngay trên t3.small); app gián đoạn vài giây lúc thay container.

## Thiết kế

- **Secrets:** máy đọc SSM bằng IAM role của chính nó, không có khoá AWS nào trên máy. Lúc khởi động,
  [`fetch-secrets.sh`](fetch-secrets.sh) ghi các giá trị vào `/run/phapluat/app.env` (tmpfs: chỉ nằm
  trong RAM, quyền 600, mất khi tắt máy); compose đọc file đó qua `ENV_FILE`.
- **File gốc:** `data/raw` là thư mục trên máy (thay container không mất); [`s3-sync.sh`](s3-sync.sh)
  kéo từ S3 về lúc khởi động và đẩy lên mỗi 5 phút (systemd timer), nên thay máy mới cũng không mất.
- **Log:** `infra/docker-compose.aws.yml` đặt logging driver `awslogs`, group `/phapluat`, mỗi container
  một stream.
- **Mạng:** chỉ Caddy mở cổng; app gọi MCP qua mạng nội bộ của Docker (`http://mcp:8000/mcp`).
- **CI/CD:** không SSH, không access key: GitHub nhận quyền AWS tạm thời qua OIDC, chỉ đủ để gửi lệnh
  SSM tới đúng máy này. Máy chạy `deploy.sh` lấy từ chính commit đang deploy, chỉ nhận commit đã nằm
  trên `origin/main`, build image trong lúc container cũ vẫn chạy, và tự quay về commit cũ nếu app
  không healthy sau 5 phút.
