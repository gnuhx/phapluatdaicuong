"""Sprint 8: VietMap development map. Keys, extraction checks, geocoding, GeoJSON, map payload.

No OpenAI, no MongoDB, no VietMap: the LLM is scripted, VietMap is an httpx.MockTransport,
the stores are the in-memory fakes from conftest.
"""

import json
from unittest.mock import MagicMock

import httpx
import pytest

from app.map_view import export_html, export_name, page_html, safe_json
from src import bootstrap
from src.application.documents.plan_geo import (
    admin_units,
    apply_matches,
    cache_key,
    geocode_plan,
    is_specific,
    match_geojson,
    queries,
    read_geojson,
    same_place,
)
from src.application.documents.plan_view import map_payload, milestones, spread
from src.application.ingestion.plan_map import (
    estimate,
    extract_plan,
    map_chunks,
    run_plan_for_document,
)
from src.domain.errors import GeocodeError
from src.domain.models import Chunk
from src.domain.plan_map import FUNCTIONS, PlanItem, PlanItemList, feature_key, figures, population
from src.infrastructure.maps.vietmap import VietMapGeocoder
from src.infrastructure.persistence.mongo.plan_store import MongoPlanStore
from src.infrastructure.settings import Settings
from tests.test_charts import PL02

QD = "5400/QĐ-UBND"
TILE, SERVICES = "tile-PUBLIC-123", "services-SECRET-456"


def dieu(cid, path, text):
    return Chunk(f"{QD}::{cid}", text, {"kind": "dieu", "path": path, "source": "qd5400.pdf",
                                        "so_hieu": QD})


K4 = dieu("D1::K4", ["Điều 1", "Khoản 4"],
          "[QĐ 5400]\n4.1. Quy mô dân số: Hiện trạng năm 2025 khoảng 332.709 người; đến năm\n"
          "2030 khoảng 490.800 người; đến năm 2050 khoảng 850.000 người (trong đó dân số\n"
          "quy đổi từ khách du lịch khoảng 119.000 người năm 2030 và 321.000 người năm 2050).")
KV1 = dieu("D1::K5::a", ["Điều 1", "Khoản 5", "Điểm a"],
           "[QĐ 5400]\na) Khu vực 1 - Lõi đô thị trung tâm:\n- Phạm vi và quy mô: Toàn bộ địa "
           "giới hành chính phường Phan Thiết, phường Phú Thủy và khu vực lấn biển.\n- Định "
           "hướng: nâng cấp Cảng Phan Thiết thành cảng tàu khách chuyên biệt.")
ROADS = dieu("D1::K5::M5.4", ["Điều 1", "Khoản 5", "Mục 5.4"],
             "[QĐ 5400]\nGiao thông: xây dựng tuyến đường ven biển quy mô 4-6 làn xe giai đoạn "
             "đến năm 2030; nâng cấp, mở rộng Quốc lộ 1 đoạn qua đô thị.")
PREAMBLE = Chunk(f"{QD}::MD", "Căn cứ Luật Quy hoạch đô thị", {
    "kind": "mo_dau", "path": ["Mở đầu"], "source": "qd5400.pdf"})
CHUNKS = [PREAMBLE, K4, KV1, ROADS, *PL02]


def plan_item(chunk, loai, ten, trich, giai_doan="2050", trang_thai="", dia_danh=()):
    return PlanItem(loai=loai, ten=ten, chuc_nang="do_thi" if loai == "phan_khu" else "khac",
                    trang_thai=trang_thai, giai_doan=giai_doan, dia_danh=list(dia_danh),
                    chunk_id=chunk.id, trich=trich, mo_ta="Mô tả ngắn")


class FakeLLM:
    def __init__(self, results):
        self.results, self.prompts = results, []

    def with_structured_output(self, schema):
        assert schema is PlanItemList
        return self

    def batch(self, prompts, config=None, return_exceptions=False):
        self.prompts += prompts
        return self.results[:len(prompts)]


