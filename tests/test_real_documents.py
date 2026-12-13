"""Acceptance tests on the real files in data/raw (skipped when the files are absent)."""

import pytest

from src.bootstrap import prepare
from src.infrastructure.documents.loaders import load
from tests.conftest import raw_file


@pytest.fixture(scope="module")
def blhs(settings):
    return prepare(raw_file("blhs.pdf"), settings)


@pytest.fixture(scope="module")
def qd5400(settings, ocr_ready):
    return prepare(raw_file("qd5400.pdf"), settings)


def test_blhs_has_107_articles_in_12_chapters(blhs):
    articles = {c.metadata["dieu"] for c in blhs.chunks if "dieu" in c.metadata}
    assert articles == {str(n) for n in range(1, 108)}
    chapters = {p for c in blhs.chunks for p in c.metadata["path"] if p.startswith("Chương")}
    assert len(chapters) == 12
    assert blhs.meta.so_hieu == "100/2015/QH13"


def test_blhs_words_are_not_glued(blhs):
    text = " ".join(c.text for c in blhs.chunks)
    assert "Bộ luật Hình sự có nhiệm vụ bảo vệ chủ quyền quốc gia" in text
    for glued in ("Bộluật", "sựcó", "tổchức"):
        assert glued not in text


def test_blhs_toc_and_amendments_removed(blhs):
    last = [c for c in blhs.chunks if c.metadata.get("dieu") == "107"]
    assert len(last) == 1
    assert "Phụ lục" not in last[0].text and "Table of Contents" not in last[0].text
    assert "2. Người từ đủ 16 tuổi" in last[0].text  # was "2.36 Người"
    assert "12/2017/QH14" in last[0].metadata["sua_doi"][0]
    assert {"mục lục", "số chú thích"} <= {d.reason for d in blhs.dropped}


def test_handbook_footer_removed_and_table_read(settings):
    doc = prepare(raw_file("employee_handbook.pdf"), settings)
    text = " ".join(c.text for c in doc.chunks)
    assert "Tài liệu nội bộ (công ty giả lập" not in text
    table = next(c for c in doc.chunks if c.metadata["kind"] == "table")
    assert "Senior (L3–L4) | 880.000 | 800.000" in table.text and "Cột: Cấp bậc" in table.text


def test_qd5400_flagged_when_not_ocred(settings):
    raw = load(raw_file("qd5400.pdf"))
    assert len(raw.pages_needing_ocr) == 37
    doc = prepare(raw_file("qd5400.pdf"), settings, ocr=False)
    assert (doc.meta.so_hieu, doc.meta.loai_van_ban) == ("5400/QĐ-UBND", "QUYẾT ĐỊNH")
    assert any("CẦN OCR: 37/37" in w for w in doc.warnings)


def test_qd5400_after_ocr(qd5400):
    """The first run OCRs 37 pages (about 4 minutes); later runs use .cache/ocr."""
    assert qd5400.meta.so_hieu == "5400/QĐ-UBND"
    assert qd5400.meta.ngay_ban_hanh == "2026-11-12"
    assert {c.metadata["dieu"] for c in qd5400.chunks if "dieu" in c.metadata} == set("12345")
    assert all(c.metadata["ocr"] for c in qd5400.chunks)


def test_qd5400_green_space_2050(qd5400):
    row = next(line for c in qd5400.chunks if c.metadata.get("phu_luc") == "02"
               for line in c.text.splitlines() if "cây xanh sử dụng công" in line)
    assert row.split(" | ")[5] == "687,37"
    tables = [c for c in qd5400.chunks if c.metadata["kind"] == "table"]
    assert all("Cột: " in c.text for c in tables)
    joined = "\n".join(c.text for c in tables)
    assert "giáo dục. đào tạo, nghiên cứu" in joined  # row split across pages 26-27
    assert any(c.metadata.get("so_lieu_can_kiem") for c in tables)  # doubts are reported


@pytest.mark.parametrize("name", ["blhs.pdf", "company_faq.txt", "employee_handbook.pdf",
                                  "it_security_policy.md", "labor_law_summary.md", "qd5400.pdf"])
def test_chunks_are_sane(name, settings, ocr_ready):
    doc = prepare(raw_file(name), settings)
    assert doc.chunks
    assert all(c.text.strip() for c in doc.chunks)
    assert max(len(c.text) for c in doc.chunks) <= settings.max_chars
    ids = [c.id for c in doc.chunks]
    assert len(ids) == len(set(ids))
