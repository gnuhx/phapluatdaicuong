"""Deleting a document (D-030): gone from every lookup, files and OCR cache removed, S3
tombstone written, safe to run twice, stale citations dropped by verify."""

import pymupdf
import pytest

from src.application.documents.charts import ChartService
from src.application.documents.deletion import delete_document
from src.application.documents.document_service import DocumentService
from src.domain.citations import check, finalize
from src.domain.contracts import AnswerDraft, Statement
from src.domain.errors import DocumentError
from src.infrastructure.documents.ocr import OcrEngine
from src.infrastructure.documents.source_files import TOMBSTONES, LocalSourceFiles
from tests.conftest import FakeEmbedder
from tests.test_charts import CHUNKS, GROUPS, QD, seed


class Files:
    def __init__(self):
        self.deleted = []

    def delete(self, source):
        self.deleted.append(source)
        return [f"data/raw/{source}"]


@pytest.fixture
def seeded(repo):
    seed(repo)
    repo.impact_store.save_impacts("qd5400.pdf", {"so_hieu": QD, "columns": ["Chương I"],
                                                  "groups": GROUPS},
                                   [{"chunk_id": CHUNKS[1].id, "doi_tuong": GROUPS[0],
                                     "hang_muc": "Chương I", "tac_dong": "bat_loi",
                                     "nguon": "nhan_dinh"}])
    repo.taxonomy_repo.add_pending_groups("QUYẾT ĐỊNH", ["Ngư dân"], "qd5400.pdf")
    repo.taxonomy_repo.add_pending_groups("QUYẾT ĐỊNH", ["Du khách"], "khac.pdf")
    return repo


def test_deleted_document_is_gone_from_every_lookup(seeded):
    repo, files = seeded, Files()
    service = DocumentService(repo.chunk_store, repo.catalog, FakeEmbedder())
    assert service.search_documents("đất nông nghiệp")
    result = delete_document("qd5400.pdf", repo.ingest_writer, files)

    assert result.files == ["data/raw/qd5400.pdf"] and files.deleted == ["qd5400.pdf"]
    assert not service.search_documents("đất nông nghiệp")
    with pytest.raises(DocumentError):
        service.get_section(QD, "Điều 1")
    assert all(d["file"] != "qd5400.pdf" for d in service.list_documents())
    assert ChartService(repo.impact_store, repo.chunk_store).impact_matrix("qd5400.pdf") is None
    assert repo.taxonomy["QUYẾT ĐỊNH"] == GROUPS  # approved groups stay
    assert repo.pending == [("QUYẾT ĐỊNH", "Du khách", "khac.pdf")]  # only its own sources go
    assert repo.catalog.manifest("qd5400.pdf") is None

    delete_document("qd5400.pdf", repo.ingest_writer, files)  # twice: no error
    delete_document("qd5400.pdf", repo.ingest_writer, None)  # no file access: DB only


def test_verify_drops_a_citation_whose_chunk_was_deleted(seeded):
    """The vector index lags a few seconds (D-014): search may still hand back an old id."""
    repo = seeded
    stale = CHUNKS[1].id
    delete_document("qd5400.pdf", repo.ingest_writer, None)
    draft = AnswerDraft(tom_tat="t", theo_van_ban=[Statement(noi_dung="Đất giảm", can_cu=[stale])],
                        nhan_dinh=[], can_them_nguon=[], cau_hoi_goi_y=[])
    result = check(draft, repo.chunk_store, {stale})
    assert result.problems == {stale: "không có trong cơ sở dữ liệu"}
    answer = finalize(draft, result)
    assert not answer.theo_van_ban and not answer.can_cu
    assert any(stale in w for w in answer.canh_bao)


def make_pdf(path, text):
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), text)
        pdf.save(path)


def test_source_files_remove_file_ocr_cache_and_write_tombstone(tmp_path):
    raw, cache = tmp_path / "raw", tmp_path / "cache"
    raw.mkdir()
    ocr = OcrEngine(tmp_path, cache)
    make_pdf(raw / "a.pdf", "trang cua a")
    make_pdf(raw / "b.pdf", "trang cua b")
    cache.mkdir()
    with pymupdf.open(raw / "a.pdf") as pdf:
        mine = ocr.cache_path(pdf[0])
    with pymupdf.open(raw / "b.pdf") as pdf:
        other = ocr.cache_path(pdf[0])
    mine.write_text("{}")
    other.write_text("{}")

    files = LocalSourceFiles(raw, ocr)
    removed = files.delete("../../a.pdf")  # folders are stripped: only data/raw is touched
    assert removed == [str(mine), str(raw / "a.pdf")]
    assert not mine.exists() and other.exists() and (raw / "b.pdf").exists()
    assert files.delete("a.pdf") == []  # twice: no error
    assert (raw / TOMBSTONES).read_text().split() == ["a.pdf", "a.pdf"]


def test_lawyer_disclaimer_only_when_a_legal_document_is_cited(repo):
    from src.domain.models import Chunk

    repo.chunks["faq::C001"] = Chunk("faq::C001", "Nghỉ phép 12 ngày.",
                                     {"loai_van_ban": "KHÁC", "source": "faq.txt"})
    repo.chunks["L::D1"] = Chunk("L::D1", "Điều 1.", {"loai_van_ban": "LUẬT", "source": "l.txt"})

    def answer(*ids):
        draft = AnswerDraft(tom_tat="t", theo_van_ban=[Statement(noi_dung="ý", can_cu=list(ids))],
                            nhan_dinh=[], can_them_nguon=[], cau_hoi_goi_y=[])
        return finalize(draft, check(draft, repo.chunk_store, set(ids)))

    assert answer("faq::C001").mien_tru == ""
    assert "luật sư" in answer("faq::C001", "L::D1").mien_tru
    assert "luật sư" in answer("L::D1").mien_tru
