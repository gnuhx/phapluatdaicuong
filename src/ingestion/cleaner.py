"""Remove noise before chunking. Everything removed is logged as `Dropped`."""

from __future__ import annotations

import re
from collections import Counter

from src.core.models import Appendix, Dropped, Line, PageContent
from src.ingestion.quality import fold

ARTICLE = re.compile(r"^(?:#+\s*)?Điều\s+(\d+[a-zđ]?)\s*[.:]\s*(.*)$")
_WATERMARK = re.compile(r"fanpage|quy hoach quoc gia")
_TOC = re.compile(r"^#*\s*(muc luc|table of contents)\s*$")
_AMENDMENTS = re.compile(r"^#*\s*phu luc (cac )?dieu khoan sua doi")
_NOTE = re.compile(r"^(\d{1,3})\s+(?=(?:Điểm|Điều|Khoản|Cụm từ|Từ|Dấu|Mục|Chương|Đoạn)\b)")
_APPENDIX = re.compile(r"^phu luc\s+(\d{1,2}|[ivx]{1,5})\b\s*[:.\-–]?\s*")
_SIGNATURE = re.compile(r"^(Nơi nhận|TM\. |KT\. )")


def clean_pages(pages: list[PageContent]) -> tuple[list[Line], list[Dropped]]:
    """Drop running headers/footers, page numbers and watermarks; join pages into lines."""
    dropped: list[Dropped] = []
    edges = Counter()
    for page in pages:
        for key in {_edge_key(x) for x in _edge_lines(page)}:
            edges[key] += 1
    repeated = {k for k, n in edges.items() if k and n >= 2 and n >= len(pages) * 0.5}
    out: list[Line] = []
    for page in pages:
        edge_ids = {id(x) for x in _edge_lines(page)}
        for line in page.lines:
            text = line.text.strip()
            if _WATERMARK.search(fold(text)) and len(text) < 60:
                dropped.append(Dropped("watermark", text, line.page))
            elif id(line) in edge_ids and re.fullmatch(r"(?:Trang\s+)?\d{1,3}", text):
                dropped.append(Dropped("số trang", text, line.page))
            elif id(line) in edge_ids and len(pages) > 1 and _edge_key(line) in repeated:
                dropped.append(Dropped("header/footer lặp", text, line.page))
            else:
                out.append(line)
    return out, dropped


def _edge_lines(page: PageContent) -> list[Line]:
    filled = [x for x in page.lines if x.text.strip()]
    return filled[:2] + filled[-2:]


def _edge_key(line: Line) -> str:
    return re.sub(r"\d+", "#", fold(line.text.strip()))


def remove_toc(lines: list[Line]) -> tuple[list[Line], list[Dropped]]:
    """Cut a table of contents: from its title until Điều numbering restarts, or the end."""
    for i, line in enumerate(lines):
        if not _TOC.match(fold(line.text.strip())):
            continue
        end, last = len(lines), 0
        for j in range(i + 1, len(lines)):
            if m := ARTICLE.match(lines[j].text.strip()):
                number = int(re.match(r"\d+", m[1]).group())
                if number < last:
                    end = j
                    # Keep the Chương/Phần headings that introduce the real first article.
                    while end > i + 1 and not ARTICLE.match(lines[end - 1].text.strip()):
                        end -= 1
                    break
                last = number
        cut = lines[i:end]
        text = "\n".join(x.text for x in cut)
        return lines[:i] + lines[end:], [Dropped("mục lục", text, line.page)]
    return lines, []


def extract_amendments(lines: list[Line]) -> tuple[list[Line], dict[int, str], list[Dropped]]:
    """Take out the amendment appendix; return {footnote number: amendment text}."""
    start = next((i for i, x in enumerate(lines) if _AMENDMENTS.match(fold(x.text.strip()))), None)
    if start is None:
        return lines, {}, []
    notes: dict[int, str] = {}
    current = None
    for line in lines[start + 1:]:
        text = line.text.strip()
        m = _NOTE.match(text)
        if m and (current is None or int(m[1]) == current + 1):
            current = int(m[1])
            notes[current] = text[m.end():]
        elif current and text:
            notes[current] += " " + text
    text = "\n".join(x.text for x in lines[start:])
    return lines[:start], notes, [Dropped("phụ lục sửa đổi (đã chuyển vào metadata sua_doi)", text,
                                          lines[start].page)]


