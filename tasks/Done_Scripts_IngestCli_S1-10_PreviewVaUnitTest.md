# S1-10 · scripts/ingest.py --preview + unit test

**Status:** Done  
**Trello:** https://trello.com/c/42mC2eB1

## Requirement

- Xem chunk không tốn tiền, có test cho các file thật.

## Acceptance criteria

- [x] `--preview` xuất `out/chunks.jsonl`
- [x] In bảng id, loại, path, ký tự, ocr, tiêu đề
- [x] Test BLHS và QĐ 5400 theo card
- [x] Không chunk nào dài hơn MAX_CHARS

## Cách kiểm tra

```bash
.venv/bin/python scripts/ingest.py --preview
.venv/bin/pytest -q
```
