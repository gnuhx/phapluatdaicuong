# S4-03 · Bonus C – Multi-agent: Researcher → Writer → Verify

**Status:** Review: code xong, đã test, chờ người dùng review trước khi commit  
**Trello:** https://trello.com/c/IqNbDtCO

## Requirement

- Tổ chức pipeline: graph là người quản lý, không có LLM supervisor.

## Acceptance criteria

- [x] `contracts.py`: `Finding`, `ResearchNotes` (findings + gaps), `LegalAnswer`
- [x] Researcher: agent ReAct có tool, chỉ xuất `ResearchNotes`
- [x] Writer: không có tool, chỉ đọc `ResearchNotes` (test kiểm Writer không nhận ToolMessage nào)
- [x] Verify: code kiểm trích dẫn, sai thì trả Writer tối đa 1 lần
- [x] Event `handoff` để UI hiện JSON bàn giao (khung 📋)

## Cách kiểm tra

`.venv/bin/pytest -q tests/test_multi_agent.py tests/test_app.py -k multi`; thử: `.venv/bin/python scripts/ask.py --mode multi "..."`

## Kết quả (2026-12-12)

- File: `src/application/research/multi_agent.py`, `src/domain/contracts.py`, `src/application/research/prompts.py`, `src/application/research/events.py`, `app/render.py`
- Chạy thật 2026-12-12 ("Bị bắt OT quá nhiều thì sao?"): Researcher 1 lần search → handoff 1 phát hiện + 2 chỗ thiếu nguồn → Writer trích Điều 107 của 45/2019/QH14, verify qua; 9,0k token, 10 s
