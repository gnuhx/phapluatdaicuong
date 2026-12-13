"""Fusion RAG: several phrasings of one question, searched in parallel, merged with RRF.

A workflow, not an agent: the steps are fixed (rewrite -> search each -> fuse). The rewriter
is injected as a plain callable, so this module needs no LLM library.

Reciprocal Rank Fusion: score(chunk) = sum over rankings of 1 / (RRF_K + rank), rank from 1.
It only uses ranks, so scores from different queries need not be comparable, and a chunk
found by several phrasings rises above one found by a single phrasing.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from src.domain.models import SearchHit
from src.domain.ports import ChunkStore, Embedder

RRF_K = 60  # constant from the original RRF paper (Cormack et al., 2009)


def rrf(rankings: list[list[SearchHit]], limit: int, c: int = RRF_K) -> list[SearchHit]:
    """Merge ranked lists; each returned hit carries its RRF score instead of cosine."""
    scores: dict[str, float] = {}
    first: dict[str, SearchHit] = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, 1):
            scores[hit.chunk.id] = scores.get(hit.chunk.id, 0.0) + 1 / (c + rank)
            first.setdefault(hit.chunk.id, hit)
    best = sorted(scores, key=lambda i: scores[i], reverse=True)[:limit]
    return [SearchHit(first[i].chunk, scores[i]) for i in best]


def run_sync(make: Callable[[], Coroutine[Any, Any, Any]]) -> Any:
    """Run a coroutine from sync code, also when an event loop is already running
    (the MCP server calls tools from inside its loop)."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(make())
    with ThreadPoolExecutor(1) as pool:
        return pool.submit(lambda: asyncio.run(make())).result()


@dataclass
class FusionResult:
    variants: list[str]  # the rewritten queries (the original is searched too)
    hits: list[SearchHit] = field(default_factory=list)
    best: float = 0.0  # best cosine score over every phrasing (RRF scores are not comparable)


class FusionRetriever:
    def __init__(self, chunks: ChunkStore, embedder: Embedder,
                 rewriter: Callable[[str], list[str]]):
        self.chunks, self.embedder, self.rewriter = chunks, embedder, rewriter

    def search(self, query: str, k: int, filters: dict[str, Any] | None = None) -> FusionResult:
        variants = [v for v in self.rewriter(query) if v.strip() and v != query]
        queries = [query, *variants]
        vectors = self.embedder.embed(queries)  # one API call for all phrasings
        per_query = max(k, 5)

        async def search_all() -> list[list[SearchHit]]:
            return await asyncio.gather(*(
                asyncio.to_thread(self.chunks.search, v, per_query, filters) for v in vectors))

        rankings = run_sync(search_all)
        best = max((h.score for ranking in rankings for h in ranking), default=0.0)
        return FusionResult(variants, rrf(rankings, k), best)
