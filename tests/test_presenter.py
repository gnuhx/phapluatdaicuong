"""Display helpers shared by the UIs."""

from datetime import UTC, datetime

from src.application.research.presenter import (
    ago,
    cite_label,
    meta_line,
    short_position,
    suggestion_tiers,
    toc_groups,
)
from src.infrastructure.persistence.mongo.conversations import make_title


def test_short_position_drops_chapter_and_lowercases_sublevels():
    assert short_position("Chương V > Điều 12 > Khoản 2") == "Điều 12 khoản 2"
    assert short_position("Điều 51 > Khoản 1 > Điểm a-d") == "Điều 51 khoản 1 điểm a-d"
    assert short_position("Phụ lục 02 > Bảng trang 26") == "Phụ lục 02 Bảng trang 26"
    assert short_position("SỔ TAY > 2. NGÀY NGHỈ > 2.2 Phép năm") == "2. NGÀY NGHỈ 2.2 Phép năm"


def test_cite_label_matches_card_format():
    c = {"id": "x", "van_ban": "100/2015/QH13", "vi_tri": "Chương V > Điều 12 > Khoản 2"}
    assert cite_label(c) == "Điều 12 khoản 2 · 100/2015/QH13"
    assert cite_label({"id": "faq::C1", "vi_tri": ""}) == "faq::C1"


def test_toc_groups_by_chapter_in_order_with_appendix_group():
    toc = [{"label": "Điều 1", "chuong": "Chương I"}, {"label": "Điều 2", "chuong": "Chương I"},
           {"label": "Điều 3", "chuong": "Chương II"}, {"label": "Phụ lục 01", "chuong": ""}]
    groups = toc_groups(toc)
    assert [g for g, _ in groups] == ["Chương I", "Chương II", "Phụ lục và phần khác"]
    assert [e["label"] for e in groups[0][1]] == ["Điều 1", "Điều 2"]
    assert toc_groups([{"label": "1. Giới thiệu", "chuong": ""}])[0][0] == ""


def test_suggestion_tiers_keeps_all_three_tabs_and_dedupes():
    tiers = suggestion_tiers([{"tier": "tra_cuu", "question": "A?"},
                              {"tier": "tra_cuu", "question": "A?"},
                              {"tier": "phan_tich", "question": "B?"},
                              {"tier": "khac", "question": "C?"}])
    assert tiers == {"Tra cứu": ["A?"], "Giải thích": [], "Phân tích": ["B?"]}


def test_ago_and_meta_line():
    now = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)
    assert ago("2026-12-12T11:59:40+00:00", now) == "vừa xong"
    assert ago("2026-12-12T11:55:00+00:00", now) == "5 phút trước"
    assert ago("2026-12-12T09:00:00+00:00", now) == "3 giờ trước"
    assert ago("2026-12-10T12:00:00+00:00", now) == "2 ngày trước"
    assert meta_line({"llm": 3, "tool": 2, "tok": 9812, "secs": 6.4}) == \
        "3 lần gọi LLM · 2 lần gọi tool · 9.812 token · 6,4 s"


def test_title_is_first_question_cut_at_40_chars():
    assert make_title("  Phép năm   có cao hơn luật? ") == "Phép năm có cao hơn luật?"
    long = "Người từ đủ 14 tuổi đến dưới 16 tuổi phải chịu trách nhiệm hình sự về tội gì?"
    title = make_title(long)
    assert len(title) <= 41 and title.endswith("…") and long.startswith(title[:-1])


def test_history_is_grouped_by_vietnam_day():
    from datetime import UTC, datetime

    from src.application.research.presenter import by_day, clip, day_group

    now = datetime(2026, 12, 13, 18, 0, tzinfo=UTC)  # 01:00 on the 14th in Vietnam
    assert day_group("2026-12-13T17:30:00+00:00", now) == "Hôm nay"  # 00:30 on the 14th
    assert day_group("2026-12-13T16:30:00+00:00", now) == "Hôm qua"  # 23:30 on the 13th
    assert day_group("2026-12-01T00:00:00+00:00", now) == "Cũ hơn"
    assert day_group(None, now) == "Cũ hơn"
    rows = [{"_id": "a", "updated_at": "2026-12-13T17:30:00+00:00"},
            {"_id": "b", "updated_at": "2026-12-01T00:00:00+00:00"}]
    assert [(g, [r["_id"] for r in items]) for g, items in by_day(rows, now)] == \
        [("Hôm nay", ["a"]), ("Cũ hơn", ["b"])]
    assert clip("Người lao động nghỉ việc có được trả lương không", 30) == \
        "Người lao động nghỉ việc có…"
    assert clip("ngắn") == "ngắn"
