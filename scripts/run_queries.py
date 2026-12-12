"""Run the question set in tests/test_queries.md through the Researcher agent.

  python scripts/run_queries.py --dry-run          list questions + cost estimate, no API call
  python scripts/run_queries.py --only B1,C3       a few questions
  python scripts/run_queries.py --group D,E        whole groups
  python scripts/run_queries.py                    everything

Writes out/query_runs/<time>.jsonl (full events) and <time>.md (report with an empty
"Đúng/Sai" column to mark by hand against the expected answers).
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config.settings import get_settings  # noqa: E402

QUERIES = ROOT / "tests" / "test_queries.md"
OUT = ROOT / "out" / "query_runs"
# Smoke run B2, C3, E1 (2026-12-12): 15.8k in / 570 out per question; padded for safety.
EST_INPUT, EST_OUTPUT = 20_000, 800
PRICES = {"gpt-5.4-mini": (0.75, 4.50), "gpt-5.4-nano": (0.20, 1.25)}  # $ per 1M in / out


def load_queries(path: Path = QUERIES) -> list[dict[str, str]]:
    """Rows like '| B1 | question | ... | expected |' from every table in the file."""
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and re.fullmatch(r"[A-Z]\d+", cells[0]):
            rows.append({"id": cells[0], "group": cells[0][0], "question": cells[1],
                         "hint": cells[2] if len(cells) >= 4 else "",
                         "expected": cells[-1]})
    return rows


def select(rows, only: str | None, group: str | None):
    if only:
        wanted = {x.strip().upper() for x in only.split(",")}
        rows = [r for r in rows if r["id"] in wanted]
    if group:
        groups = {x.strip().upper() for x in group.split(",")}
        rows = [r for r in rows if r["group"] in groups]
    return rows


def cost(model: str, tokens_in: int, tokens_out: int) -> float | None:
    if model not in PRICES:
        return None
    price_in, price_out = PRICES[model]
    return (tokens_in * price_in + tokens_out * price_out) / 1e6


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", help="vd B1,C3")
    parser.add_argument("--group", help="vd D,E")
    parser.add_argument("--dry-run", action="store_true", help="chỉ liệt kê, không gọi API")
    parser.add_argument("--mode", choices=["single", "multi"], default="single")
    parser.add_argument("--fusion", action="store_true", help="bật Fusion RAG")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    settings = get_settings()
    rows = select(load_queries(), args.only, args.group)
    if not rows:
        print("Không có câu hỏi nào khớp.")
        return 1

    estimate = cost(settings.chat_model, EST_INPUT * len(rows), EST_OUTPUT * len(rows))
    print(f"{len(rows)} câu hỏi · model {settings.chat_model} · ước tính "
          + (f"${estimate:.2f}" if estimate is not None else "(chưa có bảng giá cho model này)"))
    if args.dry_run:
        for r in rows:
            print(f"  {r['id']:4} {r['question']}")
        return 0

    from src.agents.contracts import LegalAnswer, to_markdown
    from src.agents.events import stream_events
    from src.agents.wiring import build_agent
    from src.llm.factory import MissingConfig
    from src.llm.usage import usage

    try:
        graph = build_agent(settings, args.mode, fusion=args.fusion)
    except MissingConfig as exc:
        print(f"{exc} Xem .env.example.")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    jsonl, report = OUT / f"{stamp}.jsonl", OUT / f"{stamp}.md"
    results = []
    with jsonl.open("w", encoding="utf-8") as fh:
        for r in rows:
            before_in, before_out, start = usage.input_tokens, usage.output_tokens, time.time()
            events = list(stream_events(graph, r["question"]))
            answer = next((e.data for e in events if e.type == "answer"), None)
            result = {
                **r,
                "tools": [{"name": e.data["name"], "args": e.data["args"]}
                          for e in events if e.type == "tool_call"],
                "answer": answer,
                "markdown": to_markdown(LegalAnswer(**answer)) if answer else "",
                "errors": [e.content for e in events if e.type == "error"],
                "tokens_in": usage.input_tokens - before_in,
                "tokens_out": usage.output_tokens - before_out,
                "seconds": round(time.time() - start, 1),
                "events": [e.to_dict() for e in events],
            }
            results.append(result)
            fh.write(json.dumps(result, ensure_ascii=False) + "\n")
            tools = ", ".join(t["name"] for t in result["tools"]) or "-"
            print(f"{r['id']:4} {result['seconds']:5.1f}s {result['tokens_in']:6} in "
                  f"{result['tokens_out']:5} out | {tools}")
    report.write_text(render_report(results, settings.chat_model), encoding="utf-8")
    total_in = sum(x["tokens_in"] for x in results)
    total_out = sum(x["tokens_out"] for x in results)
    spent = cost(settings.chat_model, total_in, total_out)
    print(f"Xong: {total_in} token vào, {total_out} token ra"
          + (f", khoảng ${spent:.3f}" if spent is not None else "")
          + f"\n  {report.relative_to(ROOT)}\n  {jsonl.relative_to(ROOT)}")
    return 0


def render_report(results: list[dict], model: str) -> str:
    lines = [f"# Kết quả test_queries · {datetime.now():%Y-%m-%d %H:%M} · {model}", "",
             "Chấm tay cột **Đúng/Sai** theo cột Mong đợi.", "",
             "| ID | Câu hỏi | Tool đã gọi | Trả lời ngắn | Mong đợi | Đúng/Sai |",
             "|---|---|---|---|---|---|"]
    for r in results:
        tools = "<br>".join(t["name"] for t in r["tools"]) or "–"
        short = (r["answer"] or {}).get("tom_tat", "") or "; ".join(r["errors"])
        cell = lambda s: s.replace("|", "\\|").replace("\n", " ")  # noqa: E731
        lines.append(f"| {r['id']} | {cell(r['question'])} | {tools} | {cell(short)} | "
                     f"{cell(r['expected'])} |  |")
    for r in results:
        calls = [f"`{t['name']}({json.dumps(t['args'], ensure_ascii=False)})`"
                 for t in r["tools"]]
        lines += ["", f"## {r['id']}. {r['question']}", "",
                  f"*Mong đợi:* {r['expected']}", "",
                  "*Tool:* " + (", ".join(calls) or "không"),
                  f"*Thời gian:* {r['seconds']} s · {r['tokens_in']} token vào, "
                  f"{r['tokens_out']} token ra", "", r["markdown"] or "**Lỗi:** "
                  + "; ".join(r["errors"])]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
