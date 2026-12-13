"""Web citations (Sprint 7 card 3, D-033): verified against the pages web_search returned."""

from __future__ import annotations

from langchain_core.messages import HumanMessage, ToolMessage
from streamlit.testing.v1 import AppTest

from src.application.documents.document_service import DocumentService
from src.application.research.events import stream_events
from src.application.research.single_agent import build_researcher
from src.application.research.verify import seen_pages
from src.application.research.web import WebResearch
from src.domain.citations import VerifyResult, check_web, finalize
from src.domain.contracts import WEB_NOTICE, AnswerDraft, LegalAnswer, WebStatement, to_markdown
from src.domain.web import WebPage
from src.infrastructure.tools.langchain_tools import make_tools, make_web_tool
from tests.conftest import FakeEmbedder
from tests.test_agent import K1, ScriptedModel, ai, call, draft, repo  # noqa: F401 (fixture)
from tests.test_web_search import LAW, FakeEngine

VBPL = "https://vbpl.vn/blds-2015"
BLOG = "https://luatsu.vn/bai-viet"
REAL = "cha, mẹ phải bồi thường toàn bộ thiệt hại"
PAGES = {VBPL: {"url": VBPL, "tieu_de": "BLDS 2015", "ten_mien": "vbpl.vn", "chinh_thuc": True,
                "noi_dung": LAW},
         BLOG: {"url": BLOG, "tieu_de": "Bài viết", "ten_mien": "luatsu.vn", "chinh_thuc": False,
                "nguon_tham_khao": True, "noi_dung": "Trẻ em gây tai nạn: cha mẹ bồi thường."}}


def web(noi_dung, url, trich):
    return WebStatement(noi_dung=noi_dung, url=url, trich=trich)


# ---- domain check ---------------------------------------------------------------------

def test_real_quote_kept_fabricated_quote_and_unknown_url_dropped():
    kept, warnings = check_web([
        web("Cha mẹ bồi thường toàn bộ", VBPL, "Cha, mẹ phải BỒI THƯỜNG toàn bộ thiệt hại."),
        web("Cha mẹ được miễn bồi thường", VBPL, "cha mẹ được miễn trách nhiệm bồi thường"),
        web("Trích trang không do tool trả về", "https://khac.vn/x", REAL),
        web("Trích quá ngắn", VBPL, "cha, mẹ"),
    ], PAGES, "2026-12-14")
    assert [k.noi_dung for k in kept] == ["Cha mẹ bồi thường toàn bộ"]
    assert kept[0].chinh_thuc and kept[0].ten_mien == "vbpl.vn"
    assert kept[0].ngay_truy_cap == "2026-12-14" and kept[0].tieu_de == "BLDS 2015"
    assert len(warnings) == 3
    assert "không có nguyên văn" in warnings[0] and "không do web_search trả về" in warnings[1]


def test_web_items_never_enter_the_store_block():
    d = draft(tom_tat="Cha mẹ bồi thường.")
    d.tu_web = [web("Cha mẹ bồi thường toàn bộ", VBPL, REAL)]
    answer = finalize(d, VerifyResult(), PAGES, "2026-12-14")
    assert answer.theo_van_ban == [] and answer.can_cu == []
    assert answer.tu_web[0].url == VBPL
    md = to_markdown(answer)
    assert "🌐 Từ nguồn ngoài (chưa kiểm duyệt)" in md and WEB_NOTICE in md
    assert "Theo tài liệu trong kho" not in md


def test_without_pages_every_web_item_is_dropped():
    d = draft()
    d.tu_web = [web("x", VBPL, REAL)]
    answer = finalize(d, VerifyResult())
    assert answer.tu_web == [] and answer.canh_bao


def test_seen_pages_only_from_this_turn_and_only_web_search():
    old = ToolMessage(content='{"ket_qua_web": [{"url": "https://cu.vn", "noi_dung": "x"}]}',
                      name="web_search", tool_call_id="1")
    other = ToolMessage(content='{"ket_qua_web": [{"url": "https://gia.vn"}]}',
                        name="search_documents", tool_call_id="2")
    new = ToolMessage(content='{"ket_qua_web": [{"url": "' + VBPL + '", "noi_dung": "y"}]}',
                      name="web_search", tool_call_id="3")
    pages = seen_pages([HumanMessage("cũ"), old, HumanMessage("mới"), other, new])
    assert list(pages) == [VBPL]


def test_old_answers_without_web_field_still_load():
    data = LegalAnswer(**draft().model_dump()).model_dump()
    data.pop("tu_web")
    assert LegalAnswer(**data).tu_web == []
    assert AnswerDraft(**{k: v for k, v in draft().model_dump().items() if k != "tu_web"})


# ---- whole agent ----------------------------------------------------------------------

def test_agent_web_fallback_end_to_end(repo):  # noqa: F811
    engine = FakeEngine([WebPage("BLDS 2015", VBPL, LAW)], [WebPage("Bài viết", BLOG, "Khác.")])
    tools = [*make_tools(DocumentService(repo.chunk_store, repo.catalog, FakeEmbedder())),
             make_web_tool(WebResearch(engine, max_pages=2))]
    answer_draft = draft(("Người từ đủ 16 tuổi chịu TNHS về mọi tội phạm", [K1]))
    answer_draft.tu_web = [web("Cha mẹ bồi thường toàn bộ", VBPL, REAL),
                           web("Bịa", VBPL, "cha mẹ không phải bồi thường gì cả")]
    model = ScriptedModel(replies=[
        ai("Tìm trong kho.", call("search_documents", query="tuổi chịu TNHS")),
        ai("Kho thiếu BLDS, tra web.", call("web_search", query="BLDS 2015 Điều 586")),
        ai("Đủ thông tin."),
    ], drafts=[answer_draft])
    graph = build_researcher(model, tools, repo.chunk_store)
    events = list(stream_events(graph, "Trẻ 5 tuổi gây tai nạn thì sao?"))
    assert "web" in [e.type for e in events]
    answer = LegalAnswer(**events[-1].data)
    assert [c.id for c in answer.can_cu] == [K1]
    assert [w.noi_dung for w in answer.tu_web] == ["Cha mẹ bồi thường toàn bộ"]
    assert answer.tu_web[0].chinh_thuc and answer.tu_web[0].ngay_truy_cap
    assert any("Bịa" in w for w in answer.canh_bao)


# ---- UI + history ---------------------------------------------------------------------

def test_ui_separates_store_and_web_blocks_and_replays_from_history():
    d = draft(("Người từ đủ 16 tuổi chịu TNHS", [K1]))
    d.tu_web = [web("Cha mẹ bồi thường toàn bộ", VBPL, REAL),
                web("Bài luật sư nói cha mẹ bồi thường", BLOG, "Trẻ em gây tai nạn: cha mẹ bồi")]
    saved = finalize(d, VerifyResult(), PAGES, "2026-12-14").model_dump()  # what is stored

    def page(saved):
        from app import render

        render.answer(saved, "turn|1")

    at = AppTest.from_function(page, kwargs={"saved": saved}).run()
    assert not at.exception
    text = "\n".join(m.value for m in at.markdown)
    assert "🌐 Từ nguồn ngoài (chưa kiểm duyệt)" in text
    assert f"[vbpl.vn]({VBPL}) · 🏛️ nhà nước, truy cập 2026-12-14" in text
    assert f"[luatsu.vn]({BLOG}) · 📰 tham khảo" in text
    assert "«" + REAL + "»" in text
    assert any(WEB_NOTICE in c.value for c in at.caption)
