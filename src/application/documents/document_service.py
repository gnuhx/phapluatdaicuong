"""DocumentService: the four core lookups behind every agent tool.

Plain Python (no LangChain), so the same class backs the LangChain tools now and the
MCP server in Sprint 4. Errors are raised as DocumentError with a Vietnamese message that
the tool adapter can hand straight to the model.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from itertools import zip_longest
from typing import Any

from src.application.documents.fusion import FusionRetriever
from src.domain.errors import DocumentError
from src.domain.models import Chunk, SearchHit
from src.domain.ports import ChunkStore, DocumentCatalog, Embedder
from src.domain.text import excerpt, fold, strip_breadcrumb

MAX_SECTION_CHARS = 6000
MAX_RELATED = 6
MATCH_THRESHOLD = 0.6
# Words that say "a document" without naming one: "file so tay nhan vien", "van ban luat ..."
STOPWORDS = {"file", "tai", "lieu", "van", "ban", "cua", "the", "pdf", "md", "txt"}
ARTICLE_REF = re.compile(r"(?<![\w/])(?:Điều|điều) (\d+(?:(?:,\s*|\s+và\s+)\d+)*)(?![\d/])")
OTHER_LAW = re.compile(r"[^.;\n]{0,40}?của (?:Luật|Nghị định|Thông tư|Bộ luật (?!này))")
LETTERS = "a b c d đ e g h i k l m n o p q r s t u v x y".split()


RETRIED = "Câu tìm gốc không khớp rõ đoạn nào; đã thử lại bằng thuật ngữ pháp lý."
MAYBE_MISSING = ("Cả câu gốc lẫn các câu viết lại bằng thuật ngữ pháp lý đều không khớp rõ: "
                 "kho có thể không có văn bản cho phần này.")


class DocumentService:
    def __init__(self, chunks: ChunkStore, catalog: DocumentCatalog, embedder: Embedder,
                 default_k: int = 5, fusion: FusionRetriever | None = None,
                 retry: FusionRetriever | None = None, weak_score: float = 0.0):
        self.chunks, self.catalog = chunks, catalog
        self.embedder, self.default_k = embedder, default_k
        self.fusion = fusion  # set: every search runs Fusion RAG (multi-query + RRF)
        # set: a plain search whose best score is below weak_score is run again through
        # Fusion (legal-term rewrites) before anyone may conclude the store lacks it.
        self.retry, self.weak_score = retry, weak_score

    # ---- 1. list_documents -----------------------------------------------------

    def list_documents(self) -> list[dict[str, Any]]:
        """Every document in the store: id to use in other calls, name, type, date, status."""
        docs = sorted(self.catalog.list_documents(), key=lambda d: d["source"])
        return [{
            "van_ban": d.get("so_hieu") or d["source"],
            "ten": d.get("ten"),
            "file": d["source"],
            "loai_van_ban": d.get("loai_van_ban"),
            "linh_vuc": d.get("linh_vuc"),
            "ngay_ban_hanh": d.get("ngay_ban_hanh"),
            "con_hieu_luc": d.get("con_hieu_luc", True),
            "so_chunk": d.get("so_chunk"),
        } for d in docs]

    def resolve(self, name: str) -> dict[str, Any]:
        """Fuzzy document lookup: 'bo luat hinh su' -> the 100/2015/QH13 row."""
        docs = self.list_documents()
        wanted = _tokens(name)
        if not docs:
            raise DocumentError("Kho tài liệu đang trống.")
        if not wanted:
            raise DocumentError(f"Tên văn bản '{name}' quá chung chung.")
        scored = sorted(((_match(name, wanted, d), d) for d in docs),
                        key=lambda x: x[0], reverse=True)
        best_score, best = scored[0]
        if best_score < MATCH_THRESHOLD:
            names = "; ".join(f"{d['van_ban']} ({d['ten']})" for d in docs)
            raise DocumentError(f"Không tìm thấy văn bản khớp với '{name}'. Kho đang có: {names}")
        return best

    # ---- 2. search_documents ---------------------------------------------------

    def search_documents(self, query: str, so_hieu: str | None = None,
                         loai_van_ban: str | None = None, linh_vuc: str | None = None,
                         k: int | None = None) -> list[dict[str, Any]] | dict[str, Any]:
        """Semantic search. `so_hieu` restricts to one document; type and field are the model's
        guesses, so they only move matching passages up and never hide a better one.

        Plain mode returns the list of hits. Fusion mode returns
        {"bien_the": [rewritten queries], "ket_qua": [hits]} so the UI can show the variants.
        """
        if not query.strip():
            raise DocumentError("Câu tìm kiếm đang trống.")
        filters: dict[str, Any] = {}
        guess: dict[str, Any] = {}
        if so_hieu:
            # One document named: type and field filters are redundant and often guessed
            # wrong by the model ("LUẬT" for a "BỘ LUẬT"), so they are ignored.
            filters["source"] = self.resolve(so_hieu)["file"]
        else:
            if loai_van_ban:
                guess["loai_van_ban"] = loai_van_ban.upper()
            if linh_vuc:
                guess["linh_vuc"] = linh_vuc.lower()
        k = max(1, min(int(k or self.default_k), 10))
        variants, hits, best = self._search(query, k, filters or None, guess)
        exact = self._exact_articles(query, filters.get("source"))
        notes: dict[str, Any] = {}
        if not exact and best < self.weak_score:
            if self.fusion is None and self.retry is not None:
                result = self.retry.search(query, k, filters or None)
                variants, hits, best = result.variants, result.hits, result.best
                notes["ghi_chu"] = RETRIED
            if best < self.weak_score and (self.fusion is not None or self.retry is not None):
                notes |= {"kho_co_the_thieu": True, "ghi_chu": MAYBE_MISSING}
        seen = {c["id"] for c in exact}
        found = exact + [{**_cite(hit.chunk), "score": round(hit.score, 4),
                          "trich": excerpt(hit.chunk.text)}
                         for hit in hits if hit.chunk.id not in seen][:k]
        if self.fusion is None and not notes:
            return found
        return {"bien_the": variants, "ket_qua": found, **notes}

    def _search(self, query: str, k: int, filters: dict[str, Any] | None,
                guess: dict[str, Any]):
        """(variants, hits, best cosine score)."""
        if self.fusion is not None:
            result = self.fusion.search(query, k, filters)
            return result.variants, result.hits, result.best
        vector = self.embedder.embed([query])[0]
        hits = self.chunks.search(vector, k, filters)
        if guess:
            hits = _blend(self.chunks.search(vector, k, guess), hits, k)
        return [], hits, max((h.score for h in hits), default=0.0)

    def _exact_articles(self, query: str, source: str | None) -> list[dict[str, Any]]:
        """'Điều 9 có bị sửa đổi không?': vectors do not match article numbers, so fetch
        that article directly from every legal document (or the one named)."""
        numbers = list(dict.fromkeys(re.findall(r"(?:điều|dieu)\s+(\d+)", fold(query))))[:3]
        if not numbers:
            return []
        docs = [d for d in self.list_documents()
                if d["van_ban"] != d["file"] and (source is None or d["file"] == source)]
        out = []
        for doc in docs:
            for number in numbers:
                chunks = self.chunks.get_section(doc["van_ban"], [f"Điều {number}"])
                if chunks:
                    out.append({**_cite(chunks[0]), "score": 1.0, "khop_so_dieu": True,
                                "trich": excerpt(chunks[0].text)})
        return out

    # ---- 3. get_section --------------------------------------------------------

    def get_section(self, so_hieu: str, path: str) -> dict[str, Any]:
        """Full text of one Điều / Khoản / Điểm / Mục / Phụ lục, with amendment notes."""
        doc = self.resolve(so_hieu)
        labels, point = parse_path(path)
        if not labels:
            raise DocumentError(f"Không hiểu vị trí '{path}'. Ví dụ: 'Điều 12 khoản 2', "
                                "'Phụ lục 02', 'Mục 5.1'.")
        chunks, used, note = self._find(doc["van_ban"], labels, point)
        if not chunks:
            raise DocumentError(f"Không có '{path}' trong {doc['van_ban']} ({doc['ten']}).")
        text, total = [], 0
        for c in chunks:
            if total > MAX_SECTION_CHARS:
                note = (note + " " if note else "") + "Đã cắt bớt vì quá dài; hỏi vị trí nhỏ hơn."
                break
            text.append(c)
            total += len(c.text)
        return {
            "van_ban": doc["van_ban"], "ten": doc["ten"], "vi_tri": " ".join(used),
            "ghi_chu": note,
            "chunks": [{**_cite(c), "noi_dung": strip_breadcrumb(c.text)} for c in text],
        }

    def _find(self, van_ban: str, labels: list[str], point: str | None):
        """Exact match first; if that level has no chunk of its own, return its parent."""
        if point is not None:
            hit = [c for c in self.chunks.get_section(van_ban, labels)
                   if _has_point(c.metadata.get("path", []), point)]
            if hit:
                return hit, [*labels, f"Điểm {point}"], ""
        for depth in range(len(labels), 0, -1):
            chunks = self.chunks.get_section(van_ban, labels[:depth])
            if chunks:
                missing = labels[depth:] + ([f"Điểm {point}"] if point else [])
                note = (f"Không có chunk riêng cho {' '.join(missing)}, trả về cả "
                        f"{' '.join(labels[:depth])}.") if missing else ""
                return chunks, labels[:depth], note
        return [], [], ""

    # ---- 4. get_related --------------------------------------------------------

    def get_related(self, so_hieu: str, path: str) -> dict[str, Any]:
        """Articles of the same document that this section refers to ('theo Điều 12')."""
        section = self.get_section(so_hieu, path)
        own = {m for c in section["chunks"] for m in re.findall(r"Điều (\d+)", c["vi_tri"])}
        refs: list[str] = []
        for c in section["chunks"]:
            body = c["noi_dung"].split("\n", 1)[-1]  # skip the article's own heading
            for m in ARTICLE_REF.finditer(body):
                if OTHER_LAW.match(body, m.end()):
                    continue  # "Điều 5 của Luật số 12/2017/QH14": not this document
                for number in re.findall(r"\d+", m.group(1)):
                    if number not in own and number not in refs:
                        refs.append(number)
        related, missing = [], []
        for number in refs:
            chunks = self.chunks.get_section(section["van_ban"], [f"Điều {number}"])
            if not chunks:
                missing.append(f"Điều {number}")
            elif len(related) < MAX_RELATED:
                related.append({**_cite(chunks[0]), "trich": excerpt(chunks[0].text, 400)})
        out = {"van_ban": section["van_ban"], "vi_tri": section["vi_tri"], "dan_chieu": related}
        if missing:
            out["khong_co_trong_kho"] = missing[:30]
        if not refs:
            out["ghi_chu"] = "Không thấy Điều nào khác của văn bản được dẫn chiếu trong mục này."
        return out


# ---- helpers ---------------------------------------------------------------------

def parse_path(path: str) -> tuple[list[str], str | None]:
    """'điều 12 khoản 2 điểm a' -> (['Điều 12', 'Khoản 2'], 'a'). Accepts no diacritics."""
    text = path.lower()
    folded = fold(path)
    labels: list[str] = []
    if m := re.search(r"phu\s*luc\s*(\d+)", folded):
        labels.append(f"Phụ lục {int(m.group(1)):02d}")
    if m := re.search(r"chuong\s+([ivxlc]+)\b", folded):
        labels.append(f"Chương {m.group(1).upper()}")
    if m := re.search(r"(?:dieu|\bd)\s*(\d+)", folded):
        labels.append(f"Điều {m.group(1)}")
    if m := re.search(r"(?:khoan|\bk)\s*(\d+)", folded):
        labels.append(f"Khoản {m.group(1)}")
    if m := re.search(r"bang\s+trang\s+(\d+)", folded):
        labels.append(f"Bảng trang {m.group(1)}")
    for m in re.finditer(r"muc\s+(\d+(?:\.\d+)*)", folded):
        parts = m.group(1).split(".")
        # "Mục 5.1.3" sits under "Mục 5.1"; plain "Mục 1" is a BLHS sub-chapter
        labels += [f"Mục {'.'.join(parts[:i])}" for i in range(2, len(parts) + 1)] \
            if len(parts) > 1 else [f"Mục {parts[0]}"]
    point = None
    if m := re.search(r"(?:điểm|diem)\s+([a-zđ])\b", text):
        point = m.group(1)
    return labels, point


def _blend(narrow: list[SearchHit], wide: list[SearchHit], k: int) -> list[SearchHit]:
    """Hits inside the guessed type/field + hits from the whole store. The guess leads when it
    holds the best passage; otherwise the two lists alternate. A document whose field was never
    filled in (None matches no filter) is therefore still found."""
    if narrow and wide and narrow[0].score < wide[0].score:
        mixed = [h for pair in zip_longest(wide, narrow) for h in pair if h]
    else:
        mixed = narrow + wide
    first: dict[str, SearchHit] = {}
    for h in mixed:
        first.setdefault(h.chunk.id, h)
    return list(first.values())[:k]


def _has_point(path: list[str], point: str) -> bool:
    """'Điểm b-d' covers b, c, d."""
    for label in path:
        if not label.startswith("Điểm "):
            continue
        span = label[len("Điểm "):].split("-")
        if point in span:
            return True
        if len(span) == 2 and span[0] in LETTERS and span[1] in LETTERS and point in LETTERS:
            lo, hi, p = (LETTERS.index(x) for x in (span[0], span[1], point))
            if lo <= p <= hi:
                return True
    return False


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", fold(text)) if t not in STOPWORDS}


def _match(name: str, wanted: set[str], doc: dict[str, Any]) -> float:
    exact = {fold(str(doc.get(k) or "")) for k in ("van_ban", "file")}
    if fold(name.strip()) in exact:
        return 1.0
    haystack = " ".join(str(doc.get(k) or "") for k in
                        ("van_ban", "ten", "file", "loai_van_ban", "linh_vuc"))
    have = _tokens(haystack) | _tokens(doc["file"].rsplit(".", 1)[0].replace("_", " "))
    overlap = len(wanted & have) / len(wanted)
    ratio = SequenceMatcher(None, fold(name), fold(doc.get("ten") or "")).ratio()
    return max(overlap, ratio)


def _cite(chunk: Chunk) -> dict[str, Any]:
    """What the model needs to cite a chunk: id + human-readable position + warnings."""
    m = chunk.metadata
    out: dict[str, Any] = {
        "id": chunk.id,
        "van_ban": m.get("so_hieu") or m.get("source"),
        "ten": m.get("ten"),
        "vi_tri": " > ".join(m.get("path", [])),
        "tieu_de": m.get("tieu_de"),
    }
    if m.get("sua_doi"):
        out["sua_doi"] = m["sua_doi"]
    if m.get("so_lieu_can_kiem"):
        out["canh_bao"] = ("Bảng đọc từ bản scan (OCR); các số sau chưa chắc chắn, phải nói rõ "
                           "khi dùng: " + "; ".join(map(str, m["so_lieu_can_kiem"]))[:400])
    elif m.get("ocr"):
        out["canh_bao"] = "Nội dung đọc từ bản scan (OCR), số liệu nên đối chiếu bản gốc."
    return out
