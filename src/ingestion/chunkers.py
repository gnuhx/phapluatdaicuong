"""One hierarchical chunker for all legal documents, plus a fallback for everything else.

Phần > Chương > Mục > Điều > Khoản (1.) > 1.1. > 1.1.1. > Điểm (a)

A chunk is one Điều. Only a Điều longer than MAX_CHARS is split, one level at a time, and
each piece repeats its heading and lead-in sentence so it still makes sense on its own.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from src.core.models import Appendix, Cell, Chunk, Dropped, Line
from src.ingestion.cleaner import ARTICLE
from src.ingestion.tables import TableData, build_table

HEADING = re.compile(
    r"^(#*)\s*(Phần|PHẦN|Chương|CHƯƠNG|Mục|MỤC)\s+"
    r"(thứ\s+[a-zà-ỹ]+|THỨ\s+[A-ZÀ-Ỹ]+|[IVXLC]+|\d+)\b\s*([.:–-]?)\s*(.*)$"
)
LEVELS = {"phần": 0, "chương": 1, "mục": 2}
MIN_LEGAL_ARTICLES = 3

# Split levels inside one Điều, outermost first.
KHOAN = re.compile(r"^(\d{1,2})\.\s+(?=\S)")
SUB = re.compile(r"^(\d{1,2}\.\d{1,2})\.?\s+(?=[^\d\s])")
SUBSUB = re.compile(r"^(\d{1,2}\.\d{1,2}\.\d{1,2})\.?\s+(?=\S)")
DIEM = re.compile(r"^([a-zđ])\)\s*(?=\S)")
BULLET = re.compile(r"^([-+•])\s+(?=\S)")
SPLIT_LEVELS = [(KHOAN, "K", "Khoản"), (SUB, "M", "Mục"), (SUBSUB, "M", "Mục"),
                (DIEM, "", "Điểm"), (BULLET, "B", None)]
MAX_LEAD = 300


@dataclass
class Article:
    number: str
    title: str
    page: int
    path: list[str]
    crumbs: list[str]
    body: list[Line] = field(default_factory=list)
    notes: list[int] = field(default_factory=list)

    @property
    def text(self) -> str:
        return _text(self.body)


def _text(lines: list[Line]) -> str:
    joined = "\n".join(x.text.strip() for x in lines)
    return re.sub(r"\n{2,}", "\n", joined).strip()


def is_legal(lines: list[Line]) -> bool:
    return sum(1 for x in lines if ARTICLE.match(x.text.strip())) >= MIN_LEGAL_ARTICLES


def match_heading(text: str) -> re.Match | None:
    """Phần/Chương/Mục heading, rejecting citations like "Chương XIII và Chương XXVI của ..."."""
    m = HEADING.match(text.strip())
    if not m:
        return None
    hashes, _, _, sep, rest = m.groups()
    if not rest or hashes or sep or rest.upper() == rest:
        return m
    return None


def parse_articles(lines: list[Line]) -> tuple[list[Line], list[Article], list[Dropped]]:
    """Return (preamble lines, articles, dropped duplicates)."""
    preamble: list[Line] = []
    articles: list[Article] = []
    stack: list[tuple[int, str, str]] = []  # (level, label, full heading)
    i = 0
    while i < len(lines):
        text = lines[i].text.strip()
        if m := match_heading(text):
            label = f"{m[2].capitalize()} {m[3]}"
            title = m[5].strip()
            # A heading may wrap: following ALL-CAPS lines belong to it.
            while (i + 1 < len(lines) and (nxt := lines[i + 1].text.strip())
                   and nxt.upper() == nxt and any(c.isalpha() for c in nxt)
                   and not match_heading(nxt) and not ARTICLE.match(nxt)):
                title = f"{title} {nxt}".strip()
                i += 1
            level = LEVELS[m[2].lower()]
            stack = [s for s in stack if s[0] < level]
            stack.append((level, label, f"{label}: {title}" if title else label))
        elif m := ARTICLE.match(text):
            articles.append(Article(
                m[1], m[2].strip(), lines[i].page, [s[1] for s in stack],
                [s[2] for s in stack], notes=list(lines[i].notes),
            ))
        elif articles:
            articles[-1].body.append(lines[i])
            articles[-1].notes.extend(lines[i].notes)
        else:
            preamble.append(lines[i])
        i += 1
    kept, dropped = _dedupe(articles)
    return preamble, kept, dropped


def _dedupe(articles: list[Article]) -> tuple[list[Article], list[Dropped]]:
    """The same Điều twice means a leftover table of contents: keep the longer one."""
    best: dict[str, Article] = {}
    for a in articles:
        if a.number not in best or len(a.text) > len(best[a.number].text):
            best[a.number] = a
    keep = {id(a) for a in best.values()}
    dropped = [Dropped("Điều trùng (giữ bản dài hơn)", f"Điều {a.number}. {a.title}", a.page)
               for a in articles if id(a) not in keep]
    return [a for a in articles if id(a) in keep], dropped


class LegalChunker:
    strategy = "legal_hierarchy"

    def __init__(self, max_chars: int):
        self.max_chars = max_chars

    def chunk(self, lines: list[Line], prefix: str, short_name: str,
              notes: dict[int, str]) -> tuple[list[Chunk], list[Dropped]]:
        preamble, articles, dropped = parse_articles(lines)
        chunks: list[Chunk] = []
        intro = _text(preamble)
        if len(intro) > 200:
            page = next((x.page for x in preamble if x.text.strip()), 1)
            for k, part in enumerate(_pack(intro, self.max_chars - len(short_name) - 20)):
                chunks.append(Chunk(f"{prefix}::MD{f'::p{k + 1}' if k else ''}",
                                    f"[{short_name} > Mở đầu]\n{part}",
                                    {"path": ["Mở đầu"], "kind": "mo_dau", "page": page,
                                     "tieu_de": "Mở đầu", "chunk_strategy": self.strategy}))
        for a in articles:
            chunks.extend(self._article(a, prefix, short_name, notes))
        return chunks, dropped

    def _article(self, a: Article, prefix: str, short_name: str,
                 notes: dict[int, str]) -> list[Chunk]:
        crumb = f"[{' > '.join([short_name, *a.crumbs])}]"
        heading = f"Điều {a.number}. {a.title}".strip()
        base_meta = {"dieu": a.number, "tieu_de": a.title, "kind": "dieu",
                     "chunk_strategy": self.strategy}
        path = [*a.path, f"Điều {a.number}"]
        room = self.max_chars - len(crumb) - len(heading) - 2
        out = []
        for ids, labels, body, body_lines in self._split(a.body, room):
            own = sorted({n for x in body_lines for n in x.notes} |
                         (set(a.notes) if not labels else set()))
            # A note on the heading amends the whole Điều, so every piece carries it.
            body_notes = {n for x in a.body for n in x.notes}
            own = sorted(set(own) | {n for n in a.notes if n not in body_notes})
            meta = {**base_meta, "path": path + labels,
                    "page": next((x.page for x in body_lines if x.text.strip()), a.page)}
            if not labels:
                meta["page"] = a.page
            if own:
                meta["sua_doi"] = [notes[n] for n in own if n in notes]
            out.append(Chunk("::".join([prefix, f"D{a.number}", *ids]),
                             f"{crumb}\n{heading}\n{body}".rstrip(), meta))
        return out

    def _split(self, lines: list[Line], room: int, level: int = 0):
        """Yield (id parts, path labels, text, source lines), each text <= room."""
        text = _text(lines)
        if len(text) <= room:
            return [([], [], text, lines)]
        for lv in range(level, len(SPLIT_LEVELS)):
            regex, code, label = SPLIT_LEVELS[lv]
            lead, parts = _partition(lines, regex, sequential=lv == 0)
            if len(parts) < (2 if lead else 1) and len(parts) < 2:
                continue
            return self._join_parts(lead, parts, code, label, room, lv)
        out, flat = [], [x for x in lines if x.text.strip()]
        pos = 0
        for k, piece in enumerate(_pack(text, room)):
            own, size = [], 0
            while pos < len(flat) and size < len(piece):
                own.append(flat[pos])
                size += len(flat[pos].text.strip()) + 1
                pos += 1
            out.append(([f"p{k + 1}"], [f"phần {k + 1}"], piece, own or flat[-1:]))
        return out

    def _join_parts(self, lead, parts, code, label, room, lv):
        out = []
        lead_text = _text(lead)
        context = ""
        if lead_text and len(lead_text) <= min(MAX_LEAD, room // 3):
            context = lead_text + "\n"
        elif lead_text:
            for ids, labels, t, src in self._split(lead, room, lv + 1):
                out.append((["DAU", *ids], ["đoạn mở đầu", *labels], t, src))
        # Short points/bullets are packed together; Khoản always stay separate.
        groups = [[p] for p in parts] if lv < 3 else _group(parts, room - len(context))
        for k, group in enumerate(groups):
            first, last = group[0][0], group[-1][0]
            src = [x for _, ls in group for x in ls]
            if label is None:
                ident, name = f"{code}{k + 1}", f"gạch đầu dòng nhóm {k + 1}"
            else:
                span = first if first == last else f"{first}-{last}"
                ident, name = f"{code}{span}", f"{label} {span}"
            for ids, labels, t, s in self._split(src, room - len(context), lv + 1):
                out.append(([ident, *ids], [name, *labels], context + t, s))
        return out


def _partition(lines: list[Line], regex: re.Pattern, sequential: bool):
    """Split lines at markers. `sequential` rejects numbers that are not next in order."""
    lead: list[Line] = []
    parts: list[tuple[str, list[Line]]] = []
    last = 0
    for line in lines:
        text = line.text.strip()
        m = regex.match(text)
        if regex is SUB and not m and (deep := SUBSUB.match(text)):
            # OCR lost the "5.4." line but "5.4.1." tells us a new section started.
            parent = deep[1].rsplit(".", 1)[0]
            if not parts or parts[-1][0] != parent:
                parts.append((parent, [line]))
                continue
        if m and sequential:
            number = int(m[1])
            if not last < number <= last + 2:
                m = None
            else:
                last = number
        if m:
            parts.append((m[1], [line]))
        elif parts:
            parts[-1][1].append(line)
        else:
            lead.append(line)
    return lead, parts


def _group(parts, room):
    groups, size = [], 0
    for part in parts:
        n = len(_text(part[1])) + 1
        if groups and size + n <= room:
            groups[-1].append(part)
            size += n
        else:
            groups.append([part])
            size = n
    return groups


def _pack(text: str, room: int) -> list[str]:
    """Last resort: cut at line, sentence, then word boundaries. No overlap, nothing lost."""
    return RecursiveCharacterTextSplitter(
        chunk_size=room, chunk_overlap=0, separators=["\n", "; ", ". ", " ", ""],
        keep_separator="end",
    ).split_text(text)


class FallbackChunker:
    """FAQ, handbooks, policies: Markdown headers when present, then Recursive 800/150."""

    def __init__(self, chunk_size: int, overlap: int):
        self.size, self.overlap = chunk_size, overlap

    def chunk(self, lines: list[Line], prefix: str, short_name: str, markdown: bool) -> list[Chunk]:
        sections = self._markdown(lines) if markdown else self._plain(lines)
        strategy = "markdown_header" if markdown else "recursive"
        chunks = []
        for path, body, page_of in sections:
            crumb = f"[{' > '.join([short_name, *path])}]\n"
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=self.size, chunk_overlap=self.overlap, add_start_index=True,
                separators=["\nChương ", "\n\n", "\n", ". ", " ", ""],
            )
            for doc in splitter.create_documents([body]):
                if not doc.page_content.strip():
                    continue
                n = len(chunks) + 1
                chunks.append(Chunk(
                    f"{prefix}::C{n:03d}", crumb + doc.page_content,
                    {"path": path or [f"Đoạn {n}"], "kind": "text",
                     "page": page_of(doc.metadata["start_index"]),
                     "tieu_de": path[-1] if path else doc.page_content.strip()[:60].split("\n")[0],
                     "chunk_strategy": strategy}))
        return chunks

    @staticmethod
    def _markdown(lines: list[Line]):
        text = "\n".join(x.text for x in lines)
        docs = MarkdownHeaderTextSplitter(
            [("#", "h1"), ("##", "h2"), ("###", "h3")], strip_headers=True
        ).split_text(text)
        # h1 is the document title, already in the breadcrumb.
        return [([d.metadata[h] for h in ("h2", "h3") if h in d.metadata], d.page_content,
                 lambda _: 1) for d in docs]

    @staticmethod
    def _plain(lines: list[Line]):
        text = "\n".join(x.text for x in lines)
        starts, pos = [], 0
        for line in lines:
            starts.append((pos, line.page))
            pos += len(line.text) + 1

        def page_of(index: int) -> int:
            return next((p for s, p in reversed(starts) if s <= index), 1)

        return [([], text, page_of)]


class TableChunker:
    """Groups of table rows; the column header is repeated in every chunk."""

    strategy = "table_rows"

    def __init__(self, max_chars: int, rows_per_chunk: int = 8):
        self.max_chars, self.rows = max_chars, rows_per_chunk

    def chunk(self, tables: list[tuple[int, list[Cell]]], prefix: str, short_name: str,
              appendix: Appendix | None = None) -> list[Chunk]:
        built: list[TableData] = [t for n, cells in tables if (t := build_table(cells, n))]
        if not built:
            return []
        _share_headers(built)
        title = f"Phụ lục {appendix.number}: {appendix.title}" if appendix else "Bảng"
        ident = f"PL{appendix.number}" if appendix else "BANG"
        section, chunks = "", []
        for table in built:
            head = f"[{short_name} > {title} (trang {table.page})]\n"
            head += f"Cột: {' | '.join(table.header)}\n"
            for group, group_section in self._groups(table, len(head), section):
                rows = [table.rows[i] for i in group]
                body = head + (f"Nhóm: {group_section}\n" if group_section else "")
                body += "\n".join(" | ".join(r) for r in rows)
                unsure = [u for i in group for u in table.unsure[i]]
                if unsure:
                    body += _unsure_note(unsure, self.max_chars - len(body))
                meta = {"path": [title.split(":")[0], f"Bảng trang {table.page}"], "kind": "table",
                        "page": table.page, "tieu_de": title, "chunk_strategy": self.strategy}
                if appendix:
                    meta["phu_luc"] = appendix.number
                if unsure:
                    meta["so_lieu_can_kiem"] = unsure
                number = len({c.id.split("-p")[0] for c in chunks}) + 1
                for k, part in enumerate(_pack(body, self.max_chars)):
                    suffix = f"-p{k + 1}" if k else ""
                    chunks.append(Chunk(f"{prefix}::{ident}::T{number}{suffix}", part, dict(meta)))
                section = next((s for r in reversed(rows) if (s := _section(r))), section)
        return chunks

    def _groups(self, table: TableData, head_size: int, section: str):
        """Yield (row indexes, section name in force at the first row)."""
        group: list[int] = []
        size, start_section = head_size, section
        for i, row in enumerate(table.rows):
            length = len(" | ".join(row)) + 1
            if group and (len(group) >= self.rows or size + length > self.max_chars - 400):
                yield group, start_section
                group, size, start_section = [], head_size, section
            group.append(i)
            size += length
            section = _section(row) or section
        if group:
            yield group, start_section


def _section(row: list[str]) -> str:
    """A row numbered I, II, A, B... opens a section of the table."""
    if len(row) > 1 and re.fullmatch(r"[IVX]{1,4}|[A-D]", row[0].strip()):
        return f"{row[0]} {row[1]}".strip()
    return ""


def _unsure_note(unsure: list[str], room: int) -> str:
    """Tell the LLM which numbers the OCR was not sure about."""
    note = "\n(Số đọc từ bản scan, cần đối chiếu bản gốc: "
    shown = []
    for item in unsure:
        if len(note) + len("; ".join([*shown, item])) + 2 > min(room, 600):
            break
        shown.append(item)
    return f"{note}{'; '.join(shown)})" if shown else ""


def _share_headers(tables: list[TableData]) -> None:
    """A table continued over pages: merge split rows, and copy the most complete header."""
    by_width: dict[int, list[TableData]] = {}
    for t in tables:
        by_width.setdefault(len(t.header), []).append(t)
    for same in by_width.values():
        best = max(same, key=lambda t: sum(bool(h) for h in t.header))
        for t in same:
            t.header = list(best.header)
    for prev, cur in zip(tables, tables[1:], strict=False):
        if cur.rows and prev.rows and len(cur.header) == len(prev.header):
            filled = [c for c in cur.rows[0] if c]
            if len(filled) == 1 and not cur.rows[0][0] and filled[0][:1].islower():
                # Lowercase start with no row number: tail of the previous page's last row.
                col = cur.rows[0].index(filled[0])
                prev.rows[-1][col] = f"{prev.rows[-1][col]} {filled[0]}".strip()
                cur.rows.pop(0)
                cur.unsure.pop(0)