def good_llm():
    """One batch: every test passage sits under Điều 1 (batching follows the Điều)."""
    ghost = Chunk(f"{QD}::D9", "", {})
    return FakeLLM([PlanItemList(pham_vi="06 phường, tỉnh Lâm Đồng", items=[
        plan_item(KV1, "phan_khu", "Khu vực 1 - Lõi đô thị trung tâm",
                  "Khu vực 1 - Lõi đô thị trung tâm", "hien_trang",
                  dia_danh=["phường Phan Thiết", "phường Phú Thủy"]),
        plan_item(KV1, "duong", "Cảng Phan Thiết",
                  "nâng cấp Cảng Phan Thiết thành cảng tàu khách", trang_thai="nang_cap"),
        plan_item(KV1, "trong_tam", "Sân bay Phan Thiết mới",
                  "xây dựng sân bay quốc tế Phan Thiết mới"),  # invented quote
        plan_item(ghost, "duong", "Đường bịa", "xây dựng tuyến đường ven biển quy mô"),  # bad id
        plan_item(ROADS, "duong", "Tuyến đường ven biển",
                  "xây dựng tuyến đường ven biển quy mô 4-6 làn xe", "2030", "mo_moi"),
        plan_item(ROADS, "duong", "Quốc lộ 1", "nâng cấp, mở rộng Quốc lộ 1 đoạn qua đô thị",
                  "2050", "nang_cap"),
    ])])


def seed(repo, loai="QUYẾT ĐỊNH"):
    for c in CHUNKS:
        repo.chunks[c.id] = c
    repo.doc_rows["qd5400.pdf"] = {"so_hieu": QD, "ten": "QĐ 5400", "loai_van_ban": loai}
    repo.manifests["qd5400.pdf"] = {"sha256": "abc"}


# ---- card 1: keys ------------------------------------------------------------------------

def test_no_tile_key_means_no_map_and_no_services_key_means_no_geocoder():
    assert bootstrap.map_config(Settings(_env_file=None)) is None
    assert bootstrap.geocoder(Settings(_env_file=None)) is None
    blank = Settings(_env_file=None, vietmap_tile_key=" ", vietmap_services_key="")
    assert bootstrap.map_config(blank) is None and bootstrap.geocoder(blank) is None


def test_browser_config_holds_the_tile_key_only():
    s = Settings(_env_file=None, vietmap_tile_key=TILE, vietmap_services_key=SERVICES)
    config = bootstrap.map_config(s)
    assert config == {"tile_key": TILE, "style": "lm"}
    assert SERVICES not in json.dumps(config)
    assert isinstance(bootstrap.geocoder(s), VietMapGeocoder)


def test_services_key_never_reaches_the_page(repo):
    s = Settings(_env_file=None, vietmap_tile_key=TILE, vietmap_services_key=SERVICES)
    seed(repo)
    run_plan_for_document("qd5400.pdf", repo, good_llm())
    plan = map_payload("qd5400.pdf", repo.plan_store, repo.chunk_store)
    html = page_html(bootstrap.map_config(s), plan, dark=False)
    assert TILE in html and SERVICES not in html
    assert "/*__PLAN__*/" not in html and "/*__CONFIG__*/" not in html
    assert "{ diff: false }" in html  # full style reload: layers survive a base-map change


def test_document_text_cannot_close_the_script_tag():
    text = safe_json({"x": "</script><script>alert(1)</script> & \u2028"})
    assert "</script>" not in text and "<" not in text and "&" not in text
    assert json.loads(text)["x"].startswith("</script>")


def test_worker_messages_survive_the_srcdoc_iframe():
    """st.iframe embeds srcdoc: without the origin fix the library drops every worker message
    and the basemap stays blank with no error. It must be installed before the map is built."""
    html = page_html({"tile_key": TILE, "style": "lm"}, {}, dark=False)
    fix = html.index("\nfixWorkerOrigin();")
    assert "window.Worker = class extends Native" in html
    assert fix < html.index("\nelse initMap();")


def test_every_zone_function_has_its_own_switch():
    """The list under "Phân khu chức năng" is built from FUNC_COLOR: a function added to the
    domain but not to the page would have no colour and no switch."""
    html = page_html({"tile_key": TILE, "style": "lm"}, {}, dark=False)
    colours = html.split("const FUNC_COLOR = {")[1].split("}")[0]
    assert all(f"{k}:" in colours for k in FUNCTIONS)
    assert 'id="zoneFns"' in html and "renderZoneFns();" in html


