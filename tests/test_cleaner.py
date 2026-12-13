from src.domain.legal import cleaner
from src.domain.models import Line, PageContent


def lines(*texts):
    return [Line(t) for t in texts]


def page(n, *texts):
    return PageContent(n, [Line(t, n) for t in texts])


def test_repeated_footer_page_number_and_watermark_removed():
    pages = [page(n, f"Nội dung {w}", "fanpage QUY HOẠCH QUỐC GIA", "thân", f"Sổ tay v3 Trang {n}",
                  str(n)) for n, w in ((1, "một"), (2, "hai"))]
    kept, dropped = cleaner.clean_pages(pages)
    assert [x.text for x in kept] == ["Nội dung một", "thân", "Nội dung hai", "thân"]
    assert {d.reason for d in dropped} == {"watermark", "header/footer lặp", "số trang"}


def test_toc_at_the_end_and_at_the_start():
    end = lines("Điều 1. A", "x", "Điều 2. B", "y", "MỤC LỤC", "Điều 1. A", "Điều 2. B")
    assert len(cleaner.remove_toc(end)[0]) == 4
    start = lines("Mục lục", "Điều 1. A", "Điều 2. B", "Chương I: X", "Điều 1. A", "x")
    assert [x.text for x in cleaner.remove_toc(start)[0]] == ["Chương I: X", "Điều 1. A", "x"]


def test_amendments_become_notes():
    kept, notes, _ = cleaner.extract_amendments(lines(
        "Điều 107. Xóa án tích", "Phụ lục các điều khoản sửa đổi",
        "3 Điểm này được sửa đổi theo khoản", "2 Điều 2 của Luật số 12/2017/QH14",
        "4 Khoản này được bổ sung"))
    assert len(kept) == 1
    assert notes == {3: "Điểm này được sửa đổi theo khoản 2 Điều 2 của Luật số 12/2017/QH14",
                     4: "Khoản này được bổ sung"}


def test_footnote_markers_removed_but_real_numbers_kept():
    body = lines("d) 3 Nghiêm trị người phạm tội", "đủ 14 tuổi, 06 tháng", "cấm tàng trữ,13 cấm",
                 "2.36 Người từ đủ 16 tuổi")
    cleaner.strip_footnotes(body, [3, 13, 36])
    assert [x.text for x in body] == ["d) Nghiêm trị người phạm tội", "đủ 14 tuổi, 06 tháng",
                                     "cấm tàng trữ, cấm", "2. Người từ đủ 16 tuổi"]
    assert [x.notes for x in body] == [[3], [], [13], [36]]


def test_appendices_split():
    main, apps, _ = cleaner.split_appendices(
        lines("Điều 1. A", "PHỤ LỤC 01: BẢNG A", "a", "PHỤ LỤC 02: BẢNG B", "b"), [])
    assert len(main) == 1
    assert [(a.number, a.title) for a in apps] == [("01", "BẢNG A"), ("02", "BẢNG B")]
