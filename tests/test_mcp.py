"""MCP server + client adapter, in-process (no OpenAI, no MongoDB)."""

import asyncio
import json
import socket
import threading
import time

import pytest
from langchain_core.tools import StructuredTool

from mcp_server.server import build_server
from src.application.documents.document_service import DocumentService
from src.bootstrap import READ_TOOLS, agent_tools
from src.infrastructure.settings import Settings
from src.infrastructure.tools.mcp_client import as_text, to_sync
from tests.conftest import FakeEmbedder, FakeStores
from tests.test_document_service import BLHS, chunk


@pytest.fixture
def service():
    repo = FakeStores()
    c = chunk(f"{BLHS}::D12", ["Điều 12"], "Điều 12. Tuổi chịu trách nhiệm hình sự")
    repo.chunks[c.id] = c
    repo.doc_rows = {"blhs.pdf": {"so_hieu": BLHS, "ten": "Bộ luật Hình sự"}}
    return DocumentService(repo.chunk_store, repo.catalog, FakeEmbedder())


def text(result):
    blocks = result[0] if isinstance(result, tuple) else result
    return "".join(b.text for b in blocks)


def test_server_exposes_four_lookup_tools_plus_ingest(service, tmp_path):
    server = build_server(service, Settings(_env_file=None, data_dir=tmp_path))
    tools = {t.name: t for t in asyncio.run(server.list_tools())}
    assert set(tools) == READ_TOOLS | {"ingest_file"}
    assert "Tìm các đoạn văn bản" in tools["search_documents"].description  # same docstrings
    out = json.loads(text(asyncio.run(server.call_tool("search_documents",
                                                       {"query": "tuổi"}))))
    assert out[0]["id"] == f"{BLHS}::D12"


def test_ingest_file_stays_inside_data_folder(service, tmp_path):
    (tmp_path / "faq.txt").write_text("Giờ làm việc 8:30", encoding="utf-8")
    calls = []
    server = build_server(service, Settings(_env_file=None, data_dir=tmp_path),
                          ingest=lambda path, force: calls.append((path, force)) or
                          {"file": path.name, "status": "indexed"})

    def ingest(name):
        return json.loads(text(asyncio.run(server.call_tool("ingest_file", {"filename": name}))))

    assert ingest("../../faq.txt")["status"] == "indexed"  # folders stripped
    assert calls == [(tmp_path / "faq.txt", False)]
    assert "Chỉ nhận file" in ingest("/etc/passwd")["loi"]  # becomes "passwd", no suffix
    assert "Không có file 'x.pdf'" in ingest("x.pdf")["loi"]


def test_as_text_and_sync_wrapper():
    assert as_text([{"type": "text", "text": "[1"}, {"type": "text", "text": "]"}]) == "[1]"
    assert as_text("abc") == "abc"

    async def lookup(query: str) -> list:
        return [{"type": "text", "text": json.dumps({"q": query})}]

    async_only = StructuredTool.from_function(coroutine=lookup, name="lookup",
                                              description="Tra cứu")
    tool = to_sync(async_only)
    assert json.loads(tool.invoke({"query": "x"})) == {"q": "x"}
    assert tool.name == "lookup" and tool.description == "Tra cứu"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_agent_discovers_tools_over_http(service, tmp_path):
    import uvicorn

    port = free_port()
    settings = Settings(_env_file=None, data_dir=tmp_path, mcp_host="127.0.0.1", mcp_port=port,
                        mcp_url=f"http://127.0.0.1:{port}/mcp")
    app = build_server(service, settings).streamable_http_app()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        tools = agent_tools(settings)
        assert {t.name for t in tools} == READ_TOOLS  # ingest_file kept away from the agent
        search = next(t for t in tools if t.name == "search_documents")
        assert json.loads(search.invoke({"query": "tuổi"}))[0]["id"] == f"{BLHS}::D12"
    finally:
        server.should_exit = True
        thread.join(5)
