"""Recognise what a document is (type, number, date, issuer) from its first lines."""

from __future__ import annotations

import re
from datetime import date

from src.core.models import DocumentMeta, Line
from src.ingestion.quality import fold

TYPES = [("bo luat", "BỘ LUẬT"), ("luat", "LUẬT"), ("nghi dinh", "NGHỊ ĐỊNH"),
         ("thong tu", "THÔNG TƯ"), ("quyet dinh", "QUYẾT ĐỊNH")]
FIELDS = [("quy hoach", "quy hoạch"), ("hinh su", "hình sự"), ("lao dong", "lao động"),
          ("an toan thong tin", "an toàn thông tin"), ("nhan vien", "nhân sự nội bộ"),
          ("cau hoi thuong gap", "nhân sự nội bộ")]

_SO_HIEU = re.compile(r"\b\d{1,5}/(?:\d{4}/)?(?:QH\d+|[A-ZĐ]{2,}(?:-[A-ZĐ]{2,})*)\b")
_NGAY = re.compile(r"ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})", re.I)
_CAN_CU = re.compile(r"^can cu|^theo de nghi")


def detect(lines: list[Line], source: str) -> DocumentMeta:
    head = [x.text.strip().lstrip("#> ").strip() for x in lines[:80] if x.text.strip()][:40]
    # Legal citations ("Căn cứ Luật ...") mention other documents: ignore them.
    own = [t for t in head if not _CAN_CU.match(fold(t))]
    loai = _type(own)
    ten = _title(own, loai, source)
    so_hieu = _number(own, lines, ten, loai)
    return DocumentMeta(
        ten=ten, loai_van_ban=loai, so_hieu=so_hieu,
        ngay_ban_hanh=_date(own) if loai != "KHÁC" else None,
        co_quan=_issuer(so_hieu, own, ten), linh_vuc=_field(ten, own),
    )


def _type(head: list[str]) -> str:
    for text in head[:15]:
        folded = fold(text).removeprefix("tom tat ")
        for key, label in TYPES:
            if re.match(rf"{key}\b", folded):
                return label
    return "KHÁC"


def _title(head: list[str], loai: str, source: str) -> str:
    if not head:
        return source
    if loai in ("QUYẾT ĐỊNH", "NGHỊ ĐỊNH", "THÔNG TƯ"):
        key = fold(loai)
        for i, text in enumerate(head):
            if fold(text).rstrip(":") == key:
                parts = []
                for nxt in head[i + 1:i + 5]:
                    if re.match(r"^(ma so|can cu|uy ban|phg|so[:\s])", fold(nxt)):
                        break
                    parts.append(nxt)
                return " ".join(parts) or text
    title = head[0]
    if title.isupper() and len(head) > 1 and head[1].isupper() and len(head[1]) < 15:
        title += " " + head[1]
    return title


def _number(head: list[str], lines: list[Line], ten: str, loai: str) -> str | None:
    if loai == "KHÁC":
        return None
    for text in head:
        if re.match(r"^s[oố6]\s*[:.]", text, re.I) and (m := _find_number(text)):
            return m
    for text in head[:10]:
        if m := _find_number(text):
            return m
    # e.g. the body says "Bộ luật Hình sự số 100/2015/QH13"
    name = re.split(r"\s*(?:\d{4}|\(|–|-)", ten)[0].strip()
    body = " ".join(x.text for x in lines)
    if len(name) > 6:
        m = re.search(re.escape(name) + r"\s+số\s+(" + _SO_HIEU.pattern[2:] + ")", body, re.I)
        if m:
            return m.group(1).upper()
    return None


def _find_number(text: str) -> str | None:
    text = re.sub(r"/QD-", "/QĐ-", text.replace("ND-CP", "NĐ-CP"))  # OCR without accents
    m = _SO_HIEU.search(text)
    return m.group(0) if m else None


def _date(head: list[str]) -> str | None:
    for text in head:
        if m := _NGAY.search(text):
            try:
                return date(int(m[3]), int(m[2]), int(m[1])).isoformat()
            except ValueError:
                return None
    return None


def _issuer(so_hieu: str | None, head: list[str], ten: str) -> str | None:
    if not so_hieu:
        return None
    if "/QH" in so_hieu:
        return "Quốc hội"
    if so_hieu.endswith("NĐ-CP"):
        return "Chính phủ"
    if "UBND" in so_hieu:
        # The title is lowercase and OCRs better than the all-caps letterhead.
        if m := re.search(r"(?:tỉnh|thành phố)(?:\s+[A-ZĐ][a-zà-ỹ]+)+", ten):
            return f"UBND {m.group(0)}"
        for text in head:
            if m := re.search(r"\b(?:T[ÍỈ]NH|THÀNH PHỐ)\s+([A-ZÀ-Ỹ ]+?)(?=\s+Độc|$)", text):
                return f"UBND {m.group(0).title().replace('Tính', 'Tỉnh')}"
        return "Ủy ban nhân dân"
    return None


def _field(ten: str, head: list[str]) -> str | None:
    for hay in (fold(ten), fold(" ".join(head[:5]))):
        for key, label in FIELDS:
            if key in hay:
                return label
    return None
