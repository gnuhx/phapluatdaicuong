"""Agent side of the MCP server: discover its tools at startup, use them like local tools.

langchain-mcp-adapters returns async-only tools whose output is a list of MCP content
blocks. The graph runs synchronously (Streamlit, scripts) and the event stream / verify step
read tool output as one JSON string, so each tool is wrapped: calls run on one background
event loop and the text blocks are joined back into a string.
"""

from __future__ import annotations

import asyncio
import threading
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool

SERVER = "phapluat"
CALL_TIMEOUT = 120  # seconds; Fusion RAG on the server makes an LLM call per search

_loop: asyncio.AbstractEventLoop | None = None
_lock = threading.Lock()


def _background_loop() -> asyncio.AbstractEventLoop:
    global _loop
    with _lock:
        if _loop is None:
            _loop = asyncio.new_event_loop()
            threading.Thread(target=_loop.run_forever, name="mcp-client", daemon=True).start()
    return _loop


def run(coro, timeout: float = CALL_TIMEOUT) -> Any:
    return asyncio.run_coroutine_threadsafe(coro, _background_loop()).result(timeout)


def as_text(content: Any) -> str:
    """MCP content blocks (or a plain string) -> the tool's JSON string."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(b.get("text", "") if isinstance(b, dict) else getattr(b, "text", str(b))
                       for b in content)
    return str(content)


def to_sync(tool: BaseTool) -> BaseTool:
    def call(**kwargs) -> str:
        return as_text(run(tool.ainvoke(kwargs)))

    return StructuredTool.from_function(func=call, name=tool.name,
                                        description=tool.description,
                                        args_schema=tool.args_schema)


def load_tools(url: str) -> list[BaseTool]:
    """Ask the MCP server which tools it offers (tool discovery), wrapped for sync use."""
    from langchain_mcp_adapters.client import MultiServerMCPClient

    client = MultiServerMCPClient({SERVER: {"transport": "streamable_http", "url": url}})
    return [to_sync(t) for t in run(client.get_tools())]
