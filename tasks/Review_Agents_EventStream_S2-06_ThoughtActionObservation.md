# S2-06 · Event stream: Thought / Action / Observation

**Status:** Review: code xong, đã test, chờ người dùng review trước khi commit  
**Trello:** https://trello.com/c/eIt3CNlm

## Requirement

- Đề bắt buộc hiện quá trình suy luận khi demo: chuẩn hoá thành event để UI (Streamlit, sau này React) hiển thị.

## Acceptance criteria

- [x] Dùng `graph.stream(stream_mode="updates")`
- [x] Event: `thought`, `tool_call`, `tool_result`, `verify`, `handoff`, `answer`, `error`
- [x] Kèm token đã dùng + thời gian từng bước
- [x] Log màu bằng `rich` trên terminal (dự phòng nếu UI lỗi)

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_agent.py -k event`; `.venv/bin/python scripts/ask.py "..."`

## Kết quả (2026-12-12)

- File: `src/application/research/events.py` (`AgentEvent`, `stream_events`, `print_events`), thêm `rich` vào `pyproject.toml`
- `handoff` để sẵn cho multi-agent (Sprint 4), chưa phát ra
- Dùng `stream_mode="updates"` thay `astream_events` (D-018)
