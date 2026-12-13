"""Smoke test for the architecture (D-029): every module imports, bootstrap wires real
adapters around fakes, every script answers --help, and the outer layers (app/, scripts/,
mcp_server/) reach adapters only through src.bootstrap.

No OpenAI, MongoDB or network: the API key is a dummy (clients are built, never called) and
stores are the in-memory fakes from conftest.
"""

import ast
import importlib
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from langchain_core.tools import BaseTool

from src import bootstrap
from src.domain.ports import Stores
from src.infrastructure.persistence.mongo.context import MongoContext
from src.infrastructure.settings import ROOT, Settings

OUTER = ["app", "scripts", "mcp_server"]
# The Streamlit entry and its pages run their UI on import (views/chat.py fails outside
# `streamlit run`): tests/test_app.py drives them with AppTest instead.
PAGES = {"app/streamlit_app.py",
         *(str(p.relative_to(ROOT)) for p in (ROOT / "app" / "views").glob("*.py"))}


def module_names() -> list[str]:
    files = [*(ROOT / "src").rglob("*.py"), *(ROOT / "mcp_server").rglob("*.py"),
             *(ROOT / "app").rglob("*.py")]
    names = []
    for f in sorted(files):
        rel = f.relative_to(ROOT)
        if str(rel) in PAGES:
            continue
        names.append(".".join(rel.with_suffix("").parts).removesuffix(".__init__"))
    return names


@pytest.mark.parametrize("name", module_names())
def test_every_module_imports(name):
    importlib.import_module(name)


def scripts() -> list[Path]:
    return sorted(p for p in (ROOT / "scripts").glob("*.py") if "argparse" in p.read_text())


@pytest.mark.parametrize("script", scripts(), ids=lambda p: p.name)
def test_every_script_answers_help(script):
    env = {**os.environ, "HTTPS_PROXY": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9"}
    done = subprocess.run([sys.executable, str(script), "--help"], capture_output=True,
                          text=True, timeout=120, cwd=ROOT, env=env)
    assert done.returncode == 0, done.stderr
    assert "usage" in done.stdout.lower()


def outer_imports() -> list[tuple[str, int, str]]:
    found = []
    for folder in OUTER:
        for f in (ROOT / folder).rglob("*.py"):
            for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                         else [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
                found += [(str(f.relative_to(ROOT)), node.lineno, n) for n in names]
    return found


def test_outer_layers_get_adapters_only_from_bootstrap():
    bad = [x for x in outer_imports() if x[2].startswith("src.infrastructure")]
    assert not bad, f"import src.infrastructure qua src.bootstrap: {bad}"


# ---- bootstrap with fake dependencies ----------------------------------------------------


@pytest.fixture
def keyed():
    """Dummy key: OpenAI clients get built (no request is ever sent)."""
    return Settings(_env_file=None, openai_api_key="sk-test")


def test_mongo_stores_wire_every_port():
    stores = bootstrap.mongo_stores(MongoContext(MagicMock(), 3))
    assert isinstance(stores, Stores)
    assert all(getattr(stores, f) is not None for f in (
        "chunk_store", "catalog", "taxonomy_repo", "impact_store", "ingest_writer",
        "conversations"))


def test_ingestion_wiring_runs_on_fakes(tmp_path, settings, repo, embedder):
    path = tmp_path / "faq.txt"
    path.write_text("Câu hỏi thường gặp.\n" + "Nội dung trả lời khá dài. " * 40, encoding="utf-8")
    doc = bootstrap.prepare(path, settings, ocr=False)
    assert doc.chunks
    assert bootstrap.ingest(path, repo, embedder, settings).status == "indexed"
    deps = bootstrap.make_deps(settings, preview=True)
    assert deps.stores is None and deps.reader.file_hash(path) == doc.sha256
    assert bootstrap.ingest_deps(settings, repo, embedder).stores is repo
    assert bootstrap.make_ocr(settings) is not None


def test_answering_wiring_runs_on_fakes(keyed, repo):
    service = bootstrap.document_service(keyed, repo)
    tools = bootstrap.make_tools(service)
    assert {t.name for t in tools} == bootstrap.READ_TOOLS
    assert all(isinstance(t, BaseTool) for t in bootstrap.agent_tools(keyed, repo))
    assert bootstrap.run_tool(lambda: {"ok": 1}) == '{"ok": 1}'
    assert bootstrap.chart_service(repo).impacts is repo.impact_store
    assert bootstrap.build_agent(keyed, "single", stores=repo) is not None
    assert bootstrap.build_agent(keyed, "multi", fusion=True, stores=repo) is not None


def test_bootstrap_exports_exist():
    missing = [n for n in bootstrap.__all__ if not hasattr(bootstrap, n)]
    assert not missing
