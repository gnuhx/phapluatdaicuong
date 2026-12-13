"""prepare(): file -> chunks, free of charge. ingest(): prepare + embed + store."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from src.config.settings import Settings
from src.core.interfaces import DocumentCatalog, Embedder, Stores
from src.core.models import DocumentMeta, IngestResult, PreparedDocument
from src.ingestion import cleaner
from src.ingestion.chunkers import FallbackChunker, LegalChunker, TableChunker, is_legal
from src.ingestion.detect import detect
from src.ingestion.loaders import file_hash, load
from src.ingestion.ocr import OcrEngine

PIPELINE_VERSION = 1  # bump when chunking changes, so unchanged files are re-indexed


def make_ocr(settings: Settings) -> OcrEngine:
    return OcrEngine(settings.tessdata_dir, settings.cache_dir / "ocr")


def prepare(path: Path, settings: Settings, ocr: bool = True,
            meta: DocumentMeta | None = None, id_prefix: str | None = None,
            skip_pages: list[int] | None = None) -> PreparedDocument:
    """`meta` overrides detection (human review); `skip_pages` drops unreadable pages."""
    engine = make_ocr(settings)
    warnings: list[str] = []
    if ocr and not engine.available:
        warnings.append("Chưa cài OCR tiếng Việt (chạy scripts/setup_ocr.sh).")
    doc = load(path, engine if ocr and engine.available else None)
    if skip_pages:
        doc.pages = [p for p in doc.pages if p.number not in skip_pages]
        warnings.append(f"Đã bỏ {len(skip_pages)} trang theo yêu cầu.")
    if doc.pages_needing_ocr:
        warnings.append(
            f"CẦN OCR: {len(doc.pages_needing_ocr)}/{len(doc.pages)} trang là bản scan, "
            "lớp chữ không đọc được."
        )

    lines, dropped = cleaner.clean_pages(doc.pages)
    meta = meta or detect(lines, path.name)
    lines, cut = cleaner.remove_toc(lines)
    dropped += cut
    lines, notes, cut = cleaner.extract_amendments(lines)
    dropped += cut
    if notes:
        dropped += cleaner.strip_footnotes(lines, list(notes))

    prefix = id_prefix or meta.so_hieu or path.name
    short = _short_name(meta)
    tables = TableChunker(settings.max_chars)
    chunks = []
    appendices = []
    if is_legal(lines):
        lines, appendices, main_tables = cleaner.split_appendices(lines, doc.pages)
        if meta.loai_van_ban not in ("BỘ LUẬT", "KHÁC"):
            lines, cut = cleaner.cut_signature(lines)
            dropped += cut
        chunks, cut = LegalChunker(settings.max_chars).chunk(lines, prefix, short, notes)
        dropped += cut
    else:
        main_tables = [(p.number, t) for p in doc.pages for t in p.tables]
        chunks = FallbackChunker(settings.chunk_size, settings.chunk_overlap).chunk(
            lines, prefix, short, doc.kind == "md")
    chunks += tables.chunk(main_tables, prefix, short)
    for app in appendices:
        chunks += tables.chunk(app.tables, prefix, short, app)
        # Text after the tables, e.g. the notes under Phụ lục 03 (captions are short).
        notes_text = [x for x in app.lines if x.page > (min((n for n, _ in app.tables), default=0))]
        body = "\n".join(x.text for x in notes_text).strip()
        if len(body) > 150:
            for c in FallbackChunker(settings.chunk_size, settings.chunk_overlap).chunk(
                    notes_text, f"{prefix}::PL{app.number}", f"{short} > Phụ lục {app.number}",
                    False):
                c.metadata.update({"phu_luc": app.number, "path": [f"Phụ lục {app.number}"],
                                   "tieu_de": app.title})
                chunks.append(c)

    quality = {p.number: p for p in doc.pages}
    seen: dict[str, int] = {}
    for c in chunks:
        seen[c.id] = seen.get(c.id, 0) + 1
        if seen[c.id] > 1:
            c.id = f"{c.id}~{seen[c.id]}"
        page = quality.get(c.metadata.get("page", 1))
        c.metadata |= {
            "source": path.name, "so_hieu": meta.so_hieu, "ten": meta.ten,
            "loai_van_ban": meta.loai_van_ban, "linh_vuc": meta.linh_vuc,
            "con_hieu_luc": meta.con_hieu_luc,
            "ocr": bool(page and page.ocr), "text_quality": page.quality if page else 1.0,
        }
    unsure = sum(len(c.metadata.get("so_lieu_can_kiem", [])) for c in chunks)
    if unsure:
        warnings.append(f"{unsure} số trong bảng đọc chưa chắc chắn, xem cột so_lieu_can_kiem.")
    return PreparedDocument(
        source=path.name, sha256=doc.sha256, meta=meta, chunks=chunks, dropped=dropped,
        warnings=warnings, toc=_toc(chunks), page_count=len(doc.pages),
    )


def _short_name(meta: DocumentMeta) -> str:
    name = " ".join(meta.ten.split())
    if len(name) > 70:
        name = name[:67].rsplit(" ", 1)[0] + "…"
    if meta.so_hieu and meta.so_hieu not in name:
        return f"{name} ({meta.so_hieu})"
    return name


def _toc(chunks) -> list[dict[str, str]]:
    seen, out = set(), []
    for c in chunks:
        m = c.metadata
        key = m.get("dieu") or (m.get("phu_luc") and f"PL{m['phu_luc']}") or m["tieu_de"]
        if key in seen:
            continue
        seen.add(key)
        path = m["path"]
        label = next((p for p in path if p.startswith("Điều")), path[0])
        chuong = next((p for p in path if p.startswith("Chương")), "")
        out.append({"label": label, "title": m["tieu_de"], "chuong": chuong, "chunk_id": c.id})
    return out


def is_unchanged(path: Path, catalog: DocumentCatalog, settings: Settings) -> bool:
    old = catalog.manifest(path.name)
    return bool(old) and (
        old.get("sha256") == file_hash(path)
        and old.get("embed_model") == settings.embed_model
        and old.get("embed_dimensions") == settings.embed_dimensions
        and old.get("pipeline_version") == PIPELINE_VERSION
    )


def ingest(path: Path, stores: Stores, embedder: Embedder, settings: Settings,
           force: bool = False, doc: PreparedDocument | None = None,
           after: Callable[[PreparedDocument], None] | None = None) -> IngestResult:
    """Index one file. Unchanged files cost nothing. `doc` reuses an already reviewed result."""
    if not force and is_unchanged(path, stores.catalog, settings):
        return IngestResult(path.name, "skipped")
    doc = doc or prepare(path, settings)
    if not doc.chunks:
        return IngestResult(path.name, "skipped", warnings=[*doc.warnings, "Không có nội dung."])
    doc = _avoid_collision(doc, stores.catalog)
    before = embedder.tokens_used
    # Embed first: if OpenAI fails, the old version in the database is still intact.
    vectors = embedder.embed([c.text for c in doc.chunks])
    tokens = embedder.tokens_used - before
    stores.ingest_writer.replace_document(doc, vectors, {
        "sha256": doc.sha256, "embed_model": settings.embed_model,
        "embed_dimensions": settings.embed_dimensions, "pipeline_version": PIPELINE_VERSION,
        "chunks": len(doc.chunks), "tokens": tokens,
        "indexed_at": datetime.now(UTC).isoformat(),
    })
    if after:
        after(doc)
    return IngestResult(doc.source, "indexed", len(doc.chunks), tokens, doc.warnings)


def _avoid_collision(doc: PreparedDocument, catalog: DocumentCatalog) -> PreparedDocument:
    """Two files may carry the same so_hieu (a law and its summary): keep their ids apart."""
    so_hieu = doc.meta.so_hieu
    owner = catalog.so_hieu_owner(so_hieu) if so_hieu else None
    if not owner or owner == doc.source:
        return doc
    chunks = [replace(c, id=c.id.replace(so_hieu, f"{so_hieu}@{doc.source}", 1))
              for c in doc.chunks]
    ids = {a.id: b.id for a, b in zip(doc.chunks, chunks, strict=True)}
    toc = [{**t, "chunk_id": ids.get(t["chunk_id"], t["chunk_id"])} for t in doc.toc]
    return replace(doc, chunks=chunks, toc=toc,
                   warnings=[*doc.warnings, f"Số hiệu {so_hieu} trùng với file {owner}."])
