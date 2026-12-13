"""Original files on disk (data/raw) and the OCR cache derived from them.

Deleting a file also writes its name to `data/raw/.deleted`: infra/aws/s3-sync.sh reads that
list and removes the S3 copy, otherwise the next `pull` at boot would bring the file back.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf

from src.infrastructure.documents.ocr import OcrEngine

TOMBSTONES = ".deleted"


class LocalSourceFiles:
    def __init__(self, data_dir: Path, ocr: OcrEngine):
        self.data_dir, self.ocr = data_dir, ocr

    def delete(self, source: str) -> list[str]:
        """Remove the file and its OCR cache; returns what was removed. Missing: no error."""
        name = Path(source).name  # never leave the data folder
        path = self.data_dir / name
        removed: list[str] = []
        if path.is_file():
            if path.suffix.lower() == ".pdf":
                removed += self._drop_ocr_cache(path)
            path.unlink()
            removed.append(str(path))
        self.data_dir.mkdir(parents=True, exist_ok=True)
        with (self.data_dir / TOMBSTONES).open("a", encoding="utf-8") as f:
            f.write(name + "\n")  # S3 may hold it even if the local copy is already gone
        return removed

    def exists(self, name: str) -> bool:
        return (self.data_dir / Path(name).name).is_file()

    def save(self, name: str, data: bytes) -> str:
        """Write a new file into data/raw. Never overwrites: callers pick a free name."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        path = self.data_dir / Path(name).name  # never leave the data folder
        with path.open("xb") as f:  # "x": fail instead of replacing an indexed original
            f.write(data)
        return str(path)

    def _drop_ocr_cache(self, path: Path) -> list[str]:
        removed = []
        try:
            with pymupdf.open(path) as pdf:
                for page in pdf:
                    cache = self.ocr.cache_path(page)
                    if cache.exists():
                        cache.unlink()
                        removed.append(str(cache))
        except (pymupdf.FileDataError, RuntimeError):
            pass  # unreadable PDF: nothing was cached for it
        return removed
