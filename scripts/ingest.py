"""Nạp tài liệu vào kho.

  python scripts/ingest.py --preview            xem chunk, không tốn tiền, xuất out/chunks.jsonl
  python scripts/ingest.py --auto               nạp thật, không hỏi
  python scripts/ingest.py data/raw/blhs.pdf    nạp thật, hỏi duyệt ở 3 điểm
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from langgraph.types import Command  # noqa: E402

from src.config.settings import get_settings  # noqa: E402
from src.ingestion.loaders import SUPPORTED  # noqa: E402
from src.ingestion.pipeline import prepare  # noqa: E402
from src.ingestion.review_graph import build_ingest_graph, make_deps  # noqa: E402
from src.llm.factory import MissingConfig  # noqa: E402


def find_files(paths: list[Path]) -> list[Path]:
    files = []
    for p in paths:
        files += sorted(x for x in p.iterdir() if x.suffix.lower() in SUPPORTED) \
            if p.is_dir() else [p]
    return files


def preview(files: list[Path], settings, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    with out.open("w", encoding="utf-8") as f, \
            out.with_name("dropped.jsonl").open("w", encoding="utf-8") as dropped:
        for path in files:
            doc = prepare(path, settings)
            print(f"\n=== {path.name} | {doc.meta.loai_van_ban} | "
                  f"{doc.meta.so_hieu or 'không có số hiệu'} | {len(doc.chunks)} chunk")
            for w in doc.warnings:
                print(f"  ! {w}")
            print(f"  {'id':<44}{'loại':<12}{'ký tự':>6} {'ocr':<4} path | tiêu đề")
            for c in doc.chunks:
                m = c.metadata
                print(f"  {c.id:<44}{m['loai_van_ban']:<12}{len(c.text):>6} "
                      f"{'có' if m['ocr'] else '-':<4} {' > '.join(m['path'])} | "
                      f"{m['tieu_de'][:50]}")
                f.write(json.dumps(asdict(c), ensure_ascii=False) + "\n")
            for d in doc.dropped:
                dropped.write(json.dumps({"source": path.name, **asdict(d)},
                                         ensure_ascii=False) + "\n")
            total += len(doc.chunks)
    print(f"\n{len(files)} file, {total} chunk -> {out} (chưa embed, chưa tốn tiền)")


def ask(question: dict) -> dict:
    """Terminal version of the three review forms. Enter = accept."""
    print(f"\n{question['title']}")
    if question["step"] == "meta":
        changes = {}
        for key in ("ten", "loai_van_ban", "so_hieu", "ngay_ban_hanh", "co_quan"):
            old = question["meta"].get(key)
            new = input(f"  {key} [{old or ''}]: ").strip()
            if new:
                changes[key] = new
        return {"meta": changes}
    if question["step"] == "quality":
        print("  " + question["message"])
        default = "ocr" if question["can_ocr"] else "skip"
        return {"choice": input(f"  ocr / skip / cancel [{default}]: ").strip() or default}
    print("  " + ", ".join(question["groups"]))
    new = input("  Sửa danh sách (cách nhau dấu phẩy), Enter để duyệt: ").strip()
    return {"groups": new.split(",")} if new else {"ok": True}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="*", type=Path)
    parser.add_argument("--preview", action="store_true", help="chỉ cắt chunk, không embed")
    parser.add_argument("--auto", action="store_true", help="tự duyệt hết")
    parser.add_argument("--force", action="store_true", help="nạp lại dù file không đổi")
    parser.add_argument("--out", type=Path, default=ROOT / "out" / "chunks.jsonl")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")

    settings = get_settings()
    files = find_files(args.paths or [settings.data_dir])
    missing = [str(p) for p in files if not p.exists()]
    if missing or not files:
        print(f"Không tìm thấy file: {', '.join(missing) or settings.data_dir}")
        return 1
    if args.preview:
        preview(files, settings, args.out)
        return 0

    try:
        graph = build_ingest_graph(make_deps(settings))
    except MissingConfig as exc:
        print(f"{exc} Xem .env.example. Muốn chạy thử không cần khoá: thêm --preview")
        return 1
    for path in files:
        config = {"configurable": {"thread_id": str(path.resolve())}}
        state = graph.invoke({"path": str(path), "auto": args.auto, "force": args.force}, config)
        while "__interrupt__" in state:
            answer = ask(state["__interrupt__"][0].value)
            state = graph.invoke(Command(resume=answer), config)
        print(f"{path.name}: {state['status']} | {state.get('chunks', 0)} chunk | "
              f"{state.get('tokens', 0)} token embed")
        for w in state.get("warnings", []):
            print(f"  ! {w}")
    from src.llm.usage import usage

    print(f"Chat {settings.chat_model}: {usage.requests} lần gọi | "
          f"{usage.input_tokens} token vào | {usage.output_tokens} token ra")
    return 0


if __name__ == "__main__":
    sys.exit(main())
