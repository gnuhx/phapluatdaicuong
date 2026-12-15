"""Positions for the map items of a decision (Sprint 8, card 3).

The decision names places but holds no coordinates or boundaries. Two ways to place an item:
1. `geocode_plan`: search its name, else the one or two wards it names, with VietMap (backend
   only), around the decision's area. Runs by itself after the extraction. A hit is kept only
   if it carries the searched name and lies near that area. The result is one point, drawn as
   "vị trí theo địa danh, chưa phải ranh giới quy hoạch". Every query is cached, found or not.
2. `match_geojson` + `apply_matches`: boundaries digitised from the planning drawings (e.g.
   QGIS) are matched to the extracted items by name; a person checks every pair before it is
   saved as `so_hoa`.
Never drawn: an item with neither (it stays in the list under the map).
"""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from collections.abc import Callable
from statistics import median
from typing import Any

from src.domain.errors import GeocodeError
from src.domain.plan_map import KINDS
from src.domain.ports import GeocodeCache, Geocoder, PlanStore
from src.domain.text import fold

log = logging.getLogger(__name__)

GEOMETRIES = {"Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon"}
NAME_KEYS = ("ten", "name", "Name", "NAME", "TEN", "Ten", "ten_khu", "label")
SKIP = "(bỏ qua)"

RADIUS_KM = 40  # from the middle of the decision's area: covers the neighbouring communes
MAX_NEAR = 2  # an item tied to more places than this has no single position
CENTER_PLACES = 6
DIRECTIONS = {"Bắc", "Nam", "Đông", "Tây"}
ADMIN = re.compile(r"(phường|xã|thị trấn|thị xã|thành phố|đặc khu)\s+", re.IGNORECASE)
COUNTED = re.compile(r"\s*\d+\s+(?:phường|xã)(?:\s+liền kề)?\s*:?\s*", re.IGNORECASE)
ROAD_NUMBER = re.compile(r"(?:quốc lộ|tỉnh lộ|hương lộ|QL|ĐT|TL|CT)[\s.]*\d+", re.IGNORECASE)
ROAD_WORDS = re.compile(r"^(?:(?:tuyến|trục|đường)\s+)+", re.IGNORECASE)


def cache_key(query: str, focus: tuple[float, float] | None) -> str:
    where = f"{focus[0]:.2f},{focus[1]:.2f}" if focus else "-"
    return f"{' '.join(fold(query).split())}|{where}"


def lookup(query: str, geocoder: Geocoder, cache: GeocodeCache | None,
           focus: tuple[float, float] | None, stats: dict[str, int]) -> dict[str, Any] | None:
    """One cached search, keeping only a hit that really carries the searched name.
    GeocodeError (key refused, quota, network) is not cached."""
    key = cache_key(query, focus)
    if cache is not None and (hit := cache.get(key)) is not None:
        stats["cached"] += 1
        return hit.get("point")
    name = query.split(",")[0]
    point = geocoder.geocode(query, focus, lambda found: same_place(name, found))
    stats["calls"] += 1
    if cache is not None:
        cache.put(key, {"query": query, "point": point})
    return point


# ---- which names are worth searching -------------------------------------------------------

def province(pham_vi: str) -> str:
    """"06 phường liền kề (...), tỉnh Lâm Đồng" -> "tỉnh Lâm Đồng"; "" when not named."""
    found = re.findall(r"(?:tỉnh|thành phố)\s+[^,;()]+", pham_vi)
    return found[-1].strip() if found else ""


def is_specific(name: str) -> bool:
    """Does the text hold a proper noun or a road number? "khu đô thị mới", "trục Bắc - Nam",
    "Khu vực 2 - Cực công cộng phía Bắc" do not: searching them returns a random place."""
    if COUNTED.match(name):
        return False
    if ROAD_NUMBER.search(name):
        return True
    for part in re.split(r"[-–:;,()]", name):
        for word in part.split()[1:]:  # the first word is capitalised by grammar alone
            if word[0].isupper() and not word.isupper() and word not in DIRECTIONS:
                return True
    return False


def _places(text: str) -> list[str]:
    """"06 phường liền kề (Tiến Thành, Bình Thuận và Mũi Né)" -> the three names."""
    parts = re.split(r"[,;()]|\s+và\s+", COUNTED.sub("", text))
    return [p for p in (" ".join(x.split()).strip(" .:") for x in parts) if p and is_specific(p)]