def test_downloaded_page_carries_no_key_at_all(repo):
    s = Settings(_env_file=None, vietmap_tile_key=TILE, vietmap_services_key=SERVICES)
    seed(repo)
    run_plan_for_document("qd5400.pdf", repo, good_llm())
    plan = map_payload("qd5400.pdf", repo.plan_store, repo.chunk_store)
    html = export_html(bootstrap.map_config(s), plan, dark=False)
    assert TILE not in html and SERVICES not in html
    assert '"export": true' in html and "Quốc lộ 1" in html
    assert export_name(plan) == "ban-do-5400-qd-ubnd.html"


# ---- card 2: extraction --------------------------------------------------------------------

def test_scale_figures_come_from_text_and_tables_not_the_llm():
    f = figures(CHUNKS)
    assert f["dan_so"]["nam"] == {"2025": 332709, "2030": 490800, "2050": 850000}
    assert f["dan_so"]["chunk_id"] == K4.id  # tourists' bracket not read as population
    assert f["tong_dien_tich"]["gia_tri"] == 28661.25 and f["tong_dien_tich"]["ocr"]
    rows = {r["ten"]: r for r in f["dat"]}
    assert rows["Khu đất dân dụng"]["gia_tri"] == [4763.53, 7699.77]
    assert rows["Đất cây xanh sử dụng công cộng"]["gia_tri"] == [393.96, 687.37]
    assert population([KV1]) is None


def test_extraction_keeps_true_quotes_and_drops_invented_ones():
    llm = good_llm()
    run = extract_plan(CHUNKS, {"ten": "QĐ 5400", "so_hieu": QD}, llm)
    assert run.batches == 1 and len(llm.prompts) == 1  # preamble and tables not sent
    assert all("Căn cứ Luật" not in p and "Cột: TT" not in p for p in llm.prompts)
    names = {f["ten"]: f for f in run.features}
    assert set(names) == {"Khu vực 1 - Lõi đô thị trung tâm", "Cảng Phan Thiết",
                          "Tuyến đường ven biển", "Quốc lộ 1"}
    assert run.dropped == 2  # invented quote + a passage id it was never shown
    road = names["Tuyến đường ven biển"]
    assert (road["trang_thai"], road["giai_doan"], road["nguon"]) == ("mo_moi", "2030", "van_ban")
    assert road["geometry"] is None and road["vi_tri"] == "Điều 1 > Khoản 5 > Mục 5.4"
    zone = names["Khu vực 1 - Lõi đô thị trung tâm"]
    assert zone["dia_danh"] == ["phường Phan Thiết", "phường Phú Thủy"]
    assert zone["trang_thai"] == "" and zone["chuc_nang"] == "do_thi"
    assert run.pham_vi == "06 phường, tỉnh Lâm Đồng"


def test_same_item_twice_is_one_item_with_the_earliest_phase():
    a = plan_item(ROADS, "duong", "Quốc lộ 1", "nâng cấp, mở rộng Quốc lộ 1", "2050", "nang_cap")
    b = plan_item(ROADS, "duong", "QUỐC LỘ 1", "nâng cấp, mở rộng Quốc lộ 1", "2030", "nang_cap",
                  dia_danh=["phường Hàm Thắng"])
    run = extract_plan([ROADS], {}, FakeLLM([PlanItemList(pham_vi="", items=[a, b])]))
    (only,) = run.features
    assert only["giai_doan"] == "2030" and only["dia_danh"] == ["phường Hàm Thắng"]
    assert feature_key("duong", "QUỐC LỘ 1.") == feature_key("duong", "Quốc lộ 1")


def test_run_once_per_file_version(repo):
    seed(repo)
    first = run_plan_for_document("qd5400.pdf", repo, good_llm(), counter=len)
    assert first["status"] == "done" and first["features"] == 4 and first["dropped"] == 2
    assert repo.plan_store.plan_run("qd5400.pdf")["sha256"] == "abc"
    again = run_plan_for_document("qd5400.pdf", repo, FakeLLM([]))
    assert again["status"] == "skipped"  # no LLM call
    repo.manifests["qd5400.pdf"] = {"sha256": "new"}
    redo = run_plan_for_document("qd5400.pdf", repo, good_llm())
    assert redo["status"] == "done"


