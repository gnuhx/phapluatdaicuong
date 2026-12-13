"""DocumentReader adapter: pymupdf text layer, plus Tesseract OCR when it is installed."""

from __future__ import annotations

from functools import cached_property
from pathlib import Path

from src.domain.models import LoadedDocument
from src.infrastructure.documents import loaders
from src.infrastructure.documents.ocr import OcrEngine


class FileReader:
    def __init__(self, tessdata_dir: Path | None, cache_dir: Path):
        self.tessdata_dir, self.cache_dir = tessdata_dir, cache_dir

    @cached_property
    def engine(self) -> OcrEngine:
        return OcrEngine(self.tessdata_dir, self.cache_dir / "ocr")

    @property
    def ocr_available(self) -> bool:
        return self.engine.available

    def load(self, path: Path, ocr: bool = True) -> LoadedDocument:
        """With `ocr` and Tesseract present, unreadable pages are OCR-ed; else only flagged."""
        return loaders.load(path, self.engine if ocr and self.engine.available else None)

    def file_hash(self, path: Path) -> str:
        return loaders.file_hash(path)