def admin_units(pham_vi: str, features: list[dict[str, Any]]) -> dict[str, str]:
    """Folded bare name -> name with its level ("mui ne" -> "phường Mũi Né"), read from the
    document itself. The level matters: "Bình Thuận" is a ward here and a former province."""
    units: dict[str, str] = {}
    scope = pham_vi.replace(province(pham_vi), "") if province(pham_vi) else pham_vi
    if level := re.search(r"\b(phường|xã)\b", scope):
        for p in _places(scope):
            bare = ADMIN.sub("", p)
            units.setdefault(_plain(bare), f"{level[1]} {bare}")
    for f in features:
        for text in (f["ten"], *(f.get("dia_danh") or [])):
            for p in _places(text):
                if m := ADMIN.match(p):
                    bare = p[m.end():]
                    units.setdefault(_plain(bare), f"{m[1].lower()} {bare}")
    return units


def own_name(feature: dict[str, Any], units: dict[str, str]) -> str:
    """The item's name as a map would write it, "" when it is only a description."""
    ten = " ".join(feature["ten"].split())
    if unit := units.get(_plain(ADMIN.sub("", ten))):
        return unit
    if not is_specific(ten):
        return ""
    if feature["loai"] == "duong":
        core = ROAD_WORDS.sub("", ten)
        if core != ten and core[:1].isupper():
            return core if ROAD_NUMBER.match(core) else f"đường {core}"
    return ten


def queries(feature: dict[str, Any], units: dict[str, str]) -> list[str]:
    """Names to search for one item, best first: its own name, else the one or two places the
    text ties it to. An item spread over more places has no single position: no query, it stays
    in the list rather than being stacked on the middle of the map."""
    near = list(dict.fromkeys(
        units.get(_plain(ADMIN.sub("", p)), p)
        for text in feature.get("dia_danh") or [] for p in _places(text)))
    name = own_name(feature, units)
    out = ([name] if name else []) + (near if len(near) <= MAX_NEAR else [])
    return list(dict.fromkeys(out))


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", fold(text)).split())