def test_failed_call_keeps_no_hash(repo):
    seed(repo)
    llm = FakeLLM([RuntimeError("timeout")])
    result = run_plan_for_document("qd5400.pdf", repo, llm)
    assert result["failed_batches"] == 1
    assert repo.plan_store.plan_run("qd5400.pdf")["sha256"] is None


def test_only_planning_decisions_get_a_map_and_estimate_is_free(repo):
    seed(repo, loai="BỘ LUẬT")
    assert run_plan_for_document("qd5400.pdf", repo, None)["status"] == "not_plan"
    seed(repo)
    cost = run_plan_for_document("qd5400.pdf", repo, None, estimate_only=True, counter=len)
    assert cost["status"] == "estimate" and cost["batches"] == 1 and not cost.get("rough")
    assert estimate(CHUNKS, {}, counter=None)["rough"]

    def broken(text):
        raise OSError("tiktoken offline")

    assert estimate(CHUNKS, {}, counter=broken)["rough"]  # never breaks the page
    assert len(map_chunks(CHUNKS)) == 3


def test_rerun_keeps_positions_found_earlier(repo):
    seed(repo)
    run_plan_for_document("qd5400.pdf", repo, good_llm())
    key = feature_key("duong", "Quốc lộ 1")
    repo.plan_store.set_geometry("qd5400.pdf", key, {"type": "LineString",
                                                     "coordinates": [[1, 2], [3, 4]]}, "so_hoa")
    run_plan_for_document("qd5400.pdf", repo, good_llm(), force=True)
    row = next(f for f in repo.plan_store.plan_features("qd5400.pdf") if f["key"] == key)
    assert row["nguon"] == "so_hoa" and row["geometry"]["type"] == "LineString"


def test_mongo_plan_store_keeps_geometry_and_owns_its_collections():
    db = MagicMock()
    db.plan_features.find.return_value = [{"key": "duong:ql 1", "geometry": {"type": "Point"},
                                           "nguon": "geocode", "source": "a"}]
    db.plan_runs.find_one.return_value = {"_id": "a", "center": [108, 11]}
    store = MongoPlanStore(MagicMock(db=db))
    store.save_plan("a", {"sha256": "x"}, [{"key": "duong:ql 1", "nguon": "van_ban",
                                            "geometry": None},
                                           {"key": "dia_danh:x", "nguon": "van_ban",
                                            "geometry": None}])
    (rows,), _ = db.plan_features.insert_many.call_args
    assert rows[0]["nguon"] == "geocode" and rows[0]["geometry"] == {"type": "Point"}
    assert rows[1]["geometry"] is None and all(r["source"] == "a" for r in rows)
    (_, saved), _ = db.plan_runs.replace_one.call_args
    assert saved["center"] == [108, 11] and saved["sha256"] == "x"


def test_deleting_the_document_removes_its_map(repo):
    seed(repo)
    run_plan_for_document("qd5400.pdf", repo, good_llm())
    repo.ingest_writer.delete_document("qd5400.pdf")
    assert repo.plan_store.plan_run("qd5400.pdf") is None
    assert not repo.plan_store.plan_features("qd5400.pdf")


# ---- card 3: geocoding ---------------------------------------------------------------------

