"""Download one url with httpx: size cap, and redirects followed only to allowed hosts.

Redirects are followed by hand so every hop is checked: an official page must not be able to
bounce the server to an internal address (SSRF) or to an unofficial site.
"""

from __future__ import annotations

from collections.abc import Callable

import httpx

from src.domain.errors import DocumentError
from src.domain.web import FetchedFile

MAX_REDIRECTS = 3
USER_AGENT = "Mozilla/5.0 (compatible; legal-assistant/1.0)"


class HttpFetcher:
    def __init__(self, allowed: Callable[[str], bool], timeout: float = 30.0,
                 client: httpx.Client | None = None):
        self._allowed = allowed
        self._timeout = timeout
        self._client = client or httpx.Client(headers={"User-Agent": USER_AGENT})

    def fetch(self, url: str, max_bytes: int) -> FetchedFile:
        for _ in range(MAX_REDIRECTS + 1):
            if not url.startswith(("https://", "http://")) or not self._allowed(url):
                raise DocumentError(f"Không tải từ địa chỉ ngoài danh sách nguồn nhà nước: {url}")
            with self._client.stream("GET", url, timeout=self._timeout,
                                     follow_redirects=False) as resp:
                if resp.is_redirect:
                    url = str(resp.url.join(resp.headers.get("location", "")))
                    continue
                resp.raise_for_status()
                body = bytearray()
                for part in resp.iter_bytes():
                    body += part
                    if len(body) > max_bytes:
                        raise DocumentError(f"File lớn hơn {max_bytes // 1_000_000} MB, "
                                            "không tải.")
                return FetchedFile(str(resp.url), resp.headers.get("content-type", ""),
                                   bytes(body))
        raise DocumentError("Trang chuyển hướng quá nhiều lần.")
