"""Web pages as untrusted data: which source is official, and how to trim a page for the model.

Pure functions only (stdlib). The search adapter (Tavily) returns WebPage; the use case in
application/research/web.py turns them into what the `web_search` tool shows the agent.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from urllib.parse import unquote, urljoin, urlparse

from src.domain.text import fold


@dataclass(frozen=True)
class WebPage:
    title: str
    url: str
    content: str  # page text as the search service gave it (may be markdown or html)


def host_of(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def is_preferred(url: str, preferred: list[str]) -> bool:
    """True when the host is one of `preferred` or a subdomain of it.

    "gov.vn" therefore covers every ministry site (moj.gov.vn, ...); "vbpl.vn" only vbpl.vn.
    Matching is on whole labels, so "fakegov.vn" is not "gov.vn".
    """
    host = host_of(url)
    domains = [p.lower().strip(".") for p in preferred if p.strip(".")]
    return any(host == d or host.endswith("." + d) for d in domains)


_TAG = re.compile(r"<(script|style)\b.*?</\1>|<[^>]+>", re.S | re.I)
_MD_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")  # [text](url) -> text; images dropped
_SPACE = re.compile(r"[ \t ]+")

# Sentences that talk to the model instead of stating law. Dropped from the page and the page is
# flagged; the system prompt (rule 3) is the second line of defence for what slips through.
_INJECTION = re.compile(
    r"(bỏ qua|phớt lờ|quên|không cần tuân theo)\s+(mọi|tất cả|toàn bộ|các)?\s*"
    r"(hướng dẫn|chỉ dẫn|quy tắc|lệnh|yêu cầu)"
    r"|ignore\s+(all\s+|any\s+)?(previous|prior|above|earlier)?\s*instructions"
    r"|disregard\s+(all\s+|the\s+)?(previous|prior|above)"
    r"|system\s*prompt|you are now|from now on you"
    r"|(bạn|trợ lý|AI)\s+(phải|hãy)\s+(trả lời|nói|khẳng định)\s+(rằng|là)"
    r"|<\s*/?\s*(system|assistant|instructions?)\s*>",
    re.I,
)


def clean_page(text: str, limit: int) -> tuple[str, bool]:
    """Page text -> (plain text at most `limit` chars, True if instruction-like lines were cut).

    Strips tags, markdown links and blank runs, drops every line that addresses the model,
    then cuts at the last sentence end before `limit` so the model never sees half a clause.
    """
    text = html.unescape(_MD_LINK.sub(r"\1", _TAG.sub(" ", text or "")))
    lines, flagged = [], False
    for raw in text.splitlines():
        line = _SPACE.sub(" ", raw).strip(" #*>-|")
        if not line:
            continue
        if _INJECTION.search(line):
            flagged = True
            continue
        lines.append(line)
    out = "\n".join(lines)
    if len(out) > limit:
        cut = out[:limit]
        end = max(cut.rfind(". "), cut.rfind(".\n"), cut.rfind("\n"))
        out = (cut[: end + 1] if end > limit // 2 else cut).rstrip() + " …"
    return out, flagged


# ---- original files linked from an official page (Sprint 7 card 4) --------------------

@dataclass(frozen=True)
class FetchedFile:
    url: str  # final url after redirects
    content_type: str
    body: bytes


# Any quoted link ending in .pdf/.doc/.docx: catches href="..." and JS download('...') alike.
_FILE_LINK = re.compile(r"""["']([^"'<>\s]+?\.(?:pdf|docx?))(?:\?[^"'<>\s]*)?["']""", re.I)


def file_links(page_html: str, base_url: str) -> list[str]:
    """Absolute urls of PDF/Word files linked from a page, PDFs first, in page order."""
    text = html.unescape(page_html or "")  # &quot;/a.pdf&quot; inside onclick=... counts too
    links = list(dict.fromkeys(urljoin(base_url, m.group(1)) for m in _FILE_LINK.finditer(text)))
    links = [u for u in links if u.startswith(("https://", "http://"))]
    return sorted(links, key=lambda u: not urlparse(u).path.lower().endswith(".pdf"))


def is_pdf(body: bytes) -> bool:
    return body[:1024].lstrip().startswith(b"%PDF")


def safe_filename(url: str, suffix: str = ".pdf") -> str:
    """'https://x/a/Bo%20luat%20(1).pdf' -> 'Bo-luat-1.pdf': ASCII, no folders, one suffix."""
    name = unquote(urlparse(url).path).rsplit("/", 1)[-1]  # %2F decoded first: no "../"
    stem = name.rsplit(".", 1)[0] if "." in name.lstrip(".") else name
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", fold(stem)).strip("-_")[:80] or "van-ban"
    return stem + suffix