def same_place(name: str, found: str) -> bool:
    """The search is fuzzy and always answers something: keep a hit only if it names the place."""
    want, got = _plain(name), _plain(found)
    if not want:
        return False
    if re.search(r"\d", want):  # "ĐT.719B" = "ĐT 719B", but "Quốc lộ 1" is not "Quốc lộ 14"
        return bool(re.search(re.escape(want.replace(" ", "")) + r"(?!\d)", got.replace(" ", "")))
    if want.startswith("duong "):  # the road, or a house number on it; not "Trường Trần Phú"
        core = re.escape(want.removeprefix("duong "))
        return bool(re.search(rf"(?:^|\bduong |\d[a-z]? ){core}\b", got))
    short = re.sub(r"^phuong ", "p ", want)
    return any(f" {w} " in f" {got} " for w in (want, short))


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Flat-earth distance between two (lat, lng): enough at the scale of one province."""
    return math.hypot((a[0] - b[0]) * 111.2,
                      (a[1] - b[1]) * 111.2 * math.cos(math.radians((a[0] + b[0]) / 2)))


def _area_center(pham_vi: str, features: list[dict[str, Any]], units: dict[str, str], tail: str,
                 search: Callable[..., dict[str, Any] | None]) -> tuple[float, float] | None:
    """Median of the wards the decision covers: one ward found in the wrong province does not
    move it. Without a list of wards in the scope: the places the items name most."""
    scope = pham_vi.replace(province(pham_vi), "") if province(pham_vi) else pham_vi
    names = [units[k] for p in _places(scope) if (k := _plain(ADMIN.sub("", p))) in units]
    if not names:
        seen = Counter(q for f in features for q in queries(f, units) if ADMIN.match(q))
        names = [n for n, _ in seen.most_common(CENTER_PLACES)]
    points = [p for n in dict.fromkeys(names) if (p := search(f"{n}{tail}", None))]
    if not points:
        return None
    return median(p["lat"] for p in points), median(p["lng"] for p in points)


def geocode_plan(source: str, plans: PlanStore, geocoder: Geocoder,
                 cache: GeocodeCache | None = None) -> dict[str, Any]:
    """Give every item that has no digitised boundary an approximate position, when the text
    allows one. Never raises for the service: a refused key or quota stops the run and comes
    back as `loi` (also saved on the run, so the page can say why the map is empty)."""
    run = plans.plan_run(source)
    if run is None:
        raise ValueError("Chưa trích dữ liệu bản đồ cho văn bản này.")
    stats = {"calls": 0, "cached": 0, "found": 0, "missing": 0}
    out: dict[str, Any] = {}
    pham_vi = run.get("pham_vi") or ""
    features = plans.plan_features(source)
    units = admin_units(pham_vi, features)
    tail = f", {province(pham_vi)}" if province(pham_vi) else ""

    def search(query: str, focus: tuple[float, float] | None) -> dict[str, Any] | None:
        return lookup(query, geocoder, cache, focus, stats)

    try:
        center = _area_center(pham_vi, features, units, tail, search)
        if center is None:
            out["loi"] = ("Không tìm thấy phường/xã nào của quyết định trên VietMap nên không "
                          "kiểm được vị trí nào là đúng.")
        else:
            plans.update_run(source, {"center": [center[1], center[0]]})
            for f in features:
                if f.get("nguon") == "so_hoa":
                    continue
                point, used = None, ""
                for q in queries(f, units):
                    hit = search(f"{q}{tail}", center)
                    if hit and distance_km(center, (hit["lat"], hit["lng"])) <= RADIUS_KM:
                        point, used = hit, q
                        break
                stats["found" if point else "missing"] += 1
                plans.set_geometry(
                    source, f["key"],
                    {"type": "Point", "coordinates": [point["lng"], point["lat"]]}
                    if point else None,
                    "geocode" if point else "van_ban",
                    {"dia_chi": point.get("dia_chi") or "" if point else "", "tra_theo": used})
    except GeocodeError as exc:
        out["loi"] = str(exc)
    plans.update_run(source, {"loi_vi_tri": out.get("loi", "")})
    return {**out, **stats}


# ---- digitised boundaries (GeoJSON) --------------------------------------------------------

def read_geojson(obj: Any) -> list[dict[str, Any]]:
    """A FeatureCollection (or one Feature) -> features with a usable geometry. ValueError
    with a Vietnamese message when the file is not GeoJSON at all."""
    if isinstance(obj, dict) and obj.get("type") == "Feature":
        obj = {"type": "FeatureCollection", "features": [obj]}
    if not isinstance(obj, dict) or obj.get("type") != "FeatureCollection":
        raise ValueError("File không phải GeoJSON (cần FeatureCollection).")
    good = [f for f in obj.get("features") or []
            if isinstance(f, dict) and isinstance(f.get("geometry"), dict)
            and f["geometry"].get("type") in GEOMETRIES and f["geometry"].get("coordinates")]
    if not good:
        raise ValueError("GeoJSON không có đối tượng nào có hình học hợp lệ.")
    return good


def geo_name(feature: dict[str, Any]) -> str:
    props = feature.get("properties") or {}
    return next((str(props[k]).strip() for k in NAME_KEYS if props.get(k)), "")


def _similar(a: str, b: str) -> bool:
    fa, fb = " ".join(fold(a).split()), " ".join(fold(b).split())
    return bool(fa and fb) and (fa == fb or (min(len(fa), len(fb)) >= 6
                                             and (fa in fb or fb in fa)))


def match_geojson(features: list[dict[str, Any]],
                  geo: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per GeoJSON feature with the item it seems to be (by name), for review.

    `key` None: no item found, the reviewer picks one or skips it."""
    rows = []
    for i, g in enumerate(geo):
        name = geo_name(g)
        hit = next((f for f in features if _similar(name, f["ten"])), None)
        rows.append({"i": i, "ten_geojson": name or f"(không tên #{i + 1})",
                     "hinh": g["geometry"]["type"], "key": hit["key"] if hit else None})
    return rows


def label(feature: dict[str, Any]) -> str:
    return f"{feature['ten']} · {KINDS.get(feature['loai'], feature['loai'])}"


def apply_matches(source: str, plans: PlanStore, geo: list[dict[str, Any]],
                  rows: list[dict[str, Any]]) -> int:
    """Save the pairs a person confirmed (`key` set, `ok` true) as digitised boundaries."""
    known = {f["key"] for f in plans.plan_features(source)}
    saved = 0
    for r in rows:
        if not r.get("ok") or r.get("key") not in known:
            continue
        g = geo[r["i"]]
        plans.set_geometry(source, r["key"], g["geometry"], "so_hoa",
                           {"ghep": r["ten_geojson"]})
        saved += 1
    return saved
