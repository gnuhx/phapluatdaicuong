"""Trích ma trận tác động (heatmap) cho văn bản đã nạp. Gọi LLM một lần cho mỗi phiên bản file.

  python scripts/extract_impacts.py qd5400.pdf --estimate   chỉ ước tính token, không tốn tiền
  python scripts/extract_impacts.py qd5400.pdf              trích thật (bỏ qua nếu file không đổi)
  python scripts/extract_impacts.py blhs.pdf --force        trích lại dù file không đổi
  python scripts/extract_impacts.py qd5400.pdf --map        kèm dữ liệu bản đồ (phân khu, tuyến
                                                            đường, trọng tâm, giai đoạn)
  python scripts/extract_impacts.py qd5400.pdf --map-only   chỉ dữ liệu bản đồ
  python scripts/extract_impacts.py qd5400.pdf --geocode    chỉ tra lại vị trí gần đúng (VietMap,
                                                            không gọi LLM)
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.application.documents.plan_geo import geocode_plan  # noqa: E402
from src.application.ingestion.impacts import run_for_document  # noqa: E402
from src.application.ingestion.plan_map import run_plan_for_document  # noqa: E402
from src.bootstrap import (  # noqa: E402
    chat_counter,
    connect_stores,  # noqa: E402
    geocoder,
    get_llm,
    get_settings,
    usage,
)
from src.domain.errors import MissingConfig  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sources", nargs="+", help="tên file đã nạp, vd qd5400.pdf")
    parser.add_argument("--estimate", action="store_true", help="chỉ ước tính token")
    parser.add_argument("--force", action="store_true", help="trích lại dù file không đổi")
    parser.add_argument("--map", action="store_true",
                        help="trích cả dữ liệu bản đồ (chỉ với quyết định quy hoạch)")
    parser.add_argument("--map-only", action="store_true", help="chỉ trích dữ liệu bản đồ")
    parser.add_argument("--geocode", action="store_true",
                        help="chỉ tra vị trí gần đúng cho dữ liệu bản đồ đã trích, không gọi LLM")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")

    settings = get_settings()
    try:
        llm = None if args.estimate or args.geocode else get_llm(settings)
        # A real run creates the `impacts` indexes the first time.
        stores = connect_stores(settings, ensure_indexes=llm is not None)
    except MissingConfig as exc:
        print(f"{exc} Xem .env.example.")
        return 1
    code = 0
    counter = chat_counter(settings.chat_model)
    for source in args.sources:
        name = Path(source).name
        if args.geocode:
            code |= geocode_run(name, stores, settings)
            continue
        if args.map or args.map_only:
            code |= map_run(name, stores, llm, args, counter, settings)
        if args.map_only:
            continue
        try:
            r = run_for_document(name, stores, llm, force=args.force, estimate_only=args.estimate,
                                 counter=counter)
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
        print(f"Chat {settings.chat_model}: {usage.requests} lần gọi | "
              f"{usage.input_tokens} token vào | {usage.output_tokens} token ra")
    return code


def map_run(name, stores, llm, args, counter, settings) -> int:
    try:
        r = run_plan_for_document(name, stores, llm, force=args.force,
                                  estimate_only=args.estimate, counter=counter)
    except ValueError as exc:
        print(f"{name} [bản đồ]: {exc}")
        return 1
    if r["status"] == "not_plan":
        print(f"{name} [bản đồ]: không phải quyết định quy hoạch, bỏ qua")
    elif r["status"] == "skipped":
        print(f"{name} [bản đồ]: file không đổi, đã có {r.get('features')} đối tượng "
              "(dùng --force để trích lại)")
    else:
        print(f"{name} [bản đồ]: {r['batches']} lần gọi · ~{r['input_tokens']} token vào · "
              f"~{r['output_tokens']} token ra "
              f"({'ước tính thô' if r.get('rough') else 'ước tính'})")
        if r["status"] == "done":
            print(f"  -> {r['features']} đối tượng · bỏ {r['dropped']} mục sai id/trích dẫn bịa"
                  f" · {r['failed_batches']} lần gọi lỗi · phạm vi: {r['pham_vi'] or '—'}")
            return geocode_run(name, stores, settings)
    return 0


def geocode_run(name, stores, settings) -> int:
    coder = geocoder(settings)
    if coder is None:
        print(f"{name} [vị trí]: thiếu VIETMAP_SERVICES_KEY, chưa tra vị trí gần đúng")
        return 0
    try:
        r = geocode_plan(name, stores.plan_store, coder, stores.geocode_cache)
    except ValueError as exc:
        print(f"{name} [vị trí]: {exc}")
        return 1
    print(f"{name} [vị trí]: đặt được {r['found']} · chỉ liệt kê {r['missing']} · "
          f"{r['calls']} lần tra VietMap · {r['cached']} từ cache")
    if r.get("loi"):
        print(f"  ! dừng: {r['loi']}")
    return 1 if r.get("loi") else 0


if __name__ == "__main__":
    sys.exit(main())
