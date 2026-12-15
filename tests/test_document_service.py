"""DocumentService on an in-memory repository (no OpenAI, no MongoDB)."""

import json

import pytest

from src.application.documents.document_service import DocumentError, DocumentService, parse_path
from src.domain.models import Chunk, SearchHit
from src.infrastructure.tools.langchain_tools import make_tools
from tests.conftest import FakeEmbedder, FakeStores

BLHS, QD = "100/2015/QH13", "5400/QĐ-UBND"


def chunk(cid, path, text, **meta):
    so_hieu, _, _ = cid.partition("::")
    source = meta.pop("source", {BLHS: "blhs.pdf", QD: "qd5400.pdf"}.get(so_hieu, so_hieu))
    return Chunk(cid, f"[breadcrumb]\n{text}", {
        "so_hieu": so_hieu if "/" in so_hieu else None, "source": source, "path": path,
        "ten": meta.pop("ten", "Văn bản"), "tieu_de": path[-1], **meta})


@pytest.fixture
def service():
    repo = FakeStores()
    for c in [
        chunk(f"{BLHS}::D9", ["Chương III", "Điều 9"], "Điều 9. Phân loại tội phạm\n...",
              sua_doi=["Điều này được sửa đổi bởi Luật số 12/2017/QH14"]),
        chunk(f"{BLHS}::D12::K1", ["Chương V", "Điều 12", "Khoản 1"],
              "Điều 12. Tuổi chịu trách nhiệm hình sự\n1. Người từ đủ 16 tuổi trở lên ..."),
        chunk(f"{BLHS}::D12::K2", ["Chương V", "Điều 12", "Khoản 2"],
              "Điều 12. Tuổi chịu trách nhiệm hình sự\n2. Người từ đủ 14 tuổi ... quy định "
              "tại một trong các điều 123, 134, 141 ... theo Điều 9 của Bộ luật này; "
              "theo khoản 2 Điều 1 của Luật số 12/2017/QH14"),
        chunk(f"{BLHS}::D51::K1::a-d", ["Điều 51", "Khoản 1", "Điểm a-d"], "a) ... d) ..."),
        chunk(f"{QD}::PL02::T4", ["Phụ lục 02", "Bảng trang 30"], "Đất cây xanh | 687,37",
              ocr=True, so_lieu_can_kiem=["1.160,12 / 1.460,42"]),
        chunk("company_faq.txt::C001", ["Đoạn 1"], "Giờ làm việc 8:30-17:30",
              source="company_faq.txt"),
    ]:
        repo.chunks[c.id] = c
    repo.doc_rows = {
        "blhs.pdf": {"so_hieu": BLHS, "ten": "BỘ LUẬT HÌNH SỰ 2015", "loai_van_ban": "BỘ LUẬT",
                     "linh_vuc": "hình sự", "so_chunk": 4},
        "qd5400.pdf": {"so_hieu": QD, "ten": "Phê duyệt Quy hoạch chung đô thị 06 phường "
                       "liền kề (Tiến Thành, ... và Mũi Né)", "loai_van_ban": "QUYẾT ĐỊNH",
                       "linh_vuc": "quy hoạch"},
        "employee_handbook.pdf": {"so_hieu": None, "ten": "SỔ TAY NHÂN VIÊN – CÔNG TY ABC",
                                  "loai_van_ban": "KHÁC"},
        "company_faq.txt": {"so_hieu": None, "ten": "Câu hỏi thường gặp", "loai_van_ban": "KHÁC"},
    }
    return DocumentService(repo.chunk_store, repo.catalog, FakeEmbedder())


@pytest.mark.parametrize("name,expected", [
    ("bo luat hinh su", BLHS), ("BLHS 100/2015/QH13", BLHS), ("quy hoach mui ne", QD),
    ("so tay nhan vien", "employee_handbook.pdf"), ("file company_faq.txt", "company_faq.txt"),
    ("5400/QĐ-UBND", QD)])
def test_fuzzy_document_names(service, name, expected):
    assert service.resolve(name)["van_ban"] == expected


def test_unknown_document_lists_what_exists(service):
    with pytest.raises(DocumentError, match="Kho đang có"):
        service.resolve("nghi dinh xu phat giao thong")


def test_list_documents_uses_so_hieu_or_file(service):
    ids = [d["van_ban"] for d in service.list_documents()]
    assert ids == [BLHS, "company_faq.txt", "employee_handbook.pdf", QD]


def test_search_filters_by_resolved_document(service):
    hits = service.search_documents("giờ làm việc", so_hieu="cau hoi thuong gap")
    assert [h["id"] for h in hits] == ["company_faq.txt::C001"]
    assert hits[0]["score"] == 0.9 and not hits[0]["trich"].startswith("[")


