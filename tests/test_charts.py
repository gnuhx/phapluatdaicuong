"""Heatmap + land-use charts: table parsing, impact extraction checks, matrix, chat payload.

No OpenAI, no MongoDB: the LLM is a fake that returns fixed ImpactLists.
"""

import pytest

from src.application.documents.charts import ChartService, build_matrix, cell_value
from src.application.ingestion.impacts import estimate, extract_impacts, run_for_document
from src.domain.impacts import (
    PLANNING_ITEMS,
    ImpactItem,
    ImpactList,
    batches,
    columns_for,
    quote_found,
)
from src.domain.legal.land_use import clean_name, find_tables, key_figures, parse_number, vn
from src.domain.models import Chunk

QD = "5400/QĐ-UBND"
HEADER = ("Cột: TT | Loại đất | Quy hoạch 2030 - Diện tích (ha) | Quy hoạch 2030 - Tỷ lệ (5%) | "
          "Quy hoạch 2030 - Bình quần (m2/người) | Quy hoạch 2050 - Điện tích (ha) | "
          "Quy hoạch 2050 - Tỷ lệ (%) | Quy hoạch 2050 - Bình quần (m2/người)")


def table_chunk(n, rows, unsure=None):
    text = "\n".join(["[QĐ 5400 > Phụ lục 02 (trang 26)]", HEADER, *rows])
    return Chunk(f"{QD}::PL02::T{n}", text, {
        "kind": "table", "phu_luc": "02", "tieu_de": "Phụ lục 02: BẢNG CÂN BẰNG", "ocr": True,
        "source": "qd5400.pdf", "so_hieu": QD, "path": ["Phụ lục 02", "Bảng trang 26"],
        "so_lieu_can_kiem": unsure or []})


PL02 = [
    table_chunk(1, [" | Tông diện tích quy hoạch | 28.661,25 | 100,00 |  | 28.661,25 | 100,00 | ",
                    "I | Khu đắt dân dụng | 4.763,53 | 16,62 | 97,06 | 7.699,77 | 26,86 | 90,59",
                    "1 | Đât nhóm nhà ở | 2.266,44 | 7,91 | 46,18 | 3.460,39 | 12,07 | 40,71",
                    " | Đát nhóm nhà ở hiện trạng | 1.160,12 | 5,10 |  | 1.460,12 | 5,10 | ",
                    "(Số đọc từ bản scan, cần đối chiếu bản gốc: Đât nhóm nhà ở: 7,91)"],
                ["Đât nhóm nhà ở: 7,91 (chỉ 1 lần đọc được)"]),
    table_chunk(2, ["Nhóm: I Khu đắt dân dụng",
                    "6 | Đất cây xanh sử dụng công cộng | 393,96 | 1,37 | 8,03 | 687,37 | 2,40 | 8,09",  # noqa: E501
                    "II | Khu đất ngoài dân dụng | 11.035,26 | 38,50 | 224,84 | 15.705,52 | 54,80 | ",  # noqa: E501
                    "4 | Đất dịch vụ, du lịch | 2.623,43 | 9,15 |  | 2.807,76 | 9,80 | ",
                    "9 | Chưa sử dụng | 166,53 | 0,58 |  |  |  | "]),
]


# ---- land use (no LLM) -------------------------------------------------------------------

def test_vietnamese_numbers_and_ocr_names():
    assert parse_number("28.661,25") == 28661.25
    assert parse_number("0,58") == 0.58 and parse_number("100") == 100
    assert parse_number("") is None and parse_number("Đạt") is None
    assert clean_name("Khu đắt  dân dụng") == "Khu đất dân dụng"
    assert clean_name("Tông diện tích") == "Tổng diện tích"
    assert vn(4763.53) == "4.763,53"


def test_two_year_table_is_read_back_from_chunks():
    (t,) = find_tables(PL02)
    assert t.years == ["2030", "2050"] and t.phu_luc == "02" and t.ocr
    by_name = {r.name: r for r in t.rows}
    assert by_name["Tổng diện tích quy hoạch"].level == "total"
    green = by_name["Đất cây xanh sử dụng công cộng"]
    assert green.area == [393.96, 687.37] and green.per_person == [8.03, 8.09]
    assert green.group == "Khu đất dân dụng"
    # The group follows the rows, not the (stale) "Nhóm:" line of the chunk.
    assert by_name["Đất dịch vụ, du lịch"].group == "Khu đất ngoài dân dụng"
    assert by_name["Đất nhóm nhà ở hiện trạng"].level == "sub"
    assert by_name["Chưa sử dụng"].area == [166.53, None]
    assert by_name["Đất nhóm nhà ở"].unsure == ["7,91 (chỉ 1 lần đọc được)"]
    assert t.chunk_ids == [f"{QD}::PL02::T1", f"{QD}::PL02::T2"]


