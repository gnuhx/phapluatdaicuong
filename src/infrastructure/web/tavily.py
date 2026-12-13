"""Tavily Search API adapter (D-032): one POST returns ranked results with each page's text.

Plain httpx, no SDK: the request is tiny and httpx already ships with the openai package.
"""

from __future__ import annotations

from typing import Any

import httpx

from src.domain.web import WebPage

TAVILY_URL = "https://api.tavily.com/search"


class TavilySearch:
    def __init__(self, api_key: str, timeout: float = 20.0, client: httpx.Client | None = None):
        self._key = api_key
        self._timeout = timeout
        self._client = client or httpx.Client()

    def search(self, query: str, max_results: int,
               include_domains: list[str] | None = None) -> list[WebPage]:
        body: dict[str, Any] = {"query": query, "max_results": max_results,
                                "search_depth": "basic", "include_raw_content": True,
                                "include_answer": False}
        if include_domains:
            body["include_domains"] = include_domains
        resp = self._client.post(TAVILY_URL, json=body, timeout=self._timeout,
                                 headers={"Authorization": f"Bearer {self._key}"})
        resp.raise_for_status()
        return [WebPage(title=r.get("title") or "", url=r.get("url") or "",
                        content=r.get("raw_content") or r.get("content") or "")
                for r in resp.json().get("results", [])]
