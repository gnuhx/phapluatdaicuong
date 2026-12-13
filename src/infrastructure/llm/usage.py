"""Count tokens on every chat request, so we can watch the $5 budget."""

from __future__ import annotations

import logging
from threading import Lock

from langchain_core.callbacks import BaseCallbackHandler

log = logging.getLogger("usage")


class TokenUsage(BaseCallbackHandler):
    def __init__(self) -> None:
        self.input_tokens = self.output_tokens = self.requests = 0
        self._lock = Lock()

    def on_llm_end(self, response, **kwargs) -> None:
        for generations in response.generations:
            for gen in generations:
                usage = getattr(getattr(gen, "message", None), "usage_metadata", None) or {}
                with self._lock:
                    self.input_tokens += usage.get("input_tokens", 0)
                    self.output_tokens += usage.get("output_tokens", 0)
        self.requests += 1
        log.info("chat tokens: in=%d out=%d requests=%d",
                 self.input_tokens, self.output_tokens, self.requests)

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens


usage = TokenUsage()
