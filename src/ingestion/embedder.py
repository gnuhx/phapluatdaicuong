"""Embed chunks in batches, retry on rate limits, count tokens."""

from __future__ import annotations

import logging
from collections.abc import Callable
from functools import lru_cache

import openai
from langchain_core.embeddings import Embeddings
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

log = logging.getLogger(__name__)
RETRYABLE = (openai.RateLimitError, openai.APIConnectionError, openai.InternalServerError)


@lru_cache
def _encoding():
    import tiktoken

    return tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    return len(_encoding().encode(text))


class BatchEmbedder:
    def __init__(self, embeddings: Embeddings, batch_size: int = 64,
                 counter: Callable[[str], int] = count_tokens, wait=None):
        self._embeddings = embeddings
        self._batch = batch_size
        self._count = counter
        self.tokens_used = 0
        self.on_progress: Callable[[int, int], None] | None = None  # (done, total), for UIs
        self._call = retry(
            retry=retry_if_exception_type(RETRYABLE), stop=stop_after_attempt(6),
            wait=wait or wait_exponential(multiplier=1, min=1, max=30), reraise=True,
            before_sleep=before_sleep_log(log, logging.WARNING),
        )(embeddings.embed_documents)

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for i in range(0, len(texts), self._batch):
            batch = texts[i:i + self._batch]
            vectors.extend(self._call(batch))
            tokens = sum(self._count(t) for t in batch)
            self.tokens_used += tokens
            log.info("embedded %d/%d chunks, %d tokens", i + len(batch), len(texts), tokens)
            if self.on_progress:
                self.on_progress(i + len(batch), len(texts))
        return vectors
