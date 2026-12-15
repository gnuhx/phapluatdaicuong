"""The agent must really look (store, then web) before it may report a missing source."""

from streamlit.testing.v1 import AppTest

from src.application.documents.document_service import DocumentService
from src.application.research.events import stream_events
from src.application.research.multi_agent import build_multi_agent
from src.application.research.session import run_stats
from src.application.research.single_agent import build_researcher
from src.application.research.web import WebResearch
from src.infrastructure.tools.langchain_tools import make_tools, make_web_tool
from tests.conftest import FakeEmbedder
from tests.test_agent import K1, ScriptedModel, ai, call, draft, repo  # noqa: F401
from tests.test_multi_agent import notes
from tests.test_web_search import FakeEngine, page

STORE = call("search_documents", query="tuổi")
WEB = call("web_search", query="BLDS 2015 Điều 586")


def missing(*statements):
    d = draft(*statements)
    d.can_them_nguon = ["Bộ luật Dân sự 2015"]
    return d


def run(repo, build, replies, drafts, web=True):  # noqa: F811
    tools = make_tools(DocumentService(repo.chunk_store, repo.catalog, FakeEmbedder()))
    if web:
        tools.append(make_web_tool(WebResearch(FakeEngine([page("https://vbpl.vn/1")], []))))
    graph = build(ScriptedModel(replies=replies, drafts=drafts), tools, repo.chunk_store)
    events = list(stream_events(graph, "Trẻ 5 tuổi gây tai nạn?"))
    return events, [e.data["name"] for e in events if e.type == "tool_call"]


def test_no_search_then_store_then_web_each_once(repo):  # noqa: F811
    events, tools = run(repo, build_researcher,
                        [ai("Không có."), ai("Tìm kho.", STORE), ai("Vẫn thiếu."),
                         ai("Tra web.", WEB), ai("Xong.")],
                        [missing(), missing(("16 tuổi", [K1])), missing(("16 tuổi", [K1]))])
    assert tools == ["search_documents", "web_search"]
    again = [e.content for e in events if "quay lại" in e.content]
    assert "tìm trong kho" in again[0] and "tra web" in again[1] and len(again) == 2
    assert events[-1].type == "answer" and events[-1].data["can_them_nguon"]  # still honest


def test_an_agent_that_will_not_search_is_not_asked_forever(repo):  # noqa: F811
    events, tools = run(repo, build_researcher, [ai("Không.")], [missing() for _ in range(3)])
    assert not tools and events[-1].type == "answer"


def test_nothing_missing_or_no_web_key_means_no_extra_call(repo):  # noqa: F811
    hello, _ = run(repo, build_researcher, [ai("Chào.")], [draft()])
    assert not any("quay lại" in e.content for e in hello)
    events, tools = run(repo, build_researcher, [ai("Tìm.", STORE), ai("Đủ.")],
                        [missing(("16 tuổi", [K1]))], web=False)
    assert tools == ["search_documents"] and events[-1].type == "answer"


def test_multi_agent_sends_the_researcher_back_before_the_writer(repo):  # noqa: F811
    events, tools = run(repo, build_multi_agent,
                        [ai("Tìm kho.", STORE), ai("Thiếu."), ai("Tra web.", WEB), ai("Xong.")],
                        [notes(("16 tuổi", [K1]), gaps=["BLDS"]),
                         notes(("16 tuổi", [K1]), gaps=["BLDS"]), draft(("16 tuổi", [K1]))])
    assert tools == ["search_documents", "web_search"]
    assert sum(e.type == "handoff" for e in events) == 1  # only the final notes are handed over
    assert run_stats([e.to_dict() for e in events])["llm"] == 7  # 4 agent + 2 notes + writer


def offer(monkeypatch, enabled):
    import app.render as render

    def show():
        import app.render as render
        render.answer({"tom_tat": "Thiếu.", "can_them_nguon": ["Cài trên EC2"]}, "t|1",
                      "Tìm trên internet: cài k8s vào ec2 & aws")

    monkeypatch.setattr(render, "web_enabled", lambda: enabled)
    at = AppTest.from_function(show).run()
    assert not at.exception
    return at


def test_missing_source_offers_the_web_or_says_it_is_off(monkeypatch):
    on = offer(monkeypatch, True)
    (button,) = on.button
    assert "internet" in button.label
    button.click().run()
    assert on.session_state.pending == "Tìm trên internet: cài k8s vào ec2 & aws"  # no 2nd prefix

    off = offer(monkeypatch, False)
    assert not off.button and any("TAVILY_API_KEY" in c.value for c in off.caption)
    link = str(off.get("link_button")[0].proto)
    assert "google.com/search?q=c%C3%A0i+k8s+v%C3%A0o+ec2+%26+aws" in link
