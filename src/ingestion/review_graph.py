"""Ingest as a LangGraph workflow with three human checkpoints.

    detect -> (1) review_meta -> (2) review_quality -> chunk -> propose_groups
    -> (3) review_groups -> index

Everything rule-based runs by itself. A person is asked only where one mistake would
spoil the whole system. With auto=True nothing is asked. State is checkpointed per
thread_id, so `graph.invoke(Command(resume=...), config)` continues after a pause.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, TypedDict

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from src.config.settings import Settings
from src.core.interfaces import Embedder, Stores
from src.core.models import DocumentMeta, PreparedDocument
from src.ingestion.groups import propose_groups, unique, unknown
from src.ingestion.loaders import load
from src.ingestion.pipeline import ingest, is_unchanged, make_ocr, prepare
from src.ingestion.suggestions import suggest

log = logging.getLogger(__name__)


@dataclass
class IngestDeps:
    """stores/embedder/llm may be None: the graph then stops after chunking (preview)."""

    settings: Settings
    stores: Stores | None = None
    embedder: Embedder | None = None
    llm: BaseChatModel | None = None


class IngestState(TypedDict, total=False):
    path: str
    auto: bool
    force: bool
    meta: dict[str, Any]
    bad_pages: list[int]
    total_pages: int
    proposed: list[str]
    ocr_choice: str  # ocr | skip | cancel
    status: str  # skipped | cancelled | preview | indexed
    chunks: int
    tokens: int
    warnings: list[str]


def build_ingest_graph(deps: IngestDeps, checkpointer: BaseCheckpointSaver | None = None):
    settings = deps.settings

    def reviewed(step: str, state: IngestState, before: Any, after: Any) -> None:
        """Remember what the reviewer changed."""
        entry = {"source": Path(state["path"]).name, "step": step, "before": before,
                 "after": after, "changed": before != after}
        log.info("review %s", entry)
        if deps.stores:
            deps.stores.taxonomy_repo.log_review(entry)

    def detect_node(state: IngestState) -> dict:
        path = Path(state["path"])
        if (deps.stores and not state.get("force")
                and is_unchanged(path, deps.stores.catalog, settings)):
            return {"status": "skipped"}
        raw = load(path)  # text layer only, to see which pages are unreadable
        # Detection on OCR text when possible: the bad text layer would mislead it.
        doc = prepare(path, settings)
        return {"meta": asdict(doc.meta), "bad_pages": raw.pages_needing_ocr,
                "total_pages": len(raw.pages)}

    def review_meta(state: IngestState) -> dict:
        if state.get("auto"):
            return {}
        answer = interrupt({"step": "meta", "title": "① Kiểm tra thông tin văn bản",
                            "meta": state["meta"]})
        meta = {**state["meta"], **(answer or {}).get("meta", {})}
        reviewed("meta", state, state["meta"], meta)
        return {"meta": meta}

    def review_quality(state: IngestState) -> dict:
        bad = state.get("bad_pages") or []
        if not bad:
            return {"ocr_choice": "ocr"}
        can_ocr = make_ocr(settings).available
        default = "ocr" if can_ocr else "skip"
        if state.get("auto"):
            return {"ocr_choice": default}
        answer = interrupt({
            "step": "quality", "title": "② Trang không đọc được chữ", "bad_pages": bad,
            "total_pages": state["total_pages"], "can_ocr": can_ocr,
            "message": f"{len(bad)}/{state['total_pages']} trang cần OCR.",
        })
        choice = (answer or {}).get("choice", default)
        reviewed("quality", state, default, choice)
        return {"ocr_choice": choice} | ({"status": "cancelled"} if choice == "cancel" else {})

    def build(state: IngestState) -> PreparedDocument:
        skip = state["bad_pages"] if state["ocr_choice"] == "skip" else None
        return prepare(Path(state["path"]), settings, meta=DocumentMeta(**state["meta"]),
                       skip_pages=skip)

    def chunk_node(state: IngestState) -> dict:
        doc = build(state)
        out: dict = {"chunks": len(doc.chunks), "warnings": doc.warnings}
        if not deps.stores or not deps.embedder:
            out["status"] = "preview"
        return out

    def propose_node(state: IngestState) -> dict:
        # Separate from review_groups: interrupt() re-runs its node, which would pay twice.
        loai = state["meta"]["loai_van_ban"]
        if not deps.llm or loai == "KHÁC":
            return {"proposed": []}
        taxonomy = deps.stores.taxonomy_repo
        existing = taxonomy.groups(loai)
        found = propose_groups(build(state), deps.llm, existing or [])
        if existing is not None:
            # Approved once per document type. New names only go to the waiting list.
            if new := unknown(found, existing):
                taxonomy.add_pending_groups(loai, new, Path(state["path"]).name)
            return {"proposed": []}
        return {"proposed": found}

    def review_groups(state: IngestState) -> dict:
        proposed = state.get("proposed")
        if not proposed:
            return {}
        loai = state["meta"]["loai_van_ban"]
        if state.get("auto"):
            deps.stores.taxonomy_repo.save_groups(loai, proposed)
            return {}
        answer = interrupt({"step": "groups", "loai_van_ban": loai, "groups": proposed,
                            "title": f"③ Nhóm đối tượng cho loại văn bản {loai}"})
        approved = unique((answer or {}).get("groups", proposed))
        reviewed("groups", state, proposed, approved)
        deps.stores.taxonomy_repo.save_groups(loai, approved)
        return {}

    def index_node(state: IngestState) -> dict:
        doc = build(state)
        result = ingest(Path(state["path"]), deps.stores, deps.embedder, settings, force=True,
                        doc=doc)
        warnings = list(result.warnings)
        if deps.llm:
            try:
                found = suggest(doc, deps.llm, deps.embedder, deps.stores.chunk_store,
                                settings.suggestion_min_score)
                deps.stores.catalog.save_suggestions(doc.source, found)
            except Exception as exc:  # suggestions are optional, never fail the ingest
                log.exception("suggestions failed")
                warnings.append(f"Không sinh được câu gợi ý: {type(exc).__name__}")
        return {"status": result.status, "chunks": result.chunks, "tokens": result.tokens,
                "warnings": warnings}

    def unless_done(next_node: str):
        return lambda state: END if state.get("status") else next_node

    graph = StateGraph(IngestState)
    for name, node in [("detect", detect_node), ("review_meta", review_meta),
                       ("review_quality", review_quality), ("chunk", chunk_node),
                       ("propose_groups", propose_node), ("review_groups", review_groups),
                       ("index", index_node)]:
        graph.add_node(name, node)
    graph.add_edge(START, "detect")
    graph.add_conditional_edges("detect", unless_done("review_meta"), ["review_meta", END])
    graph.add_edge("review_meta", "review_quality")
    graph.add_conditional_edges("review_quality", unless_done("chunk"), ["chunk", END])
    graph.add_conditional_edges("chunk", unless_done("propose_groups"), ["propose_groups", END])
    graph.add_edge("propose_groups", "review_groups")
    graph.add_edge("review_groups", "index")
    graph.add_edge("index", END)
    return graph.compile(checkpointer=checkpointer or InMemorySaver())


def make_deps(settings: Settings, preview: bool = False) -> IngestDeps:
    """Wire the real adapters. Raises MissingConfig if .env is incomplete."""
    if preview:
        return IngestDeps(settings)
    from src.bootstrap import connect_stores
    from src.ingestion.embedder import BatchEmbedder
    from src.llm.factory import get_embeddings, get_llm

    embedder = BatchEmbedder(get_embeddings(settings), settings.embed_batch_size)
    llm = get_llm(settings)
    return IngestDeps(settings, connect_stores(settings, ensure_indexes=True), embedder, llm)