def vietmap(handler):
    return VietMapGeocoder(SERVICES, client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_vietmap_search_then_place():
    seen = []

    def handler(request):
        seen.append(request.url)
        if request.url.path.endswith("/search/v4"):
            return httpx.Response(200, json=[{"ref_id": "R1", "display": "Mũi Né"}])
        return httpx.Response(200, json={"lat": 10.95, "lng": 108.28, "display": "P. Mũi Né"})

    point = vietmap(handler).geocode("phường Mũi Né", focus=(10.9, 108.1))
    assert point == {"lat": 10.95, "lng": 108.28, "dia_chi": "P. Mũi Né", "ref_id": "R1"}
    assert seen[0].params["focus"] == "10.9,108.1" and seen[1].params["refid"] == "R1"
    assert all(u.params["apikey"] == SERVICES for u in seen)  # backend call only


@pytest.mark.parametrize("status", [401, 403, 423, 500])
def test_vietmap_refusals_become_geocode_errors_without_the_key(status):
    with pytest.raises(GeocodeError) as err:
        vietmap(lambda r: httpx.Response(status, text="nope")).geocode("x")
    assert SERVICES not in str(err.value) and str(status) in str(err.value)


def test_vietmap_empty_or_broken_answers_are_not_found():
    assert vietmap(lambda r: httpx.Response(200, json=[])).geocode("x") is None
    assert vietmap(lambda r: httpx.Response(200, json=[{"display": "no ref"}])).geocode("x") is None

    def no_coords(request):
        if request.url.path.endswith("/search/v4"):
            return httpx.Response(200, json=[{"ref_id": "R"}])
        return httpx.Response(200, json={"display": "?"})

    assert vietmap(no_coords).geocode("x") is None

    def down(request):
        raise httpx.ConnectError(f"cannot reach {request.url}")

    with pytest.raises(GeocodeError) as err:
        vietmap(down).geocode("x")
    assert SERVICES not in str(err.value)


class FakeGeocoder:
    def __init__(self, places, error=None):
        self.places, self.error, self.calls = places, error, []

    def geocode(self, text, focus=None, accept=None):
        self.calls.append((text, focus))
        if self.error:
            raise GeocodeError(self.error)
        point = self.places.get(text)
        return point if point and (accept is None or accept(point["dia_chi"])) else None


SCOPE = "06 phường liền kề (Tiến Thành, Bình Thuận, Phan Thiết và Mũi Né), tỉnh Lâm Đồng"


@pytest.mark.parametrize("name, specific", [
    ("sông Cà Ty", True), ("Quốc lộ 1", True), ("ĐT.719B", True), ("Mũi Né", True),
    ("đường Nguyễn Tất Thành", True), ("quy hoạch chi tiết", False), ("trục Bắc - Nam", False),
    ("Khu vực 2 - Cực công cộng phía Bắc", False), ("khu đô thị TOD", False),
    ("các phường", False), (SCOPE, False)])
def test_only_real_names_are_searched(name, specific):
    assert is_specific(name) is specific


def test_own_name_first_then_the_one_or_two_wards_it_names():
    units = admin_units(SCOPE, [])
    assert units["binh thuan"] == "phường Bình Thuận"  # not the former province

    def q(loai, ten, *dia_danh):
        return queries({"loai": loai, "ten": ten, "dia_danh": list(dia_danh)}, units)

    assert q("phan_khu", "Khu vực 5 - Cực nghỉ dưỡng phía Bắc", "Mũi Né") == ["phường Mũi Né"]
    assert q("duong", "trục đường Nguyễn Tất Thành", "Phan Thiết") == [
        "đường Nguyễn Tất Thành", "phường Phan Thiết"]
    assert q("duong", "Quốc lộ 1", SCOPE) == ["Quốc lộ 1"]
    assert q("phan_khu", "khu đô thị mới", SCOPE) == []  # everywhere = no single position
    assert q("dia_danh", "Phan Thiết", "phường Phan Thiết") == ["phường Phan Thiết"]


@pytest.mark.parametrize("name, found, same", [
    ("phường Bình Thuận", "P. Bình Thuận, Lâm Đồng", True),
    ("phường Bình Thuận", "Cafe Biển, Phan Thiết, Tỉnh Bình Thuận", False),
    ("ĐT.719B", "Đường ĐT 719B, Tiến Thành", True), ("Quốc lộ 1", "Quốc lộ 14", False),
    ("đường Trần Phú", "12 Trần Phú, Phan Thiết", True),
    ("đường Trần Phú", "Trường THCS Trần Phú", False), ("sông Cà Ty", "Sông Cái", False)])
def test_a_hit_must_carry_the_searched_name(name, found, same):
    assert same_place(name, found) is same


def test_vietmap_skips_hits_that_do_not_fit():
    def handler(request):
        if request.url.path.endswith("/search/v4"):
            return httpx.Response(200, json=[{"ref_id": "A", "display": "Quán Mũi Né, Hà Nội"},
                                             {"ref_id": "B", "display": "Phường Mũi Né"}])
        assert request.url.params["refid"] == "B"
        return httpx.Response(200, json={"lat": 10.95, "lng": 108.28})

    coder = vietmap(handler)
    assert coder.geocode("x", accept=lambda s: "Phường Mũi Né" in s)["ref_id"] == "B"
    assert coder.geocode("x", accept=lambda s: False) is None  # no Place call paid for


def test_geocoding_places_items_and_caches_every_query(repo):
    seed(repo)
    run_plan_for_document("qd5400.pdf", repo, good_llm())
    tail = ", tỉnh Lâm Đồng"
    coder = FakeGeocoder({
        f"phường Phan Thiết{tail}": {"lat": 10.93, "lng": 108.1, "dia_chi": "Phường Phan Thiết"},
        f"Quốc lộ 1{tail}": {"lat": 21.0, "lng": 105.8, "dia_chi": "Quốc lộ 1, Hà Nội"},
        f"Cảng Phan Thiết{tail}": {"lat": 10.92, "lng": 108.11, "dia_chi": "Cảng Phan Thiết"},
    })
    result = geocode_plan("qd5400.pdf", repo.plan_store, coder, repo.geocode_cache)
    assert (result["found"], result["missing"]) == (2, 2) and "loi" not in result
    assert ("Cảng Phan Thiết" + tail, (10.93, 108.1)) in coder.calls  # around the area
    assert not any("ven biển" in q for q, _ in coder.calls)  # a description, not a name
    rows = {f["ten"]: f for f in repo.plan_store.plan_features("qd5400.pdf")}
    zone = rows["Khu vực 1 - Lõi đô thị trung tâm"]
    assert zone["nguon"] == "geocode" and zone["geometry"]["coordinates"] == [108.1, 10.93]
    assert zone["tra_theo"] == "phường Phan Thiết"
    assert rows["Cảng Phan Thiết"]["geometry"]["coordinates"] == [108.11, 10.92]
    far = rows["Quốc lộ 1"]  # right name, a thousand km away
    assert far["nguon"] == "van_ban" and far["geometry"] is None
    assert repo.plan_store.plan_run("qd5400.pdf")["center"] == [108.1, 10.93]

    calls = len(coder.calls)
    again = geocode_plan("qd5400.pdf", repo.plan_store, coder, repo.geocode_cache)
    assert len(coder.calls) == calls and again["calls"] == 0  # all from the cache, misses too
    assert again["found"] == 2


def test_unknown_area_places_nothing_and_says_why(repo):
    seed(repo)
    run_plan_for_document("qd5400.pdf", repo, good_llm())
    result = geocode_plan("qd5400.pdf", repo.plan_store, FakeGeocoder({}), repo.geocode_cache)
    assert "phường/xã" in result["loi"] and result["found"] == 0


def test_items_on_one_ward_are_fanned_out_only_for_display():
    item = {"nguon": "geocode", "geometry": {"type": "Point", "coordinates": [108.1, 10.93]}}
    drawn = spread([item, item, {**item, "nguon": "so_hoa"}])
    points = [tuple(f["geometry"]["coordinates"]) for f in drawn]
    assert points[0] == points[2] == (108.1, 10.93) != points[1]
    assert abs(points[1][0] - 108.1) < 0.01 and item["geometry"]["coordinates"] == [108.1, 10.93]


def test_refused_key_stops_geocoding_without_breaking(repo):
    seed(repo)
    run_plan_for_document("qd5400.pdf", repo, good_llm())
    coder = FakeGeocoder({}, error="VietMap từ chối key tra cứu (401)")
    result = geocode_plan("qd5400.pdf", repo.plan_store, coder, repo.geocode_cache)
    assert "401" in result["loi"] and result["found"] == 0
    plan = map_payload("qd5400.pdf", repo.plan_store, repo.chunk_store)
    assert "401" in plan["meta"]["loi_vi_tri"]  # the page says why the map is empty
    assert not repo.geo_cache  # errors are not cached: fixing the key fixes the next run


def test_digitised_boundaries_are_never_replaced_by_a_guess(repo):
    seed(repo)
    run_plan_for_document("qd5400.pdf", repo, good_llm())
    key = feature_key("duong", "Quốc lộ 1")
    line = {"type": "LineString", "coordinates": [[108, 11], [108.1, 11]]}
    repo.plan_store.set_geometry("qd5400.pdf", key, line, "so_hoa")
    coder = FakeGeocoder({"phường Phan Thiết, tỉnh Lâm Đồng": {
        "lat": 10.93, "lng": 108.1, "dia_chi": "Phường Phan Thiết"}})
    geocode_plan("qd5400.pdf", repo.plan_store, coder, None)
    row = next(f for f in repo.plan_store.plan_features("qd5400.pdf") if f["key"] == key)
    assert row["geometry"] == line and all("Quốc lộ" not in q for q, _ in coder.calls)
    assert cache_key("Phường  MŨI NÉ", (10.951, 108.2)) == "phuong mui ne|10.95,108.20"


def test_geojson_is_matched_by_name_and_saved_only_when_confirmed(repo):
    seed(repo)
    run_plan_for_document("qd5400.pdf", repo, good_llm())
    poly = {"type": "Polygon", "coordinates": [[[108, 10.9], [108.1, 10.9], [108.1, 11],
                                                [108, 10.9]]]}
    raw = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"ten": "KHU VỰC 1 - LÕI ĐÔ THỊ TRUNG TÂM"},
         "geometry": poly},
        {"type": "Feature", "properties": {"name": "Khu lạ"}, "geometry": poly},
        {"type": "Feature", "properties": {"ten": "Không hình"}, "geometry": None},
    ]}
    geo = read_geojson(raw)
    assert len(geo) == 2
    rows = match_geojson(repo.plan_store.plan_features("qd5400.pdf"), geo)
    assert rows[0]["key"] == feature_key("phan_khu", "Khu vực 1 - Lõi đô thị trung tâm")
    assert rows[1]["key"] is None
    # the reviewer unticks the first pair: nothing saved
    assert apply_matches("qd5400.pdf", repo.plan_store, geo, [{**rows[0], "ok": False}]) == 0
    assert apply_matches("qd5400.pdf", repo.plan_store, geo,
                         [{**rows[0], "ok": True}, {**rows[1], "ok": True}]) == 1
    zone = next(f for f in repo.plan_store.plan_features("qd5400.pdf") if f["loai"] == "phan_khu")
    assert zone["nguon"] == "so_hoa" and zone["geometry"] == poly
    with pytest.raises(ValueError):
        read_geojson({"type": "Topology"})
    with pytest.raises(ValueError):
        read_geojson({"type": "FeatureCollection", "features": []})


