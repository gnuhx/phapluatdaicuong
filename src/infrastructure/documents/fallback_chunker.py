"""Chunker for documents that are not laws, built on langchain_text_splitters."""

from __future__ import annotations

from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from src.domain.models import Chunk, Line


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
