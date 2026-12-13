"""Token counting with tiktoken. Encodings are files: Docker bakes them in (TIKTOKEN_CACHE_DIR),
tests replace `_load` so nothing is downloaded while testing."""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache

EMBED_ENCODING = "cl100k_base"  # text-embedding-3-*
CHAT_FALLBACK = "o200k_base"  # every gpt-4o / gpt-4.1 / gpt-5* / o-series chat model


@lru_cache
def _load(name: str):
    import tiktoken

    return tiktoken.get_encoding(name)


def count_tokens(text: str) -> int:
    """Embedding tokens (what OpenAI bills for text-embedding-3-*)."""
    return len(_load(EMBED_ENCODING).encode(text))


def chat_encoding(model: str | None) -> str:
    """tiktoken's own model table; unknown names get the current chat encoding."""
    if model:
        import tiktoken

        try:
            return tiktoken.encoding_name_for_model(model)
        except KeyError:
            pass
    return CHAT_FALLBACK


def chat_counter(model: str | None) -> Callable[[str], int]:
    name = chat_encoding(model)
    return lambda text: len(_load(name).encode(text))
