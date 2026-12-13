"""Trích ma trận tác động (heatmap) cho văn bản đã nạp. Gọi LLM một lần cho mỗi phiên bản file.

  python scripts/extract_impacts.py qd5400.pdf --estimate   chỉ ước tính token, không tốn tiền
  python scripts/extract_impacts.py qd5400.pdf              trích thật (bỏ qua nếu file không đổi)
  python scripts/extract_impacts.py blhs.pdf --force        trích lại dù file không đổi
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config.settings import get_settings  # noqa: E402
from src.ingestion.impacts import run_for_document  # noqa: E402
from src.llm.factory import MissingConfig, get_llm  # noqa: E402
from src.llm.tokens import chat_counter  # noqa: E402
from src.retrieval.mongo_repository import MongoVectorRepository  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sources", nargs="+", help="tên file đã nạp, vd qd5400.pdf")
    parser.add_argument("--estimate", action="store_true", help="chỉ ước tính token")
    parser.add_argument("--force", action="store_true", help="trích lại dù file không đổi")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")

    settings = get_settings()
    try:
        repo = MongoVectorRepository.connect(settings)
        llm = None if args.estimate else get_llm(settings)
        if llm is not None:
            repo.ensure_indexes()  # creates the `impacts` indexes on first run
    except MissingConfig as exc:
        print(f"{exc} Xem .env.example.")
        return 1
    code = 0
    for source in args.sources:
        name = Path(source).name
        try:
            r = run_for_document(name, repo, llm, force=args.force, estimate_only=args.estimate,
                                 counter=chat_counter(settings.chat_model))
        except ValueError as exc:
            print(f"{name}: {exc}")
            code = 1
            continue
        if r["status"] == "skipped":
            print(f"{name}: file không đổi, đã có {r.get('records')} ô (dùng --force để trích lại)")
            continue
        print(f"{name}: {r['chunks']} đoạn · {r['batches']} lần gọi · "
              f"~{r['input_tokens']} token vào · ~{r['output_tokens']} token ra "
              f"({'ước tính thô' if r.get('rough') else 'ước tính'})")
        if r["status"] == "done":
            print(f"  -> {r['records']} bản ghi tác động · bỏ {r['dropped']} mục sai id/hạng mục"
                  f" · hạ {r['downgraded']} trích dẫn không khớp xuống nhận định"
                  f" · {r['failed_batches']} lần gọi lỗi")
            if r["unknown_groups"]:
                print(f"  ! nhóm lạ vào hàng chờ duyệt: {', '.join(r['unknown_groups'])}")
    if llm is not None:
        from src.llm.usage import usage

        print(f"Chat {settings.chat_model}: {usage.requests} lần gọi | "
              f"{usage.input_tokens} token vào | {usage.output_tokens} token ra")
    return code


if __name__ == "__main__":
    sys.exit(main())