def test_search_marks_scanned_numbers(service):
    hit = service.search_documents("cây xanh", so_hieu="quy hoach mui ne")[0]
    assert "1.460,42" in hit["canh_bao"]


@pytest.mark.parametrize("text,labels,point", [
    ("Điều 12 khoản 2", ["Điều 12", "Khoản 2"], None),
    ("dieu 51 khoan 1 diem c", ["Điều 51", "Khoản 1"], "c"),
    ("Phụ lục 2", ["Phụ lục 02"], None),
    ("Phụ lục 02 > Bảng trang 30", ["Phụ lục 02", "Bảng trang 30"], None),
    ("Điều 1 khoản 5 mục 5.1.3", ["Điều 1", "Khoản 5", "Mục 5.1", "Mục 5.1.3"], None)])
def test_parse_path(text, labels, point):
    assert parse_path(text) == (labels, point)


def test_get_section_whole_article_and_amendment(service):
    whole = service.get_section("bo luat hinh su", "Điều 12")
    assert [c["id"] for c in whole["chunks"]] == [f"{BLHS}::D12::K1", f"{BLHS}::D12::K2"]
    assert service.get_section(BLHS, "điều 9")["chunks"][0]["sua_doi"]


def test_get_section_point_inside_a_range(service):
    found = service.get_section(BLHS, "Điều 51 khoản 1 điểm c")
    assert found["chunks"][0]["id"] == f"{BLHS}::D51::K1::a-d" and not found["ghi_chu"]


def test_get_section_falls_back_to_parent(service):
    found = service.get_section(BLHS, "Điều 9 khoản 3")
    assert found["vi_tri"] == "Điều 9" and "Khoản 3" in found["ghi_chu"]


def test_get_section_missing(service):
    with pytest.raises(DocumentError, match="Không có"):
        service.get_section(BLHS, "Điều 300")


def test_get_related_skips_self_and_other_laws(service):
    related = service.get_related(BLHS, "Điều 12 khoản 2")
    assert [r["id"] for r in related["dan_chieu"]] == [f"{BLHS}::D9"]  # not Điều 1 of Luật 12


def test_tools_return_json_and_errors_as_text(service):
    tools = {t.name: t for t in make_tools(service)}
    assert set(tools) == {"list_documents", "search_documents", "get_section", "get_related"}
    assert all(len(t.description) > 200 for t in tools.values())  # the model reads these
    ok = json.loads(tools["get_section"].invoke({"so_hieu": "blhs", "path": "Điều 9"}))
    assert ok["chunks"][0]["id"] == f"{BLHS}::D9"
    err = json.loads(tools["get_section"].invoke({"so_hieu": BLHS, "path": "Điều 300"}))
    assert "Không có" in err["loi"]


def test_tool_survives_database_errors(service):
    def boom(*a, **k):
        raise TimeoutError("db down")
    service.chunks.search = boom
    tools = {t.name: t for t in make_tools(service)}
    assert "Lỗi hệ thống" in json.loads(tools["search_documents"].invoke({"query": "x"}))["loi"]


def test_named_document_ignores_guessed_type_filters(service):
    # the model often guesses "LUẬT" for a "BỘ LUẬT" or the wrong field: must still find it
    hits = service.search_documents("giờ làm", so_hieu="company_faq.txt",
                                    loai_van_ban="LUẬT", linh_vuc="lao động")
    assert [h["id"] for h in hits] == ["company_faq.txt::C001"]


def test_wrong_type_filter_falls_back_to_unfiltered(service):
    hits = service.search_documents("giờ làm", loai_van_ban="NGHỊ ĐỊNH")
    assert hits  # nothing matches the filter, so it searches everything


def test_guessed_field_never_hides_a_better_document(service):
    """Seen live: "làm việc từ xa" + linh_vuc="lao động" hid the IT policy, and a law whose
    field was never filled in (None) was never found at all."""
    class Scored:
        def search(self, vector, k, filters=None):
            rows = [("LLD", "lao động", .60), ("ATTT", None, .80), ("LLD2", "lao động", .58)]
            hits = [SearchHit(Chunk(i, i, {"path": [i]}), score) for i, field, score in rows
                    if not filters or filters.get("linh_vuc") == field]
            return sorted(hits, key=lambda h: -h.score)[:k]

    service.chunks = Scored()
    found = [h["id"] for h in service.search_documents("từ xa", linh_vuc="lao động", k=2)]
    assert found == ["ATTT", "LLD"]


def test_article_number_in_query_returns_that_article_first(service):
    # vectors cannot match "Điều 9"; the tool fetches it from every legal document
    hits = service.search_documents("Điều 9 có bị sửa đổi không?")
    assert hits[0]["id"] == f"{BLHS}::D9" and hits[0]["khop_so_dieu"] and hits[0]["sua_doi"]
    assert len({h["id"] for h in hits}) == len(hits)  # no duplicates
