# X-01 · Chạy toàn bộ hệ thống bằng Docker Compose

**Status:** Done  
**Trello:** chưa có card (người dùng yêu cầu trực tiếp ngày 2026-12-12). Phần deploy EC2 vẫn thuộc Sprint 5.

## Requirement

- Một lệnh `docker compose up` là chạy được app và cơ sở dữ liệu, không cần cài Python, Tesseract hay tài khoản Atlas.
- Ingest và test cũng chạy được trong container.
- Khoá không được đưa vào image.

## Acceptance criteria

- [x] `Dockerfile` (python:3.12-slim), có sẵn `vie.traineddata`, target `dev` thêm pytest và ruff
- [x] `compose.yaml` ở gốc repo gọi `infra/docker-compose.yml`: `app`, `mongodb` (atlas-local), job `ingest`, `test`
- [x] App healthy, `GET /_stcore/health` trả `ok`, cổng 8501
- [x] `docker compose run --rm test`: ruff sạch, 54 passed
- [x] `docker compose run --rm ingest --preview`: 6 file, 245 chunk (dùng lại cache OCR trên máy)
- [x] MongoDB local: tạo vector index, `$vectorSearch` có filter trả đúng kết quả (thử bằng vector giả, không gọi OpenAI)
- [x] Chưa có khoá: `ingest` báo rõ "Chưa có OPENAI_API_KEY"
- [x] File tạo trong `data/`, `.cache/`, `out/` vẫn thuộc user trên máy (UID 1000)
- [ ] Ingest thật với OpenAI trong container (chờ khoá)

## Cách kiểm tra

```bash
docker compose up -d --build
docker compose ps                      # app và mongodb đều healthy
docker compose run --rm test
docker compose run --rm ingest --preview
```
