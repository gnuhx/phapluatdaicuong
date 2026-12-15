"""Composition root (≈ Program.cs): the only module in src/ that creates concrete adapters.

app/, scripts/ and mcp_server/ get every adapter from here, never from src/infrastructure:
- MongoDB stores (`connect_stores`), file reader + OCR, fallback chunker;
- ingestion use cases with their adapters filled in (`prepare`, `ingest`, `make_deps`);
- the answering agent: tools from MCP or local DocumentService, Fusion RAG on or off,
  single agent (ReAct) or multi-agent (Researcher -> Writer).

Heavy adapters (LangGraph, OpenAI, pymupdf, OpenCV) are imported inside the functions so
`scripts/x.py --help` and the Streamlit pages start fast.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from src.domain.models import DocumentMeta, IngestResult, PreparedDocument
from src.domain.ports import Embedder, Stores
from src.infrastructure.llm.tokens import chat_counter
from src.infrastructure.llm.usage import usage
from src.infrastructure.settings import ROOT, Settings, get_settings

if TYPE_CHECKING:
    from langchain_core.language_models import BaseChatModel
    from langchain_core.tools import BaseTool
    from langgraph.checkpoint.base import BaseCheckpointSaver

    from src.application.documents.charts import ChartService
    from src.application.documents.document_service import DocumentService
    from src.application.ingestion.review_graph import IngestDeps
    from src.application.research.web import WebResearch
    from src.infrastructure.documents.fallback_chunker import FallbackChunker
    from src.infrastructure.documents.ocr import OcrEngine
    from src.infrastructure.documents.reader import FileReader
    from src.infrastructure.persistence.mongo.context import MongoContext

__all__ = [
    "READ_TOOLS", "ROOT", "Settings", "agent_tools", "build_agent", "chart_service",
    "chat_counter", "connect_stores", "document_service", "file_reader", "get_llm",
    "get_settings", "ingest", "ingest_deps", "local_service", "make_deps", "make_ocr",
    "make_tools", "mongo_stores", "prepare", "run_tool", "source_files", "splitter", "usage",
    "import_from_web", "web_domains", "web_research", "map_config", "geocoder",
]

log = logging.getLogger(__name__)
READ_TOOLS = {"list_documents", "search_documents", "get_section", "get_related"}


# ---- MongoDB --------------------------------------------------------------------------

def mongo_stores(ctx: MongoContext) -> Stores:
    """Every store on one shared connection."""
    from src.infrastructure.persistence.mongo.catalog import MongoDocumentCatalog
    from src.infrastructure.persistence.mongo.chunk_store import MongoChunkStore
    from src.infrastructure.persistence.mongo.conversations import MongoConversationStore
    from src.infrastructure.persistence.mongo.impact_store import MongoImpactStore
    from src.infrastructure.persistence.mongo.ingest_writer import MongoIngestWriter
    from src.infrastructure.persistence.mongo.plan_store import (
        MongoGeocodeCache,
        MongoPlanStore,
    )
    from src.infrastructure.persistence.mongo.taxonomy import MongoTaxonomyRepository

    chunks, catalog = MongoChunkStore(ctx), MongoDocumentCatalog(ctx)
    impacts, taxonomy = MongoImpactStore(ctx), MongoTaxonomyRepository(ctx)
    plans = MongoPlanStore(ctx)
    return Stores(chunk_store=chunks, catalog=catalog, taxonomy_repo=taxonomy,
                  impact_store=impacts,
                  ingest_writer=MongoIngestWriter(chunks, catalog, impacts, taxonomy, plans),
                  conversations=MongoConversationStore(ctx), plan_store=plans,
                  geocode_cache=MongoGeocodeCache(ctx))


def connect_stores(settings: Settings, ensure_indexes: bool = False) -> Stores:
    """Raises MissingConfig without MONGODB_URI."""
    from src.infrastructure.persistence.mongo.context import MongoContext

    ctx = MongoContext.connect(settings)
    if ensure_indexes:
        ctx.ensure_indexes()
    return mongo_stores(ctx)


# ---- LLM ------------------------------------------------------------------------------

def get_llm(settings: Settings | None = None) -> BaseChatModel:
    """Chat model from .env. Raises MissingConfig without OPENAI_API_KEY."""
    from src.infrastructure.llm.factory import get_llm as factory_llm

    return factory_llm(settings)


def embedder(settings: Settings) -> Embedder:
    from src.infrastructure.llm.embedder import BatchEmbedder
    from src.infrastructure.llm.factory import get_embeddings

    return BatchEmbedder(get_embeddings(settings), settings.embed_batch_size)


# ---- ingestion ------------------------------------------------------------------------

def make_ocr(settings: Settings) -> OcrEngine:
    from src.infrastructure.documents.ocr import OcrEngine

    return OcrEngine(settings.tessdata_dir, settings.cache_dir / "ocr")


def file_reader(settings: Settings) -> FileReader:
    from src.infrastructure.documents.reader import FileReader

    return FileReader(settings.tessdata_dir, settings.cache_dir)


def splitter(settings: Settings) -> FallbackChunker:
    from src.infrastructure.documents.fallback_chunker import FallbackChunker

    return FallbackChunker(settings.chunk_size, settings.chunk_overlap)


def source_files(settings: Settings):
    """data/raw + OCR cache + the S3 tombstone list (see source_files.py)."""
    from src.infrastructure.documents.source_files import LocalSourceFiles

    return LocalSourceFiles(settings.data_dir, make_ocr(settings))


def prepare(path: Path, settings: Settings, ocr: bool = True,
            meta: DocumentMeta | None = None, id_prefix: str | None = None,
            skip_pages: list[int] | None = None) -> PreparedDocument:
    """File -> chunks, free of charge (application.ingestion.pipeline.prepare)."""
    from src.application.ingestion import pipeline

    return pipeline.prepare(path, settings, file_reader(settings), splitter(settings), ocr=ocr,
                            meta=meta, id_prefix=id_prefix, skip_pages=skip_pages)


def ingest(path: Path, stores: Stores, embedder: Embedder, settings: Settings,
           force: bool = False, doc: PreparedDocument | None = None,
           after: Callable[[PreparedDocument], None] | None = None) -> IngestResult:
    """prepare + embed + store (application.ingestion.pipeline.ingest)."""
    from src.application.ingestion import pipeline

    return pipeline.ingest(path, stores, embedder, settings, file_reader(settings),
                           splitter(settings), force=force, doc=doc, after=after)


def ingest_deps(settings: Settings, stores: Stores | None = None,
                embedder: Embedder | None = None, llm: Any = None) -> IngestDeps:
    """Review-graph dependencies with the real reader and chunker; stores None = preview."""
    from src.application.ingestion.review_graph import IngestDeps

    return IngestDeps(settings, file_reader(settings), splitter(settings), stores, embedder, llm)


def make_deps(settings: Settings, preview: bool = False) -> IngestDeps:
    """Preview needs no credentials: the graph stops after chunking."""
    if preview:
        return ingest_deps(settings)
    return ingest_deps(settings, connect_stores(settings, ensure_indexes=True),
                       embedder(settings), get_llm(settings))


# ---- documents and charts ---------------------------------------------------------------

def document_service(settings: Settings, stores: Stores, k: int | None = None,
                     fusion: bool = False) -> DocumentService:
    from src.application.documents.document_service import DocumentService
    from src.application.documents.fusion import FusionRetriever
    from src.application.documents.query_rewriter import make_rewriter

    emb = embedder(settings)
    rewriter = make_rewriter(get_llm(settings), settings.fusion_variants)
    retriever = FusionRetriever(stores.chunk_store, emb, rewriter)
    # Fusion on: every search is rewritten. Off: only weak searches are (one LLM call each).
    return DocumentService(stores.chunk_store, stores.catalog, emb, k or settings.top_k,
                           fusion=retriever if fusion else None,
                           retry=None if fusion else retriever, weak_score=settings.weak_score)


def local_service(settings: Settings, stores: Stores | None = None,
                  k: int | None = None, fusion: bool = False) -> DocumentService:
    return document_service(settings, stores or connect_stores(settings), k, fusion)


def chart_service(stores: Stores) -> ChartService:
    from src.application.documents.charts import ChartService

    return ChartService(stores.impact_store, stores.chunk_store)


# ---- map (VietMap, D-035) ------------------------------------------------------------------

def _secret(value) -> str:
    return value.get_secret_value().strip() if value is not None else ""


def map_config(settings: Settings) -> dict[str, str] | None:
    """What the browser may see: the tile key and the base style. None without a tile key
    (then the map tab is hidden). The services key is deliberately not in here."""
    tile = _secret(settings.vietmap_tile_key)
    if not tile:
        return None
    return {"tile_key": tile, "style": settings.vietmap_style or "lm"}


def geocoder(settings: Settings):
    """Backend place search (VietMap Search v4 -> Place v4), or None without the services key."""
    key = _secret(settings.vietmap_services_key)
    if not key:
        return None
    from src.infrastructure.maps.vietmap import VietMapGeocoder

    return VietMapGeocoder(key)


# ---- agent ------------------------------------------------------------------------------

def make_tools(service: Any) -> list[BaseTool]:
    """The four read tools over a DocumentLookup (LangChain adapter)."""
    from src.infrastructure.tools.langchain_tools import make_tools as lc_tools

    return lc_tools(service)


def run_tool(fn: Callable[[], Any]) -> str:
    """JSON result, or {"loi": ...} on failure: what every tool returns."""
    from src.infrastructure.tools.langchain_tools import run_tool as lc_run

    return lc_run(fn)


def agent_tools(settings: Settings, stores: Stores | None = None,
                k: int | None = None, fusion: bool = False, web: bool = True) -> list[BaseTool]:
    if settings.mcp_url:
        from src.infrastructure.tools.mcp_client import load_tools

        found = load_tools(settings.mcp_url)
        log.info("MCP tools discovered at %s: %s", settings.mcp_url, [t.name for t in found])
        # The answering agent stays read-only: a sentence planted in a document must never
        # be able to make it write to the store (ingest_file is for people, not the agent).
        tools = [t for t in found if t.name in READ_TOOLS]
    else:
        tools = make_tools(local_service(settings, stores, k, fusion))
    research = web_research(settings) if web else None
    if research is not None:
        from src.infrastructure.tools.langchain_tools import make_web_tool

        tools.append(make_web_tool(research))
    return tools


def web_domains(settings: Settings) -> list[str]:
    return [d.strip() for d in settings.web_domains.split(",") if d.strip()]


def import_from_web(page_url: str, settings: Settings):
    """Download the original PDF behind an official page into data/raw (D-034).

    Needs no API key. Returns ImportedFile; raises DocumentError with a Vietnamese message."""
    from src.application.documents.web_import import download_original
    from src.domain.web import is_preferred
    from src.infrastructure.web.fetcher import HttpFetcher

    domains = web_domains(settings)
    fetcher = HttpFetcher(lambda url: is_preferred(url, domains))
    return download_original(page_url, fetcher, source_files(settings), domains)


def web_research(settings: Settings) -> WebResearch | None:
    """The web fallback (D-032), or None without TAVILY_API_KEY: then the tool is not offered."""
    if settings.tavily_api_key is None or not settings.tavily_api_key.get_secret_value():
        return None
    from src.application.research.web import WebResearch
    from src.infrastructure.web.tavily import TavilySearch

    return WebResearch(TavilySearch(settings.tavily_api_key.get_secret_value()),
                       web_domains(settings),
                       settings.web_max_pages, settings.web_max_chars)


def build_agent(settings: Settings, mode: str = "single", fusion: bool = False,
                k: int | None = None, stores: Stores | None = None,
                checkpointer: BaseCheckpointSaver | None = None, web: bool = True):
    """Raises MissingConfig if .env is incomplete. `web`: offer web_search (needs its key)."""
    from src.application.research.multi_agent import build_multi_agent
    from src.application.research.single_agent import build_researcher

    stores = stores or connect_stores(settings)  # verify reads chunks directly
    tools = agent_tools(settings, stores, k, fusion, web)
    build = build_multi_agent if mode == "multi" else build_researcher
    return build(get_llm(settings), tools, stores.chunk_store, checkpointer)
