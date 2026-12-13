"""MCP server: the document tools over HTTP (FastMCP, streamable-http transport).

Run:  python -m mcp_server.server        (listens on MCP_HOST:MCP_PORT, path /mcp)
The four lookup tools are the same LangChain tools the agent uses locally, converted with
langchain-mcp-adapters' to_fastmcp, so their Vietnamese docstrings stay the single source of
truth. `ingest_file` is extra: it indexes a file already in the data folder.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from langchain_mcp_adapters.tools import to_fastmcp
from mcp.server.fastmcp import FastMCP

from src.bootstrap import Settings, get_settings, make_tools, run_tool
from src.domain.errors import DocumentError
from src.domain.models import SUPPORTED
from src.domain.ports import DocumentLookup

log = logging.getLogger(__name__)
INSTRUCTIONS = ("Tra cứu kho văn bản pháp luật và tài liệu nội bộ: liệt kê văn bản, tìm theo "
                "nghĩa, đọc nguyên văn Điều/Khoản/Phụ lục, tìm Điều được dẫn chiếu.")


def build_server(service: DocumentLookup, settings: Settings,
                 ingest: Callable[[Path, bool], dict[str, Any]] | None = None) -> FastMCP:
    mcp = FastMCP("phapluat", instructions=INSTRUCTIONS, host=settings.mcp_host,
                  port=settings.mcp_port, tools=[to_fastmcp(t) for t in make_tools(service)])

    def ingest_file(filename: str, force: bool = False) -> str:
        """Nạp một file đã có trong thư mục dữ liệu của server vào kho: đọc, cắt chunk,
        embed, lưu MongoDB, sinh câu gợi ý. File không đổi thì bỏ qua (không tốn tiền).
        Chỉ dùng khi người dùng yêu cầu nạp tài liệu, không dùng để trả lời câu hỏi.

        Tham số:
        - filename: tên file trong thư mục dữ liệu, vd "company_faq.txt" (không nhận đường dẫn).
        - force: true để nạp lại kể cả khi file không đổi.
        """
        def go() -> dict[str, Any]:
            if ingest is None:
                raise DocumentError("Server này không bật chức năng nạp tài liệu.")
            path = settings.data_dir / Path(filename).name  # never leave the data folder
            if path.suffix.lower() not in SUPPORTED:
                raise DocumentError(f"Chỉ nhận file {', '.join(SUPPORTED)}.")
            if not path.is_file():
                names = sorted(p.name for p in settings.data_dir.glob("*")
                               if p.suffix.lower() in SUPPORTED)
                raise DocumentError(f"Không có file '{path.name}'. Đang có: {', '.join(names)}")
            return ingest(path, force)

        return run_tool(go)

    mcp.add_tool(ingest_file)
    return mcp


def real_ingest(settings: Settings) -> Callable[[Path, bool], dict[str, Any]]:
    """Full pipeline with every human checkpoint auto-approved (no UI on this side)."""
    from src.application.ingestion.review_graph import build_ingest_graph
    from src.bootstrap import make_deps

    graph = build_ingest_graph(make_deps(settings))

    def ingest(path: Path, force: bool) -> dict[str, Any]:
        config = {"configurable": {"thread_id": f"mcp-{path.name}"}}
        state = graph.invoke({"path": str(path), "auto": True, "force": force}, config)
        return {"file": path.name, "status": state.get("status"), "chunks": state.get("chunks"),
                "tokens": state.get("tokens"), "warnings": state.get("warnings", [])}

    return ingest


def main() -> None:
    from src.bootstrap import local_service

    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    service = local_service(settings, fusion=settings.fusion_rag)
    server = build_server(service, settings, real_ingest(settings))
    log.info("MCP server on http://%s:%s/mcp (fusion=%s)", settings.mcp_host,
             settings.mcp_port, settings.fusion_rag)
    server.run("streamable-http")


if __name__ == "__main__":
    main()
