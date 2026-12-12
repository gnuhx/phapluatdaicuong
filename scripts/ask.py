"""Ask the Researcher agent from the terminal and watch every step.

  python scripts/ask.py "Phép năm của công ty có cao hơn luật không?"
  python scripts/ask.py --json "..."     one JSON event per line (for scripts)
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agents.events import print_events, stream_events  # noqa: E402
from src.agents.single_agent import build_default_researcher  # noqa: E402
from src.config.settings import get_settings  # noqa: E402
from src.llm.factory import MissingConfig  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question")
    parser.add_argument("--json", action="store_true", help="in event dạng JSON")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    try:
        graph = build_default_researcher(get_settings())
    except MissingConfig as exc:
        print(f"{exc} Xem .env.example.")
        return 1
    events = stream_events(graph, args.question)
    if args.json:
        for ev in events:
            print(json.dumps(ev.to_dict(), ensure_ascii=False))
        return 0
    return 0 if print_events(events) else 1


if __name__ == "__main__":
    sys.exit(main())
