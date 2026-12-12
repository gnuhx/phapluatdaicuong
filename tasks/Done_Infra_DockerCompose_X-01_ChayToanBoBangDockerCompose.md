# X-01 · Chạy toàn bộ hệ thống bằng Docker Compose

**Status:** Done  
**Trello:** chưa có card (người dùng yêu cầu trực tiếp ngày 2026-12-12). Phần deploy EC2 vẫn thuộc Sprint 5.

## Requirement

- Một lệnh `docker compose up` là chạy được app, không cần cài Python hay Tesseract.
- MongoDB không chạy trong Docker: kết nối Mongo ở xa bằng `MONGODB_URI` (yêu cầu ngày 2026-12-12).
- Ingest và test cũng chạy được trong container.
- Khoá không được đưa vào image.

## Acceptance criteria

- [x] `Dockerfile` (python:3.12-slim), có sẵn `vie.traineddata`, target `dev` thêm pytest và ruff
- [x] `compose.yaml` ở gốc repo gọi `infra/docker-compose.yml`: `app`, job `ingest`, `test`; không có service database
- [x] App healthy, `GET /_stcore/health` trả `ok`, cổng 8501
- [x] `docker compose run --rm test`: ruff sạch, 54 passed
- [x] `docker compose run --rm ingest --preview`: 6 file, 245 chunk (dùng lại cache OCR trên máy)
- [ ] Kết nối Mongo ở xa từ container (chờ `MONGODB_URI`)
- [x] Chưa có khoá: `ingest` báo rõ "Chưa có OPENAI_API_KEY"
- [x] File tạo trong `data/`, `.cache/`, `out/` vẫn thuộc user trên máy (UID 1000)
- [ ] Ingest thật với OpenAI trong container (chờ khoá)

## Cách kiểm tra

```bash
docker compose up -d --build
docker compose ps                      # app healthy
docker compose run --rm test
docker compose run --rm ingest --preview
```
