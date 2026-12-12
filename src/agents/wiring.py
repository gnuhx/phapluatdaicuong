"""Composition root: real adapters -> tools -> agent graph, for the app, scripts and MCP server.

Three switches, all independent:
- tools from MCP (settings.mcp_url) or local (DocumentService on MongoDB);
- Fusion RAG on or off (local tools only: the MCP server uses its own FUSION_RAG default);
- single agent (ReAct) or multi-agent (Researcher -> Writer).
"""

from __future__ import annotations

import logging

from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver

from src.config.settings import Settings
from src.core.interfaces import VectorRepository
from src.tools.document_service import DocumentService

log = logging.getLogger(__name__)
READ_TOOLS = {"list_documents", "search_documents", "get_section", "get_related"}


def local_service(settings: Settings, repo: VectorRepository | None = None,
                  k: int | None = None, fusion: bool = False) -> DocumentService:
    from src.ingestion.embedder import BatchEmbedder
    from src.llm.factory import get_embeddings, get_llm
    from src.retrieval.fusion import FusionRetriever
    from src.retrieval.mongo_repository import MongoVectorRepository
    from src.tools.query_rewriter import make_rewriter

    repo = repo or MongoVectorRepository.connect(settings)
    embedder = BatchEmbedder(get_embeddings(settings), settings.embed_batch_size)
    retriever = None
    if fusion:
        rewriter = make_rewriter(get_llm(settings), settings.fusion_variants)
        retriever = FusionRetriever(repo, embedder, rewriter)
    return DocumentService(repo, embedder, k or settings.top_k, fusion=retriever)


def agent_tools(settings: Settings, repo: VectorRepository | None = None,
                k: int | None = None, fusion: bool = False) -> list[BaseTool]:
    if settings.mcp_url:
        from src.tools.mcp_client import load_tools

        found = load_tools(settings.mcp_url)
        log.info("MCP tools discovered at %s: %s", settings.mcp_url, [t.name for t in found])
        # The answering agent stays read-only: a sentence planted in a document must never
        # be able to make it write to the store (ingest_file is for people, not the agent).
        return [t for t in found if t.name in READ_TOOLS]
    from src.tools.langchain_tools import make_tools

    return make_tools(local_service(settings, repo, k, fusion))


def build_agent(settings: Settings, mode: str = "single", fusion: bool = False,
                k: int | None = None, repo: VectorRepository | None = None,
                checkpointer: BaseCheckpointSaver | None = None):
    """Raises MissingConfig if .env is incomplete."""
    from src.agents.multi_agent import build_multi_agent
    from src.agents.single_agent import build_researcher
    from src.llm.factory import get_llm
    from src.retrieval.mongo_repository import MongoVectorRepository

    repo = repo or MongoVectorRepository.connect(settings)  # verify reads chunks directly
    tools = agent_tools(settings, repo, k, fusion)
    build = build_multi_agent if mode == "multi" else build_researcher
    return build(get_llm(settings), tools, repo, checkpointer)