def test_key_figures_match_the_card():
    figs = {f["label"]: (f["before"], f["after"], f["unit"]) for f in key_figures(
        find_tables(PL02)[0])}
    assert figs["Tổng diện tích quy hoạch"] == (28661.25, 28661.25, "ha")
    assert figs["Khu đất dân dụng"] == (16.62, 26.86, "%")
    assert figs["Đất cây xanh sử dụng công cộng / người"] == (8.03, 8.09, "m²")


def test_tables_without_two_years_are_ignored():
    other = Chunk("x::T1", "[x]\nCột: Cấp bậc | Ăn trưa | Đi lại\nJunior | 880.000 | 500.000",
                  {"kind": "table", "tieu_de": "Phụ cấp"})
    assert find_tables([other]) == []


# ---- impact extraction ------------------------------------------------------------------

GROUPS = ["Cư dân hiện hữu", "Hộ nông nghiệp", "Doanh nghiệp du lịch"]


def dieu(n, text, chapter=None, kind="dieu"):
    path = ([chapter] if chapter else []) + [f"Điều {n}"]
    return Chunk(f"{QD}::D{n}", text, {"kind": kind, "path": path, "source": "qd5400.pdf",
                                       "so_hieu": QD})


CHUNKS = [
    Chunk(f"{QD}::MD", "Căn cứ Luật Quy hoạch đô thị", {"kind": "mo_dau", "path": ["Mở đầu"],
                                                         "source": "qd5400.pdf"}),
    dieu(1, "Điều 1. Đất sản xuất nông nghiệp giảm từ 11.182,80 ha xuống 2.878,88 ha."),
    dieu(2, "Điều 2. Phát triển các khu du lịch, dịch vụ ven biển Mũi Né."),
]


class FakeLLM:
    """with_structured_output(ImpactList).batch(prompts) -> one scripted result per prompt."""

    def __init__(self, results):
        self.results, self.prompts = results, []

    def with_structured_output(self, schema):
        assert schema is ImpactList
        return self

    def batch(self, prompts, config=None, return_exceptions=False):
        self.prompts += prompts
        return self.results[:len(prompts)]


def item(chunk_id, groups, hang_muc, tac_dong="bat_loi", nguon="van_ban", trich="",
         giai_thich="Giải thích"):
    return ImpactItem(chunk_id=chunk_id, doi_tuong=groups, hang_muc=hang_muc,
                      tac_dong=tac_dong, nguon=nguon, trich=trich, giai_thich=giai_thich)


def test_quote_must_be_in_the_passage():
    text = "Điều 1. Đất sản xuất nông nghiệp giảm từ 11.182,80 ha."
    assert quote_found("đất sản xuất NÔNG nghiệp giảm", text)
    assert not quote_found("đất nông nghiệp tăng mạnh", text)
    assert not quote_found("Điều 1", text)  # too short to prove anything


def test_columns_come_from_chapters_or_planning_items():
    law = [dieu(1, "a", "Chương I"), dieu(2, "b", "Chương II"), dieu(3, "c", "Chương I")]
    cols = columns_for(law)
    assert cols.by_chapter and cols.labels == ["Chương I", "Chương II"]
    assert columns_for(CHUNKS[1:]).labels == PLANNING_ITEMS


def test_batches_follow_dieu_and_size():
    parts = [Chunk(f"x::D1::K{i}", "x" * 3000, {"path": ["Điều 1", f"Khoản {i}"]})
             for i in range(3)] + [Chunk("x::D2", "y", {"path": ["Điều 2"]})]
    assert [len(b) for b in batches(parts, limit=7000)] == [2, 1, 1]


