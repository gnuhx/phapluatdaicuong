"""Bring a law found on the web into the store (Sprint 7 card 4, D-034).

Only the original file from an official (state) site is accepted: the page itself when it is a
PDF, or a PDF linked from it (vbpl.vn links "Văn bản gốc" this way). A lawyer's blog or the HTML
text of a page is never imported. The file goes to data/raw and then through the normal ingest
flow with its 3 human checkpoints; nothing here embeds or writes to the database.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from src.domain.errors import DocumentError
from src.domain.ports import SourceFiles, WebFetcher
from src.domain.web import FetchedFile, file_links, is_pdf, is_preferred, safe_filename

MAX_BYTES = 30 * 1024 * 1024  # BLDS 2015 as a scan is ~10 MB
MAX_LINKS = 4  # linked files tried per page


@dataclass
class ImportedFile:
    name: str  # file name in data/raw (what the ingest flow and `source` use)
    page_url: str  # the answer's source
    file_url: str  # the PDF actually downloaded
    existed: bool = False  # same bytes were already in data/raw


def download_original(page_url: str, fetcher: WebFetcher, files: SourceFiles,
                      preferred: list[str], max_bytes: int = MAX_BYTES) -> ImportedFile:
    """Find and save the original PDF behind `page_url`. Raises DocumentError (Vietnamese)."""
    if not is_preferred(page_url, preferred):
        raise DocumentError("Chỉ nạp được văn bản từ trang nhà nước (" + ", ".join(preferred)
                            + "). Trang này chỉ dùng để tham khảo.")
    page = fetcher.fetch(page_url, max_bytes)
    found = page if is_pdf(page.body) else _linked_pdf(page, fetcher, preferred, max_bytes)
    return _save(found, page_url, files)


def _linked_pdf(page: FetchedFile, fetcher: WebFetcher, preferred: list[str],
                max_bytes: int) -> FetchedFile:
    links = [u for u in file_links(page.body.decode("utf-8", "ignore"), page.url)
             if is_preferred(u, preferred)]
    pdfs = [u for u in links if u.lower().split("?")[0].endswith(".pdf")]
    for url in pdfs[:MAX_LINKS]:
        got = fetcher.fetch(url, max_bytes)
        if is_pdf(got.body):
            return got
    if links and not pdfs:
        raise DocumentError("Trang chỉ có bản Word (.doc/.docx) của văn bản; hệ thống mới đọc "
                            "được PDF. Tải về, lưu thành PDF rồi nạp ở tab ⬆️ Nạp tài liệu.")
    raise DocumentError("Không tìm thấy file gốc (PDF) trên trang này. Mở trang, tải bản gốc "
                        "về rồi nạp ở tab ⬆️ Nạp tài liệu. Không nạp bản HTML của trang.")


def _save(found: FetchedFile, page_url: str, files: SourceFiles) -> ImportedFile:
    name = safe_filename(found.url)
    digest = hashlib.sha256(found.body).hexdigest()[:8]
    if files.exists(name):  # never overwrite an original that may already be indexed
        name = f"{Path(name).stem}-{digest}.pdf"
        if files.exists(name):  # same name + same hash: this exact file is already here
            return ImportedFile(name, page_url, found.url, existed=True)
    return ImportedFile(Path(files.save(name, found.body)).name, page_url, found.url)
