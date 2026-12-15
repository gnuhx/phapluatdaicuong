"""Ask the Researcher agent from the terminal and watch every step.

  python scripts/ask.py "Phép năm của công ty có cao hơn luật không?"
  python scripts/ask.py --json "..."     one JSON event per line (for scripts)
  python scripts/ask.py --mode multi --fusion "Bị bắt OT quá nhiều thì sao?"
  python scripts/ask.py --vai ke_toan "Lương thử việc tối thiểu là bao nhiêu?"
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.application.research.events import print_events, stream_events  # noqa: E402
from src.application.research.personas import DEFAULT, PERSONAS  # noqa: E402
from src.bootstrap import build_agent, get_settings  # noqa: E402
from src.domain.errors import MissingConfig  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question")
    parser.add_argument("--json", action="store_true", help="in event dạng JSON")
    parser.add_argument("--mode", choices=["single", "multi"], default="single",
                        help="single = 1 agent ReAct; multi = Researcher -> Writer")
    parser.add_argument("--fusion", action="store_true", help="bật Fusion RAG (multi-query + RRF)")
    parser.add_argument("--vai", choices=list(PERSONAS), default=DEFAULT,
                        help="trả lời cho vai nào")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    try:
        graph = build_agent(get_settings(), args.mode, fusion=args.fusion)
    except MissingConfig as exc:
        print(f"{exc} Xem .env.example.")
        return 1
    events = stream_events(graph, args.question, vai=args.vai)
    if args.json:
        for ev in events:
            print(json.dumps(ev.to_dict(), ensure_ascii=False))
        return 0
    return 0 if print_events(events) else 1


if __name__ == "__main__":
    sys.exit(main())