def strip_footnotes(lines: list[Line], numbers: list[int]) -> list[Dropped]:
    """Remove footnote markers ("d) 3 Nghiêm trị", "tàng trữ,13 cấm") in place.

    The amendment appendix says which numbers exist, and markers appear in increasing
    order, so each is searched after the previous one. Real numbers are left alone.
    """
    dropped: list[Dropped] = []
    start = 0
    for number in sorted(numbers):
        patterns = [
            rf"^([a-zđ]\)|\d+\.)\s?{number}\s+(?=[A-ZÀ-Ỹ“\"])",      # d) 3 Nghiêm | 2.36 Người
            rf"^(#*\s*Điều \d+\. .*\D)\s{number}\s*$",                # heading ... 5
            rf"([,.;”\"]){number}\s(?=\D)",                          # tàng trữ,13 cấm
            rf"([a-zà-ỹđ]){number}(?=[\s,.;])",                       # trữ13 cấm
            rf"([,;”])\s{number}\s(?=[a-zà-ỹđ])(?!năm|tháng|ngày|tuổi|giờ)",
        ]
        hit = None
        for i in range(start, len(lines)):
            for pat in patterns:
                if m := re.search(pat, lines[i].text):
                    hit = (i, m)
                    break
            if hit:
                break
        if not hit:
            dropped.append(Dropped("chú thích không tìm thấy trong thân bài", str(number), 0))
            continue
        i, m = hit
        old = lines[i].text
        tail = old[m.end():].lstrip()
        sep = " " if tail and not re.match(r"[,.;:]", tail) else ""
        lines[i].text = (old[:m.start()] + m[1] + sep + tail).rstrip()
        lines[i].notes.append(number)
        dropped.append(Dropped("số chú thích", f"{number}: {old.strip()[:90]}", lines[i].page))
        start = i
    return dropped


def split_appendices(
    lines: list[Line], pages: list[PageContent]
) -> tuple[list[Line], list[Appendix], list[tuple[int, list]]]:
    """Split "PHỤ LỤC 01/02/..." into child documents.

    Returns (main lines, appendices, tables belonging to the main text).
    """
    starts = [i for i, x in enumerate(lines)
              if x.text.strip().isupper() and _APPENDIX.match(fold(x.text.strip()))]
    tables = [(p.number, t) for p in pages for t in p.tables]
    if not starts:
        return lines, [], tables
    appendices = []
    for k, i in enumerate(starts):
        end = starts[k + 1] if k + 1 < len(starts) else len(lines)
        m = _APPENDIX.match(fold(lines[i].text.strip()))
        title = lines[i].text.strip()[m.end():].strip()
        next_page = lines[starts[k + 1]].page if k + 1 < len(starts) else 10**9
        own = [(n, t) for n, t in tables if lines[i].page <= n < next_page]
        number = m[1].zfill(2) if m[1].isdigit() else m[1].upper()
        appendices.append(Appendix(number, title, lines[i + 1:end], own))
    first_page = lines[starts[0]].page
    return lines[:starts[0]], appendices, [(n, t) for n, t in tables if n < first_page]


def cut_signature(lines: list[Line]) -> tuple[list[Line], list[Dropped]]:
    """Remove "Nơi nhận ..." and the signature block at the end of a decision."""
    tail_from = max(0, len(lines) - 40)
    for i in range(tail_from, len(lines)):
        if _SIGNATURE.match(lines[i].text.strip()):
            text = "\n".join(x.text for x in lines[i:])
            return lines[:i], [Dropped("nơi nhận / chữ ký", text, lines[i].page)]
    return lines, []