def test_extraction_checks_ids_groups_quotes_and_columns():
    llm = FakeLLM([
        ImpactList(items=[
            item(f"{QD}::D1", ["Hộ nông nghiệp", "cư dân hiện hữu"], "Nông, lâm nghiệp",
                 trich="Đất sản xuất nông nghiệp giảm từ 11.182,80 ha"),
            item(f"{QD}::D1", ["Ngư dân"], "Nông, lâm nghiệp", nguon="nhan_dinh"),
            item(f"{QD}::D9", ["Hộ nông nghiệp"], "Nông, lâm nghiệp"),  # id it never saw
            item(f"{QD}::D1", ["Hộ nông nghiệp"], "Vũ trụ"),  # column not in the list
        ]),
        ImpactList(items=[
            item(f"{QD}::D2", ["Doanh nghiệp du lịch"], "Du lịch, dịch vụ", tac_dong="co_loi",
                 trich="Doanh nghiệp được miễn thuế 10 năm"),  # invented quote
        ]),
    ])
    run = extract_impacts(CHUNKS, {"ten": "QĐ 5400", "so_hieu": QD}, GROUPS, llm)

    assert run.batches == 2 and len(llm.prompts) == 2  # preamble skipped
    assert "Mở đầu" not in llm.prompts[0] and "Ngư dân" not in llm.prompts[0].split("\n")[2]
    assert run.dropped == 2 and run.downgraded == 1 and run.unknown_groups == ["Ngư dân"]
    rows = {(r["doi_tuong"], r["hang_muc"]): r for r in run.records}
    assert set(rows) == {("Hộ nông nghiệp", "Nông, lâm nghiệp"),
                         ("Cư dân hiện hữu", "Nông, lâm nghiệp"),
                         ("Doanh nghiệp du lịch", "Du lịch, dịch vụ")}
    assert rows[("Hộ nông nghiệp", "Nông, lâm nghiệp")]["nguon"] == "van_ban"
    invented = rows[("Doanh nghiệp du lịch", "Du lịch, dịch vụ")]
    assert invented["nguon"] == "nhan_dinh" and invented["trich"] == ""


def test_chapter_column_is_set_by_code_not_by_the_model():
    law = [dieu(12, "Điều 12. Người từ đủ 16 tuổi trở lên phải chịu trách nhiệm hình sự",
                "Chương III")]
    llm = FakeLLM([ImpactList(items=[item(law[0].id, ["Hộ nông nghiệp"], "Chương X",
                                          trich="Người từ đủ 16 tuổi trở lên")])])
    run = extract_impacts(law, {}, GROUPS, llm)
    assert run.columns == ["Chương III"] and run.records[0]["hang_muc"] == "Chương III"


def test_failed_call_is_counted_and_hash_not_saved(repo):
    llm = FakeLLM([RuntimeError("timeout"), ImpactList(items=[]), ImpactList(items=[])])
    seed(repo)
    result = run_for_document("qd5400.pdf", repo, llm, counter=len)
    assert result["failed_batches"] == 1
    assert repo.impact_store.impact_run("qd5400.pdf")["sha256"] is None  # next run retries


def seed(repo):
    for c in CHUNKS + PL02:
        repo.chunks[c.id] = c
    repo.doc_rows["qd5400.pdf"] = {"so_hieu": QD, "ten": "QĐ 5400", "loai_van_ban": "QUYẾT ĐỊNH"}
    repo.manifests["qd5400.pdf"] = {"sha256": "abc"}
    repo.taxonomy["QUYẾT ĐỊNH"] = GROUPS


def test_run_once_per_file_version_and_unknown_groups_queued(repo):
    seed(repo)
    llm = FakeLLM([ImpactList(items=[item(f"{QD}::D1", ["Ngư dân", "Hộ nông nghiệp"],
                                          "Nông, lâm nghiệp", nguon="nhan_dinh")])] * 4)
    first = run_for_document("qd5400.pdf", repo, llm, counter=len)
    assert first["status"] == "done" and first["records"] == 1
    assert repo.pending == [("QUYẾT ĐỊNH", "Ngư dân", "qd5400.pdf")]
    calls = len(llm.prompts)
    assert run_for_document("qd5400.pdf", repo, llm, counter=len)["status"] == "skipped"
    assert len(llm.prompts) == calls  # unchanged file: no LLM call
    assert run_for_document("qd5400.pdf", repo, llm, force=True, counter=len)["status"] == "done"


def test_estimate_costs_nothing_and_needs_approved_groups(repo):
    seed(repo)
    cost = run_for_document("qd5400.pdf", repo, None, estimate_only=True, counter=len)
    assert cost["status"] == "estimate" and cost["batches"] == 3 and cost["input_tokens"] > 0
    assert estimate(CHUNKS, {}, GROUPS, len)["chunks"] == 2
    repo.taxonomy.clear()
    with pytest.raises(ValueError, match="điểm duyệt ③"):
        run_for_document("qd5400.pdf", repo, None, estimate_only=True, counter=len)


