# S0-04 · Config + LLM factory

**Status:** Done  
**Trello:** https://trello.com/c/MimN51o0

## Requirement

- Mọi cấu hình đọc từ `.env`; đổi sang model trường cấp không phải sửa code.

## Acceptance criteria

- [x] Đủ biến OPENAI_API_KEY, MONGODB_URI, CHAT_MODEL, EMBED_MODEL, TOP_K, CHUNK_SIZE
- [x] `get_llm()` và `get_embeddings()` đọc từ config
- [x] Thiếu khoá thì báo lỗi dễ hiểu, không in khoá ra
- [x] Đổi model/cổng chỉ bằng `.env` (`CHAT_MODEL`, `OPENAI_BASE_URL`)

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_ingest.py -k 'model or missing or usage'`
