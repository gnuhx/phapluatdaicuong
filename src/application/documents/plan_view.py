"""Data for the "🗺️ Bản đồ" tab: one plain dict, embedded as JSON in the map page.

Built from MongoDB on every view: items and positions from `plan_features`, scale numbers
re-read from the chunks (domain/plan_map.figures), the passages behind every item so a click
on "căn cứ" opens the original text inside the map. Never holds a key.
"""

from __future__ import annotations

import math
from typing import Any

from src.domain.plan_map import FUNCTIONS, KINDS, PHASES, figures
from src.domain.ports import ChunkStore, PlanStore
from src.domain.text import excerpt

DEFAULT_CENTER = [108.2, 10.99]  # used only when nothing could be placed
PASSAGE_CHARS = 1500
MILESTONE_ITEMS = 5
SPREAD_M = 450


def _phase_of_year(year: str, years: list[str]) -> str | None:
    """2030 -> "2030", 2050 -> "2050", the earliest other year (e.g. 2025) -> hien_trang."""
    if year in ("2030", "2050"):
        return year
    others = sorted(y for y in years if y not in ("2030", "2050"))
    return "hien_trang" if others and year == others[0] else None


def milestones(features: list[dict[str, Any]], so_lieu: dict[str, Any]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {p: [] for p in PHASES}
    pop = so_lieu.get("dan_so")
    if pop:
        for year, value in sorted(pop["nam"].items()):
            phase = _phase_of_year(year, list(pop["nam"]))
            if phase:
                people = f"{value:,}".replace(",", ".")
                out[phase].append(f"Dân số {year}: khoảng {people} người ({pop['can_cu']})")
    for phase in PHASES:
        named = [f for f in features if f["giai_doan"] == phase and f["loai"] != "dia_danh"]
        for f in named[:MILESTONE_ITEMS]:
            out[phase].append(f"{KINDS[f['loai']]}: {f['ten']}")
        if len(named) > MILESTONE_ITEMS:
            out[phase].append(f"… và {len(named) - MILESTONE_ITEMS} mục khác")
    return out


def _props(f: dict[str, Any]) -> dict[str, Any]:
    return {k: f.get(k) or "" for k in ("key", "loai", "ten", "chuc_nang", "trang_thai",
                                        "giai_doan", "nguon", "vi_tri", "chunk_id", "trich",
                                        "mo_ta", "dia_chi", "tra_theo", "ghep")}


def spread(features: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Estimated items that share one point (several found by the same ward) are fanned out in
    a small spiral so each can be clicked. Display only: the saved position is not changed, and
    the shift stays inside the dashed "estimated" circle."""
    seen: dict[tuple[float, ...], int] = {}
    out = []
    for f in features:
        g = f["geometry"]
        if f.get("nguon") == "geocode" and g["type"] == "Point":
            lng, lat = g["coordinates"]
            n = seen.get((lng, lat), 0)
            seen[(lng, lat)] = n + 1
            r, angle = SPREAD_M * math.sqrt(n) / 111_200, n * 2.39996  # golden angle
            g = {"type": "Point", "coordinates": [
                lng + r * math.cos(angle) / math.cos(math.radians(lat)),
                lat + r * math.sin(angle)]}
        out.append({**f, "geometry": g})
    return out


def _center(run: dict[str, Any], drawn: list[dict[str, Any]]) -> list[float]:
    if run.get("center"):
        return list(run["center"])
    points = [f["geometry"]["coordinates"] for f in drawn if f["geometry"]["type"] == "Point"]
    if points:
        return [sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)]
    return DEFAULT_CENTER


def map_payload(source: str, plans: PlanStore, chunks: ChunkStore) -> dict[str, Any] | None:
    """None when the map data was never extracted for this document."""
    run = plans.plan_run(source)
    if run is None:
        return None
    features = sorted(plans.plan_features(source),
                      key=lambda f: (PHASES.index(f["giai_doan"]), f["loai"], f["ten"]))
    all_chunks = chunks.list_chunks(source)
    so_lieu = figures(all_chunks)
    drawn = spread([f for f in features if f.get("geometry")])
    listed = [f for f in features if not f.get("geometry")]
    cited = {f["chunk_id"] for f in features}
    cited |= {v["chunk_id"] for v in (so_lieu["tong_dien_tich"], so_lieu["dan_so"]) if v}
    passages = {c.id: {"vi_tri": " > ".join(c.metadata.get("path", [])),
                       "text": excerpt(c.text, PASSAGE_CHARS)}
                for c in all_chunks if c.id in cited}
    return {
        "meta": {"source": source, "so_hieu": run.get("so_hieu") or "",
                 "ten": run.get("ten") or "", "pham_vi": run.get("pham_vi") or "",
                 "center": _center(run, drawn), "zoom": 11 if drawn else 9.5,
                 "at": (run.get("at") or "")[:10],
                 "loi_vi_tri": run.get("loi_vi_tri") or ""},
        "so_lieu": so_lieu,
        "moc": milestones(features, so_lieu),
        "geo": {"type": "FeatureCollection",
                "features": [{"type": "Feature", "geometry": f["geometry"],
                              "properties": _props(f)} for f in drawn]},
        "danh_sach": [_props(f) for f in listed],
        "can_cu": passages,
        "functions": FUNCTIONS,
        "counts": {"tong": len(features), "so_hoa": sum(f.get("nguon") == "so_hoa"
                                                        for f in features),
                   "geocode": sum(f.get("nguon") == "geocode" for f in features),
                   "chua_ve": len(listed)},
    }