# ---- matrix + chat payload ---------------------------------------------------------------

def record(group, col, tac_dong, nguon="van_ban", chunk_id=f"{QD}::D1"):
    return {"chunk_id": chunk_id, "vi_tri": "Điều 1", "doi_tuong": group, "hang_muc": col,
            "tac_dong": tac_dong, "nguon": nguon, "trich": "x", "giai_thich": "y"}


RUN = {"source": "qd5400.pdf", "so_hieu": QD, "ten": "QĐ 5400",
       "groups": GROUPS, "columns": ["Nông, lâm nghiệp", "Du lịch, dịch vụ"]}


def test_cell_values():
    assert cell_value([]) == "n"
    assert cell_value([{"tac_dong": "co_loi"}]) == "g"
    assert cell_value([{"tac_dong": "bat_loi"}, {"tac_dong": "bat_loi"}]) == "r"
    assert cell_value([{"tac_dong": "co_loi"}, {"tac_dong": "bat_loi"}]) == "a"


def test_matrix_marks_source_and_cited_cells():
    records = [record("Hộ nông nghiệp", "Nông, lâm nghiệp", "bat_loi"),
               record("Hộ nông nghiệp", "Nông, lâm nghiệp", "co_loi", "nhan_dinh"),
               record("Doanh nghiệp du lịch", "Du lịch, dịch vụ", "co_loi", "nhan_dinh",
                      f"{QD}::D2")]
    m = build_matrix(RUN, records, hits={f"{QD}::D2"})
    assert m["rows"] == ["Hộ nông nghiệp", "Doanh nghiệp du lịch"]  # empty row dropped
    farm, tourism = m["cells"]
    assert farm[0]["v"] == "a" and farm[0]["nguon"] == "van_ban" and not farm[0]["hit"]
    assert farm[0]["items"][0]["nguon"] == "van_ban"  # quoted evidence first
    assert tourism[1] | {"items": []} == {"v": "g", "nguon": "nhan_dinh", "hit": True,
                                          "items": []}
    assert farm[1] == {"v": "n", "nguon": "", "hit": False, "items": []}
    assert m["highlight"]


def test_answer_charts_look_up_impacts_and_cited_tables(repo):
    seed(repo)
    repo.impact_store.save_impacts("qd5400.pdf", RUN, [record("Hộ nông nghiệp", "Nông, lâm nghiệp",
                                                 "bat_loi")])
    service = ChartService(repo.impact_store, repo.chunk_store)
    out = service.for_answer([f"{QD}::D1", f"{QD}::PL02::T2"])
    (m,) = out["impacts"]
    assert m["cells"][0][0]["hit"] and m["so_hieu"] == QD
    (t,) = out["tables"]
    assert t["years"] == ["2030", "2050"] and t["source"] == "qd5400.pdf"
    assert service.for_answer(["khong-co"]) == {}
    assert service.for_answer([]) == {}


def test_matrix_and_figures_render(monkeypatch):
    from app import charts

    m = build_matrix(RUN, [record("Hộ nông nghiệp", "Nông, lâm nghiệp", "bat_loi"),
                           record("Cư dân hiện hữu", "Du lịch, dịch vụ", "ca_hai",
                                  "nhan_dinh")], hits={f"{QD}::D1"})
    fig = charts.impact_figure(m)
    heat = fig.data[0]
    assert m["rows"] == ["Cư dân hiện hữu", "Hộ nông nghiệp"]  # taxonomy order
    assert [list(r) for r in heat.text] == [["–", "↕"], ["↓", "–"]]
    # Cited cells keep their colour (a=3, r=2); the rest is dimmed (+4).
    assert [list(r) for r in heat.z] == [[4, 3], [2, 4]]
    dashes = sorted(s.line.dash for s in fig.layout.shapes)
    assert dashes == ["dot", "solid"]
    assert fig.layout.paper_bgcolor is None  # theme decides the background

    bars = charts.land_use_figure(find_tables(PL02)[0].to_dict(), None)
    assert [b.name for b in bars.data] == ["2030", "2050"]
    assert list(bars.data[0].y) == ["Khu đất dân dụng", "Khu đất ngoài dân dụng"]
