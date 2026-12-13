"""OCR for scanned pages, including ruled tables.

- Only the scan image itself is read: overlays added later (logo, "fanpage ..." watermark)
  never reach OCR, and red ink (stamps) is painted white.
- Table cells are found from the ruling lines and read one by one.
- Numbers are voted on by several readers (Tesseract twice + the PDF's own hidden text
  layer, whose digits are good even when its accents are not). Disagreements are flagged.
- Results are cached by image hash: a page takes several seconds.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import cv2
import numpy as np
import pymupdf

from src.domain.legal.tables import NUMBER
from src.domain.models import Cell
from src.infrastructure.documents.text_layout import Char, TextLine, chars_in_rect, page_chars

CACHE_VERSION = 8  # bump when anything below changes
SCALE = 1.5  # 200 dpi scans -> 300 dpi
PX = tuple[int, int, int, int]

_LOOKALIKE = str.maketrans({"t": "1", "l": "1", "I": "1", "|": "1", "J": "1", "O": "0", "o": "0",
                            "ó": "6", "Ó": "6", "s": "5", "S": "5", "Ï": "1"})


class OcrUnavailable(RuntimeError):
    """tesserocr or the Vietnamese language data is missing."""


class OcrEngine:
    def __init__(self, tessdata: Path, cache_dir: Path, language: str = "vie"):
        self.tessdata, self.cache_dir, self.language = tessdata, cache_dir, language
        self._apis: dict[str, object] = {}

    @property
    def available(self) -> bool:
        try:
            import tesserocr  # noqa: F401
        except ImportError:
            return False
        return (self.tessdata / f"{self.language}.traineddata").exists()

    def _cache_file(self, img: np.ndarray) -> Path:
        key = hashlib.sha256(img.tobytes() + f"{CACHE_VERSION}{self.language}".encode()).hexdigest()
        return self.cache_dir / f"{key[:32]}.json"

    def cache_path(self, page: pymupdf.Page) -> Path:
        """Where the OCR result of this page is (or would be) cached: keyed by the image."""
        return self._cache_file(page_image(page))

    def read(self, page: pymupdf.Page) -> tuple[list[TextLine], list[list[Cell]]]:
        img = page_image(page)
        cache = self._cache_file(img)
        if cache.exists():
            data = json.loads(cache.read_text(encoding="utf-8"))
            return ([TextLine(**x) for x in data["lines"]],
                    [[Cell(tuple(c["rect"]), c["text"], c["unsure"]) for c in t]
                     for t in data["tables"]])
        if not self.available:
            raise OcrUnavailable(
                f"Chưa cài OCR tiếng Việt ({self.tessdata}/{self.language}.traineddata). "
                "Chạy: bash scripts/setup_ocr.sh"
            )
        lines, tables = self._run(img, page)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"lines": [asdict(x) for x in lines],
                                     "tables": [[asdict(c) for c in t] for t in tables]},
                                    ensure_ascii=False), encoding="utf-8")
        return lines, tables

    def _run(self, img: np.ndarray, page: pymupdf.Page):
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        gray = cv2.resize(gray, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_CUBIC)
        ink = cv2.threshold(gray, 170, 255, cv2.THRESH_BINARY_INV)[1]
        sx, sy = page.rect.width / gray.shape[1], page.rect.height / gray.shape[0]
        hidden = page_chars(page)
        tables = []
        body = gray.copy()
        for cells_px in find_tables(ink):
            cells = [self._cell(gray, ink, px, hidden, sx, sy) for px in cells_px]
            tables.append(cells)
            x0, y0 = min(c[0] for c in cells_px), min(c[1] for c in cells_px)
            x1, y1 = max(c[2] for c in cells_px), max(c[3] for c in cells_px)
            body[max(0, y0 - 8):y1 + 8, max(0, x0 - 8):x1 + 8] = 255
        return self._lines(body, sx, sy), tables

    def _lines(self, gray: np.ndarray, sx: float, sy: float) -> list[TextLine]:
        import tesserocr

        api = self._api("page")
        self._set(api, gray)
        api.Recognize()
        out = []
        for item in tesserocr.iterate_level(api.GetIterator(), tesserocr.RIL.TEXTLINE):
            try:
                text = " ".join((item.GetUTF8Text(tesserocr.RIL.TEXTLINE) or "").split())
            except RuntimeError:
                continue
            box = item.BoundingBox(tesserocr.RIL.TEXTLINE)
            if not text or not box or item.Confidence(tesserocr.RIL.TEXTLINE) < 30:
                continue
            # Regular line height: image height / ~48 lines; keeps paragraph gaps comparable.
            out.append(TextLine(text, box[3] * sy, 13.0))
        return out

    def _cell(self, gray, ink, px: PX, hidden: list[Char], sx: float, sy: float) -> Cell:
        x0, y0, x1, y1 = px
        rect = (x0 * sx, y0 * sy, x1 * sx, y1 * sy)
        m = 6
        if cv2.countNonZero(ink[y0 + m:y1 - m, x0 + m:x1 - m]) < 40:
            return Cell(rect, "")
        crop = gray[y0 + m:y1 - m, x0 + m:x1 - m]
        text = self._read(crop, "block", 1.4)
        layer = chars_in_rect(hidden, rect)
        readings = [text, layer]
        if any(as_number(t) and "," in as_number(t) for t in readings) or _mostly_digits(text):
            tess = [text, self._read(crop, "digits", 2.2), self._read(crop, "digits", 1.0)]
            value, unsure = vote(layer, tess)
            if value:
                return Cell(rect, value, unsure)
        if re.fullmatch(r"[IlH|1]{1,4}", layer) and len(text) <= 3 and not as_number(text):
            # Roman numerals are hopeless for OCR but fine in the text layer.
            return Cell(rect, re.sub(r"[l|1]", "I", layer))
        if len(text) <= 2 and as_number(layer) and not as_number(text):
            text = layer
        return Cell(rect, text)

    def _read(self, crop: np.ndarray, mode: str, scale: float) -> str:
        crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        crop = cv2.copyMakeBorder(crop, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
        api = self._api(mode)
        self._set(api, crop)
        return " ".join(api.GetUTF8Text().split())

    def _set(self, api, gray: np.ndarray) -> None:
        from PIL import Image

        api.SetImage(Image.fromarray(gray))
        api.SetSourceResolution(300)

    def _api(self, mode: str):
        if mode not in self._apis:
            import tesserocr

            psm = {"page": tesserocr.PSM.AUTO, "block": tesserocr.PSM.SINGLE_BLOCK,
                   "digits": tesserocr.PSM.SINGLE_LINE}[mode]
            api = tesserocr.PyTessBaseAPI(path=str(self.tessdata), lang=self.language, psm=psm)
            if mode == "digits":
                api.SetVariable("tessedit_char_whitelist", "0123456789.,")
            self._apis[mode] = api
        return self._apis[mode]


def as_number(raw: str) -> str | None:
    """Normalise one OCR reading to Vietnamese format (1.234,56), or None if not a number."""
    if sum(c.isdigit() for c in raw) < max(1, len(raw.replace(" ", "")) // 2):
        return None
    text = raw.replace(" ", "").strip("][|").translate(_LOOKALIKE).strip(".,;:'’")
    text = re.sub(r"[,.]{2,}", ",", text)
    text = re.sub(r"\.(\d{2})$", r",\1", text)  # "687.37" is a comma misread as a dot
    text = re.sub(r"^0(\d{2})$", r"0,\1", text)  # "052" lost its comma
    return text if NUMBER.match(text) else None


def vote(layer: str, readings: list[str]) -> tuple[str, str]:
    """Choose a number. Returns (value, unsure); `unsure` lists the rivals, "" when confident.

    Tesseract readings share the same weaknesses, so agreement with the independent hidden
    text layer is what counts. When they clash the layer wins (its digits proved better on
    real scans) but the cell is flagged for a human to check.
    """
    hidden = as_number(layer)
    votes = Counter(n for n in map(as_number, readings) if n)
    if hidden and votes[hidden]:
        return hidden, ""
    if not hidden and not votes:
        return "", ""
    top = votes.most_common(1)[0][0] if votes else ""
    with_comma = [n for n in [hidden, *(n for n, _ in votes.most_common())] if n and "," in n]
    best = with_comma[0] if with_comma else (hidden or top)
    if not hidden and votes[best] >= 2 and len(votes) == 1:
        return best, ""
    rivals = [n for n in dict.fromkeys([hidden, *votes]) if n and n != best]
    if len(best) <= 2:  # row numbers: not worth a warning
        return best, ""
    return best, " / ".join([best, *rivals]) if rivals else f"{best} (chỉ 1 lần đọc được)"


def _mostly_digits(text: str) -> bool:
    compact = text.replace(" ", "")
    return bool(compact) and sum(c.isdigit() for c in compact) / len(compact) > 0.5


def page_image(page: pymupdf.Page) -> np.ndarray:
    """RGB array of the scan itself, with red/pink stamp ink removed."""
    scans = [i for i in page.get_images() if i[8] == "DCTDecode" and i[2] * i[3] > 500_000]
    upright = [i for i in scans
               if (i[2] < i[3]) == (page.rect.width < page.rect.height) and page.rotation == 0]
    if upright:
        pix = pymupdf.Pixmap(page.parent, max(upright, key=lambda i: i[2] * i[3])[0])
    else:
        pix = page.get_pixmap(dpi=200)
    if pix.alpha:
        pix = pymupdf.Pixmap(pix, 0)
    if pix.n != 3:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    img = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, 3).copy()
    r, g, b = (img[:, :, i].astype(int) for i in range(3))
    img[(r - g > 35) & (r - b > 20)] = 255
    return img


def find_tables(ink: np.ndarray) -> list[list[PX]]:
    """Ruled tables as lists of cell rectangles (pixels): cells are holes in the line mask."""
    h_lines = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, 90), np.uint8))
    v_lines = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((55, 1), np.uint8))
    grid = cv2.dilate(h_lines | v_lines, np.ones((5, 5), np.uint8))
    grid = cv2.morphologyEx(grid, cv2.MORPH_CLOSE, np.ones((21, 21), np.uint8))
    contours, hierarchy = cv2.findContours(grid, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    tables: list[list[PX]] = []
    for idx, contour in enumerate(contours):
        if hierarchy[0][idx][3] != -1:
            continue
        _, _, w, h = cv2.boundingRect(contour)
        if w < ink.shape[1] * 0.3 or h < 60:
            continue
        cells = []
        child = hierarchy[0][idx][2]
        while child != -1:
            cx, cy, cw, ch = cv2.boundingRect(contours[child])
            if cw > 25 and ch > 25:
                cells.append((cx, cy, cx + cw, cy + ch))
            child = hierarchy[0][child][0]
        if len(cells) >= 4:
            tables.append(sorted(cells, key=lambda c: (c[1], c[0])))
    return sorted(tables, key=lambda t: t[0][1])
