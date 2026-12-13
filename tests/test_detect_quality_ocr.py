from src.domain.legal.detect import detect
from src.domain.legal.quality import THRESHOLD, text_quality
from src.domain.legal.tables import build_table
from src.domain.models import Cell, Line
from src.infrastructure.documents.ocr import as_number, vote


def detected(*texts):
    return detect([Line(t) for t in texts], "f.pdf")


def test_decision_from_good_and_bad_text():
    good = detected("ỦY BAN NHÂN DÂN", "Số: 5400/QĐ-UBND Lâm Đồng, ngày 12 tháng 11 năm 2026",
                    "QUYẾT ĐỊNH", "Phê duyệt Quy hoạch chung", "Căn cứ Luật số 47/2024/QH15")
    assert (good.so_hieu, good.loai_van_ban, good.ngay_ban_hanh) == \
        ("5400/QĐ-UBND", "QUYẾT ĐỊNH", "2026-11-12")
    bad = detected("cQNG HdA xA ugr", "S6:5400/QD-UBND", "QUYET DINH", "PhG duyQt Quy ho4ch")
    assert (bad.so_hieu, bad.loai_van_ban) == ("5400/QĐ-UBND", "QUYẾT ĐỊNH")


def test_code_number_found_in_body_and_handbook_has_none():
    law = detected("BỘ LUẬT HÌNH SỰ 2015", "Điều 1. A",
                   "sửa đổi Bộ luật Hình sự số 100/2015/QH13, có hiệu lực")
    assert (law.so_hieu, law.co_quan) == ("100/2015/QH13", "Quốc hội")
    book = detected("SỔ TAY NHÂN VIÊN", "theo Luật số 45/2019/QH14")
    assert (book.loai_van_ban, book.so_hieu) == ("KHÁC", None)


def test_quality_separates_real_text_from_bad_ocr():
    good = "Phê duyệt Quy hoạch chung đô thị 06 phường liền kề, tỉnh Lâm Đồng, đến năm 2050. " * 2
    bad = "Di6u 1. Ph6 duyQt Quy hogch chung tl6 th! 06 phunng [dn kii tinh Ldm D6ng ndm 2050 " * 2
    assert text_quality(good) > 0.85
    assert text_quality(bad) < THRESHOLD


def test_numbers_are_normalised():
    assert as_number("687.37") == "687,37"
    assert as_number("I 10,80") == "110,80"
    assert as_number("28.66t,25") == "28.661,25"
    assert as_number("052") == "0,52"
    assert as_number("Đất ở") is None


def test_vote_prefers_hidden_layer_and_flags_disagreement():
    assert vote("687,37", ["687.37", "687,37"]) == ("687,37", "")
    value, unsure = vote("54,80", ["34,80", "34,80"])
    assert value == "54,80" and "34,80" in unsure


def test_table_header_spans_and_row_numbers():
    def cell(x0, y0, x1, y1, t):
        return Cell((x0, y0, x1, y1), t)

    t = build_table([
        cell(0, 0, 20, 40, "STT"), cell(20, 0, 80, 40, "Loại đất"), cell(80, 0, 160, 20, "2030"),
        cell(80, 20, 120, 40, "ha"), cell(120, 20, 160, 40, "%"),
        cell(0, 40, 20, 60, "I"), cell(20, 40, 80, 60, "Cây xanh"), cell(80, 40, 120, 60, "687,37"),
        cell(120, 40, 160, 60, "2,40"),
        cell(0, 60, 20, 80, "2"), cell(20, 60, 80, 80, "Giao thông"),
        cell(80, 60, 120, 80, "819,09"), cell(120, 60, 160, 80, "2,86")], 1)
    assert t.header == ["STT", "Loại đất", "2030 - ha", "2030 - %"]
    assert t.rows[0] == ["1", "Cây xanh", "687,37", "2,40"]  # OCR "I" followed by 2 means 1
