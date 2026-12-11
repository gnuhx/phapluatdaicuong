from src.core.models import Line
from src.ingestion.chunkers import FallbackChunker, LegalChunker, match_heading, parse_articles


def lines(text: str) -> list[Line]:
    return [Line(x) for x in text.strip().splitlines()]


LAW = """
Chương I
NHỮNG QUY ĐỊNH
CHUNG
Điều 1. Phạm vi
Luật này quy định về chunk.
Điều 2. Giải thích
1. Khoản một:
a) điểm a;
b) điểm b.
2. Khoản hai.
"""


def test_headings_path_and_wrapped_title():
    _, articles, _ = parse_articles(lines(LAW))
    assert [a.number for a in articles] == ["1", "2"]
    assert articles[0].path == ["Chương I"]
    assert articles[0].crumbs == ["Chương I: NHỮNG QUY ĐỊNH CHUNG"]


def test_citation_is_not_a_heading():
    assert not match_heading("Chương XIII và Chương XXVI của Bộ luật này. Tòa án quyết định")
    assert match_heading("Chương XI: NHỮNG QUY ĐỊNH ĐỐI VỚI PHÁP NHÂN")
    assert match_heading("## Chương VII – Thời giờ làm việc")


def test_short_article_is_one_chunk():
    chunks, _ = LegalChunker(2000).chunk(lines(LAW), "1/2026/QH15", "Luật A", {})
    assert [c.id for c in chunks] == ["1/2026/QH15::D1", "1/2026/QH15::D2"]
    assert chunks[1].text.startswith("[Luật A > Chương I: NHỮNG QUY ĐỊNH CHUNG]\nĐiều 2.")


def test_long_article_splits_to_khoan_then_diem_and_keeps_every_word():
    body = "\n".join(f"{c}) điểm {c} " + "từ " * 60 for c in "abcd")
    text = f"Điều 1. Dài\n1. Dẫn nhập:\n{body}\n2. Khoản hai " + "xyz " * 60
    chunks, _ = LegalChunker(600).chunk(lines(text), "X", "Luật", {})
    ids = [c.id for c in chunks]
    assert "X::D1::K1::a-b" in ids and "X::D1::K2" in ids
    assert all(len(c.text) <= 600 for c in chunks)
    first = next(c for c in chunks if c.id == "X::D1::K1::a-b")
    assert first.metadata["path"] == ["Điều 1", "Khoản 1", "Điểm a-b"]
    assert "Dẫn nhập:" in first.text  # lead-in repeated
    joined = " ".join(c.text for c in chunks)
    assert all(f"điểm {c} " in joined for c in "abcd") and joined.count("xyz") == 60


def test_numbers_inside_text_do_not_start_a_khoan():
    text = "Điều 1. Dân số\n1. Quy mô " + "a " * 200 + "\n218. người\n2. Tiếp " + "b " * 200
    chunks, _ = LegalChunker(500).chunk(lines(text), "X", "L", {})
    assert {c.id for c in chunks} == {"X::D1::K1", "X::D1::K2"}


def test_missing_subsection_heading_is_inferred():
    """OCR lost "5.4." but "5.4.1." shows the section changed."""
    filler = "chữ " * 80
    text = (f"Điều 1. A\n1. Nội dung\n1.3. Ba {filler}\n1.3.1. Một {filler}\n"
            f"1.4.1. Bốn một {filler}\n2. Hai {filler}")
    chunks, _ = LegalChunker(700).chunk(lines(text), "X", "L", {})
    assert any("M1.4" in c.id for c in chunks)


def test_duplicate_article_keeps_longer():
    text = "Điều 1. A\nnội dung thật rất dài\nĐiều 2. B\nhai\nĐiều 3. C\nba\nĐiều 1. A"
    _, articles, dropped = parse_articles(lines(text))
    assert len(articles) == 3 and len(dropped) == 1
    assert "nội dung thật" in articles[0].text


def test_fallback_markdown_uses_headers():
    md = "# Chính sách\n## 1. Mật khẩu\nTối thiểu 12 ký tự\n## 2. Thiết bị\nMã hoá"
    chunks = FallbackChunker(800, 150).chunk(lines(md), "p.md", "Chính sách", True)
    assert [c.metadata["path"] for c in chunks] == [["1. Mật khẩu"], ["2. Thiết bị"]]
    assert all(c.metadata["chunk_strategy"] == "markdown_header" for c in chunks)