# ---- card 4: map payload -------------------------------------------------------------------

def test_payload_draws_placed_items_and_lists_the_rest(repo):
    assert map_payload("qd5400.pdf", repo.plan_store, repo.chunk_store) is None
    seed(repo)
    run_plan_for_document("qd5400.pdf", repo, good_llm())
    key = feature_key("duong", "Tuyến đường ven biển")
    repo.plan_store.set_geometry("qd5400.pdf", key, {"type": "Point", "coordinates": [108, 11]},
                                 "geocode", {"tra_theo": "đường ven biển"})
    plan = map_payload("qd5400.pdf", repo.plan_store, repo.chunk_store)
    (drawn,) = plan["geo"]["features"]
    assert drawn["properties"]["nguon"] == "geocode" and drawn["properties"]["chunk_id"] == ROADS.id
    assert {r["ten"] for r in plan["danh_sach"]} == {"Khu vực 1 - Lõi đô thị trung tâm",
                                                     "Cảng Phan Thiết", "Quốc lộ 1"}
    assert ROADS.id in plan["can_cu"] and K4.id in plan["can_cu"]
    assert "ven biển quy mô 4-6 làn" in plan["can_cu"][ROADS.id]["text"]
    assert plan["meta"]["center"] == [108, 11]
    assert plan["counts"] == {"tong": 4, "so_hoa": 0, "geocode": 1, "chua_ve": 3}
    assert plan["so_lieu"]["dan_so"]["nam"]["2050"] == 850000


def test_milestones_put_population_and_items_on_their_phase():
    feats = [{"loai": "duong", "ten": "Tuyến ven biển", "giai_doan": "2030"},
             {"loai": "dia_danh", "ten": "phường Mũi Né", "giai_doan": "hien_trang"}]
    moc = milestones(feats, figures(CHUNKS))
    assert moc["hien_trang"] == ["Dân số 2025: khoảng 332.709 người (Điều 1 > Khoản 4)"]
    assert moc["2030"][1] == "Tuyến đường: Tuyến ven biển"
    assert moc["2050"] == ["Dân số 2050: khoảng 850.000 người (Điều 1 > Khoản 4)"]
