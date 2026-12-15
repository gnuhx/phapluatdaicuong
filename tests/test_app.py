"""Streamlit pages driven by AppTest with fake adapters (no OpenAI, no MongoDB, no .env)."""

import importlib

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from src.application.documents.document_service import DocumentService
from src.infrastructure.settings import ROOT, Settings
from tests.conftest import FakeConversationStore, FakeEmbedder, FakeStores, raw_file
from tests.test_agent import BLHS, K1, ScriptedModel, ai, call, chunk, draft

APP = str(ROOT / "app" / "streamlit_app.py")


@pytest.fixture
def ui(monkeypatch):
    monkeypatch.setattr("src.bootstrap.get_settings", lambda: Settings(_env_file=None))
    common = importlib.import_module("app.common")
    repo = FakeStores()
    for c in [chunk(K1, ["Chương V", "Điều 12", "Khoản 1"], "1. Người từ đủ 16 tuổi trở lên"),
              chunk(f"{BLHS}::D20", ["Chương V", "Điều 20"], "Điều 20. Sự kiện bất ngờ")]:
        repo.chunks[c.id] = c
    repo.doc_rows = {"blhs.pdf": {
        "so_hieu": BLHS, "ten": "BỘ LUẬT HÌNH SỰ 2015", "loai_van_ban": "BỘ LUẬT", "so_chunk": 2,
        "muc_luc": [{"label": "Điều 12", "title": "Tuổi chịu TNHS", "chuong": "Chương V",
                     "chunk_id": K1}],
        "suggestions": [{"tier": "tra_cuu", "question": "Bao nhiêu tuổi chịu TNHS?"},
                        {"tier": "phan_tich", "question": "Tác động tới người chưa thành niên?"}],
    }}
    store = FakeConversationStore()
    model = ScriptedModel(
        replies=[ai("Tìm tuổi.", call("search_documents", query="tuổi")), ai("Đủ.")],
        drafts=[draft(("Người từ đủ 16 tuổi chịu TNHS", [K1]), nhan_dinh=["Nhận định thử"])
                for _ in range(3)])

    def agent(mode, fusion, k, web=False):
        repo.web = web
        from src.application.research.multi_agent import build_multi_agent
        from src.application.research.single_agent import build_researcher
        from src.infrastructure.tools.langchain_tools import make_tools

        built.append((mode, fusion, k))
        tools = make_tools(DocumentService(repo.chunk_store, repo.catalog, FakeEmbedder(), k))
        build = build_multi_agent if mode == "multi" else build_researcher
        return build(model, tools, repo.chunk_store, common.get_checkpointer())

    built = []
    repo.built = built  # graphs the app asked for: (mode, fusion, k)

    monkeypatch.setattr(common, "settings", Settings(_env_file=None))
    monkeypatch.setattr(common, "get_stores", lambda: repo)
    monkeypatch.setattr(common, "get_store", lambda: store)
    monkeypatch.setattr(common, "get_agent", agent)
    monkeypatch.setattr(common, "get_service",
                        lambda: DocumentService(repo.chunk_store, repo.catalog, FakeEmbedder()))
    from src.application.documents.charts import ChartService

    monkeypatch.setattr(common, "get_charts",
                        lambda: ChartService(repo.impact_store, repo.chunk_store))
    st.cache_data.clear()
    return repo, store, model


def texts(at):
    return " ".join(m.value for m in at.markdown)


def test_empty_chat_shows_suggestions_and_sidebar(ui):
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    labels = [b.label for b in at.button]
    assert "Bao nhiêu tuổi chịu TNHS?" in labels and "➕ Cuộc chat mới" in labels
    assert any("100/2015/QH13" in c.value for c in at.sidebar.caption)
    assert at.sidebar.slider[0].value == 5


def test_question_runs_agent_shows_steps_answer_and_saves(ui):
    repo, store, _ = ui
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("Bao nhiêu tuổi chịu TNHS?").run()
    assert not at.exception

    (conv,) = store.rows.values()
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant"]
    page = texts(at)
    assert "Theo tài liệu trong kho" in page and "Người từ đủ 16 tuổi chịu TNHS [1]" in page
    assert any("Nhận định" in i.value for i in at.info)
    assert not at.warning  # empty "Cần thêm nguồn" block is hidden
    assert [e.label for e in at.main.expander] == ["[1] Điều 12 khoản 1 · 100/2015/QH13"]
    assert at.status[0].label.startswith("Quá trình suy luận · 3 lần gọi LLM · 1 lần gọi tool")
    assert any(b.label == f"💬 {conv['title']}" for b in at.sidebar.button)  # history


def test_follow_up_button_asks_in_same_thread(ui):
    _, store, _ = ui
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("Câu 1?").run()
    next(b for b in at.button if b.label == "Người 15 tuổi thì sao?").click().run()
    assert not at.exception
    (conv,) = store.rows.values()
    assert [m.get("text") for m in conv["messages"] if m["role"] == "user"] == \
        ["Câu 1?", "Người 15 tuổi thì sao?"]


def test_delete_and_new_chat(ui):
    _, store, _ = ui
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("Câu 1?").run()
    (thread,) = store.rows
    common = importlib.import_module("app.common")
    assert list(common.get_checkpointer().list({"configurable": {"thread_id": thread}}))
    next(b for b in at.sidebar.button if b.label.startswith("🗑")).click().run()
    assert store.rows  # nothing is deleted before the confirmation
    assert "«Câu 1?»" in texts(at)
    at.button(key="confirm_delete").click().run()
    assert not store.rows and not at.exception
    assert "Bao nhiêu tuổi chịu TNHS?" in [b.label for b in at.button]  # welcome again
    for key in (thread, f"{thread}:multi"):  # the agent forgot it too (both modes, D-023)
        assert not list(common.get_checkpointer().list({"configurable": {"thread_id": key}}))


def test_delete_one_chat_from_history_without_opening_it(ui):
    _, store, _ = ui
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("Câu 1?").run()
    at.sidebar.button[0].click().run()  # ➕ new chat: the first one is no longer open
    at.chat_input[0].set_value("Câu 2?").run()
    first = next(t for t, r in store.rows.items() if r["title"] == "Câu 1?")
    at.sidebar.button(key=f"del|{first}").click().run()
    at.button(key="confirm_delete").click().run()
    assert [r["title"] for r in store.rows.values()] == ["Câu 2?"] and not at.exception
    assert "Câu 2?" in texts(at)  # the open chat stays on screen


def test_cancel_in_confirmation_keeps_everything(ui):
    _, store, _ = ui
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("Câu 1?").run()
    (thread,) = store.rows
    at.sidebar.button(key=f"del|{thread}").click().run()
    at.button(key="cancel_delete").click().run()
    assert list(store.rows) == [thread] and not at.exception
    assert not [b for b in at.button if b.key == "confirm_delete"]  # dialog closed


def test_delete_all_needs_the_admin_token(ui, monkeypatch):
    _, store, _ = ui
    common = importlib.import_module("app.common")
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("Câu 1?").run()
    keys = [b.key for b in at.sidebar.button]
    assert "del_all" not in keys and not at.sidebar.text_input  # no ADMIN_TOKEN: no admin UI

    monkeypatch.setattr(common, "settings", Settings(_env_file=None, admin_token="s3cret"))
    at.run()
    at.sidebar.text_input(key="admin_input").set_value("sai").run()
    assert "del_all" not in [b.key for b in at.sidebar.button]
    at.sidebar.text_input(key="admin_input").set_value("s3cret").run()
    at.sidebar.button(key="del_all").click().run()
    assert "toàn bộ 1 cuộc chat" in texts(at) and store.rows
    at.button(key="confirm_delete").click().run()
    assert not store.rows and not at.exception


def test_documents_page_toc_and_suggestion_prefills_chat(ui):
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.switch_page("views/documents.py").run()
    assert not at.exception
    assert [e.label for e in at.expander][0] == "Chương V (1)"
    assert any(b.label == "Điều 12 · Tuổi chịu TNHS" for b in at.button)
    tabs = [t.label for t in at.tabs]
    assert {"📚 Mục lục & câu gợi ý", "⬆️ Nạp tài liệu", "Tra cứu", "Giải thích",
            "Phân tích"} <= set(tabs)
    next(b for b in at.button if b.label == "Tác động tới người chưa thành niên?").click().run()
    assert not at.exception
    assert at.text_area[0].value == "Tác động tới người chưa thành niên?"  # editable draft


def test_inspector_lists_chunks_and_filters(ui):
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.switch_page("views/inspector.py").run()
    assert not at.exception
    assert len(at.dataframe[0].value) == 2
    at.text_input[0].set_value("điều 20").run()
    assert list(at.dataframe[0].value["id"]) == [f"{BLHS}::D20"]


def documents_page():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.switch_page("views/documents.py").run()
    return at


def test_upload_tab_preview_flow(ui):
    raw_file("company_faq.txt")
    at = documents_page()
    assert not at.exception
    next(s for s in at.selectbox if s.label == "Hoặc chọn file đã có").select("company_faq.txt")
    at.run()
    next(b for b in at.button if b.label == "Bắt đầu").click().run()
    assert not at.exception
    assert any("①" in m.value for m in at.markdown)
    next(b for b in at.button if "Tự duyệt" in b.label).click().run()
    assert not at.exception
    assert "Xem trước" in at.success[0].value


def test_pending_groups_can_be_approved_or_rejected(ui):
    repo, _, _ = ui
    repo.taxonomy["BỘ LUẬT"] = ["Người phạm tội"]
    repo.taxonomy_repo.add_pending_groups("BỘ LUẬT", ["Người lao động", "Người nghỉ phép"],
                                          "labor.md")

    at = documents_page()
    assert not at.exception
    assert any("Nhóm mới cần duyệt (2)" in e.label for e in at.expander)
    next(b for b in at.button if b.key == "ok|BỘ LUẬT|Người lao động").click().run()
    next(b for b in at.button if b.key == "no|BỘ LUẬT|Người nghỉ phép").click().run()
    assert not at.exception
    assert repo.taxonomy["BỘ LUẬT"] == ["Người phạm tội", "Người lao động"]
    assert repo.pending == []
    assert [r["approved"] for r in repo.reviews] == [True, False]
    assert not any("Nhóm mới cần duyệt" in e.label for e in at.expander)  # queue empty


def test_multi_agent_mode_shows_three_boxes_and_handoff_json(ui):
    from src.domain.contracts import Finding, ResearchNotes

    repo, store, model = ui
    model.drafts = [ResearchNotes(findings=[Finding(noi_dung="Từ đủ 16 tuổi", can_cu=[K1])],
                                  gaps=[]),
                    draft(("Người từ đủ 16 tuổi chịu TNHS", [K1]))]
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.sidebar.radio[0].set_value("multi").run()
    at.chat_input[0].set_value("Bao nhiêu tuổi?").run()
    assert not at.exception
    assert repo.built[-1] == ("multi", False, 5)
    page = texts(at)
    for title in ("🔎 Researcher", "📋 Bàn giao (ResearchNotes)", "✍️ Writer"):
        assert title in page
    assert at.json  # the handoff JSON
    (conv,) = store.rows.values()
    assert conv["messages"][1]["meta"]["mode"] == "multi"


def test_web_is_off_by_default_and_the_answer_button_turns_it_on_once(ui, monkeypatch):
    repo, store, model = ui
    common = importlib.import_module("app.common")
    at = AppTest.from_file(APP, default_timeout=30).run()
    web = at.sidebar.toggle(key="web")
    assert web.value is False and web.disabled  # no key: cannot be switched on

    monkeypatch.setattr(common, "settings", Settings(_env_file=None, tavily_api_key="k"))
    for d in model.drafts:
        d.can_them_nguon = ["Bộ luật Dân sự"]
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("Câu 1?").run()
    assert not at.exception and repo.web is False
    next(b for b in at.button if "trên internet" in b.label).click().run()
    assert not at.exception and repo.web is True
    assert at.sidebar.toggle(key="web").value is False
    at.chat_input[0].set_value("Câu 3?").run()
    assert repo.web is False  # only that one question
    at.sidebar.toggle(key="web").set_value(True).run()
    at.chat_input[0].set_value("Câu 4?").run()
    assert repo.web is True
    (conv,) = store.rows.values()
    assert [m["meta"]["web"] for m in conv["messages"] if m["role"] == "assistant"] == [
        False, True, False, True]


def test_loaded_documents_are_in_a_collapsed_list(ui):
    at = AppTest.from_file(APP, default_timeout=30).run()
    box = next(e for e in at.sidebar.expander if "Văn bản đã nạp (1)" in e.label)
    assert not box.proto.expanded and "100/2015/QH13" in box.caption[0].value


def test_fusion_toggle_and_top_k_reach_the_agent(ui):
    repo, _, _ = ui
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.sidebar.toggle[0].set_value(True).run()
    at.sidebar.slider[0].set_value(8).run()
    at.chat_input[0].set_value("Câu?").run()
    assert not at.exception
    assert repo.built[-1] == ("single", True, 8)


def seed_impacts(repo):
    run = {"so_hieu": BLHS, "ten": "BỘ LUẬT HÌNH SỰ 2015", "sha256": "x",
           "groups": ["Người dưới 18 tuổi", "Pháp nhân thương mại"], "columns": ["Chương V"],
           "records": 1, "batches": 1, "downgraded": 0, "at": "2026-12-13T10:00:00"}
    repo.impact_store.save_impacts("blhs.pdf", run, [{
        "chunk_id": K1, "vi_tri": "Chương V > Điều 12 > Khoản 1",
        "doi_tuong": "Người dưới 18 tuổi", "hang_muc": "Chương V", "tac_dong": "ca_hai",
        "nguon": "van_ban", "trich": "Người từ đủ 16 tuổi trở lên",
        "giai_thich": "Tuổi bắt đầu chịu trách nhiệm hình sự"}])


def test_answer_shows_impact_heatmap_and_keeps_it_in_history(ui):
    repo, store, _ = ui
    seed_impacts(repo)
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("Bao nhiêu tuổi chịu TNHS?").run()
    assert not at.exception
    (conv,) = store.rows.values()
    (m,) = conv["messages"][1]["charts"]["impacts"]
    assert m["rows"] == ["Người dưới 18 tuổi"] and m["cells"][0][0]["hit"]
    assert any(e.label.startswith("📊 Tác động theo nhóm") for e in at.expander)
    assert len(at.get("plotly_chart")) == 1

    cell = next(s for s in at.selectbox if s.label == "Xem căn cứ của một ô")
    cell.select(cell.options[0]).run()
    assert not at.exception
    assert any("Người từ đủ 16 tuổi trở lên" in m.value for m in at.markdown)


def test_documents_chart_tab_shows_heatmap_and_estimate(ui):
    repo, _, _ = ui
    repo.taxonomy["BỘ LUẬT"] = ["Người dưới 18 tuổi"]
    repo.manifests["blhs.pdf"] = {"sha256": "x"}
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.switch_page("views/documents.py").run()
    assert not at.exception
    assert "📊 Biểu đồ" in [t.label for t in at.tabs]
    assert any(b.label.startswith("🧮 Trích tác động") for b in at.button)  # not run yet
    assert any("Ước tính: 2 lần gọi" in c.value for c in at.caption)  # Điều 12, Điều 20

    seed_impacts(repo)
    at.run()
    assert not at.exception
    assert len(at.get("plotly_chart")) == 1
    assert any(b.label == "🔁 Trích lại tác động" for b in at.button)


def test_only_admin_can_delete_a_document_after_typing_its_name(ui, monkeypatch):
    repo, _, _ = ui
    common = importlib.import_module("app.common")
    deleted = []

    class Files:
        def delete(self, source):
            deleted.append(source)
            return []

    monkeypatch.setattr(common, "get_source_files", lambda: Files())
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.switch_page("views/documents.py").run()
    assert "delete_doc" not in [b.key for b in at.button]  # no ADMIN_TOKEN: no button

    monkeypatch.setattr(common, "settings", Settings(_env_file=None, admin_token="s3cret"))
    at.run()
    at.sidebar.text_input(key="admin_input").set_value("s3cret").run()
    at.button(key="delete_doc").click().run()
    assert at.button(key="confirm_delete_doc").disabled  # name not typed yet
    at.button(key="cancel_delete_doc").click().run()
    assert "blhs.pdf" in repo.doc_rows and not deleted

    at.button(key="delete_doc").click().run()
    at.text_input(key="delete_doc_typed").set_value("blhs.pdf").run()
    at.button(key="confirm_delete_doc").click().run()
    assert not at.exception
    assert deleted == ["blhs.pdf"] and "blhs.pdf" not in repo.doc_rows and not repo.chunks
    assert any("Đã xoá blhs.pdf" in s.value for s in at.success)


def test_delete_a_document_from_the_sidebar_list(ui, monkeypatch):
    repo, _, _ = ui
    common = importlib.import_module("app.common")

    class Files:
        def delete(self, source):
            return []

    monkeypatch.setattr(common, "get_source_files", lambda: Files())
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert at.sidebar.button(key="del_doc|blhs.pdf").disabled
    assert any("ADMIN_TOKEN" in c.value for c in at.sidebar.caption)  # says how to unlock it

    monkeypatch.setattr(common, "settings", Settings(_env_file=None, admin_token="s3cret"))
    at.run()
    assert at.sidebar.button(key="del_doc|blhs.pdf").disabled  # token set, not typed yet
    at.sidebar.text_input(key="admin_input").set_value("s3cret").run()
    at.sidebar.button(key="del_doc|blhs.pdf").click().run()  # still on the chat page
    at.text_input(key="delete_doc_typed").set_value("blhs.pdf").run()
    at.button(key="confirm_delete_doc").click().run()
    assert not at.exception and "blhs.pdf" not in repo.doc_rows and not repo.chunks
    assert any("Đã xoá blhs.pdf" in x.value for x in at.success)
    assert any("Văn bản đã nạp (0)" in e.label for e in at.sidebar.expander)


def test_old_answer_citing_a_deleted_document_says_so(ui):
    repo, store, _ = ui
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("Bao nhiêu tuổi chịu TNHS?").run()
    repo.ingest_writer.delete_document("blhs.pdf")
    common = importlib.import_module("app.common")
    common.chunks_by_id.clear()
    at.run()
    assert not at.exception
    assert any("đã bị xoá khỏi kho" in c.value for c in at.caption)


def test_headers_empty_states_and_document_table(ui):
    repo, _, _ = ui
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert at.title[0].value == "⚖️ Trợ lý văn bản pháp luật"
    assert not {"Hôm nay", "Hôm qua", "Cũ hơn"} & {c.value for c in at.sidebar.caption}
    at.switch_page("views/documents.py").run()
    assert at.title[0].value == "📂 Tài liệu" and not at.exception
    (table,) = at.dataframe
    assert list(table.value.columns) == ["Trạng thái", "Loại", "Số hiệu", "Tên", "Số chunk",
                                         "Ngày nạp"]
    at.switch_page("views/inspector.py").run()
    assert at.title[0].value == "🔍 Chunk inspector"

    repo.doc_rows.clear()  # empty store: every page says what to do next
    st.cache_data.clear()
    at.switch_page("views/chat.py").run()
    assert any("Bước tiếp theo" in i.value for i in at.info)
    at.switch_page("views/documents.py").run()
    assert any("Bước tiếp theo" in i.value for i in at.info)


def test_history_grouped_by_day_and_many_warnings_folded(ui):
    _, store, _ = ui
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("Câu 1?").run()
    assert {"Hôm nay", "Hôm qua", "Cũ hơn"} & {c.value for c in at.sidebar.caption}  # fake clock

    def page():
        from app import render

        render.warnings(["một", "hai", "ba"])

    folded = AppTest.from_function(page).run()
    assert not folded.warning and folded.expander[0].label.startswith("⚠️ 3 cảnh báo")


def test_web_step_lists_links_with_source_tags():
    def page():
        from app import render

        render.step({"type": "web", "node": "tools", "content": "Tra web (ngoài kho): 3 trang",
                     "data": {"pages": [
                         {"tieu_de": "BLDS 2015", "url": "https://vbpl.vn/a", "chinh_thuc": True},
                         {"tieu_de": "Bài báo", "url": "https://bao.vn/b (x)", "chinh_thuc": False,
                          "nghi_chen_lenh": True},
                         {"tieu_de": "Lạ", "url": "javascript:alert(1)", "chinh_thuc": False}]}})

    at = AppTest.from_function(page).run()
    text = "\n".join(m.value for m in at.markdown)
    assert "🌐 **Web**" in text
    assert "[BLDS 2015](https://vbpl.vn/a) · :gray[🏛️ chính thức]" in text
    assert "(https://bao.vn/b%20(x%29)" in text  # space and ")" cannot end the link early
    assert "đã cắt câu ra lệnh" in text
    assert "javascript:" not in text and "- Lạ ·" in text


# ---- Sprint 8: map tab -------------------------------------------------------------------

def map_doc(repo, monkeypatch, **keys):
    """A planning decision with extracted map data; keys go into Settings."""
    from src.application.ingestion.plan_map import run_plan_for_document
    from tests.test_plan_map import CHUNKS, good_llm

    common = importlib.import_module("app.common")
    for c in CHUNKS:
        repo.chunks[c.id] = c
    repo.doc_rows = {"qd5400.pdf": {"so_hieu": "5400/QĐ-UBND", "ten": "QĐ 5400",
                                    "loai_van_ban": "QUYẾT ĐỊNH", "so_chunk": len(CHUNKS)}}
    repo.manifests["qd5400.pdf"] = {"sha256": "abc"}
    repo.taxonomy["QUYẾT ĐỊNH"] = ["Cư dân hiện hữu"]
    monkeypatch.setattr(common, "settings", Settings(_env_file=None, **keys))
    return lambda: run_plan_for_document("qd5400.pdf", repo, good_llm())


def map_tab(at):
    return next((t for t in at.tabs if t.label == "🗺️ Bản đồ"), None)


def test_map_runs_even_when_the_heatmap_cannot(ui, monkeypatch):
    repo, _, _ = ui
    map_doc(repo, monkeypatch, vietmap_tile_key="t")
    repo.taxonomy.clear()  # groups not approved yet: no heatmap, the map still can run
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.switch_page("views/documents.py").run()
    assert not at.exception
    assert any(b.label == "🧮 Trích dữ liệu bản đồ (gọi LLM)" for b in at.button)


def test_map_tab_hidden_without_tile_key(ui, monkeypatch):
    repo, _, _ = ui
    map_doc(repo, monkeypatch)()
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.switch_page("views/documents.py").run()
    assert not at.exception and map_tab(at) is None
    assert any("VIETMAP_TILE_KEY" in c.value for c in at.caption)  # says how to turn it on


def test_map_tab_embeds_the_map_without_the_services_key(ui, monkeypatch):
    repo, _, _ = ui
    extract = map_doc(repo, monkeypatch, vietmap_tile_key="tile-PUBLIC",
                      vietmap_services_key="services-SECRET")
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.switch_page("views/documents.py").run()
    tab = map_tab(at)
    assert tab is not None and not at.exception
    assert any("Bước tiếp theo" in i.value for i in tab.info)  # no data yet: what to do next
    assert any("bản đồ" in b.label for b in at.button)  # one click: heatmap + map
    assert any("(heatmap 2 + bản đồ 1)" in c.value for c in at.caption)  # one summed estimate

    extract()
    at.run()
    assert not at.exception
    frames = [e for e in map_tab(at) if getattr(e, "type", None) == "iframe"]
    assert len(frames) == 1
    page = str(frames[0].proto)
    assert "tile-PUBLIC" in page and "services-SECRET" not in page
    hint = next(i.value for i in map_tab(at).info if "chưa có vị trí" in i.value)
    assert "--geocode" in hint and "📍" not in hint  # never names the admin-only button
    assert "geocode|qd5400.pdf" not in [b.key for b in at.button]  # admin only


def test_admin_geocodes_from_the_map_tab(ui, monkeypatch):
    repo, _, _ = ui
    map_doc(repo, monkeypatch, vietmap_tile_key="t", vietmap_services_key="s",
            admin_token="s3cret")()
    from tests.test_plan_map import FakeGeocoder

    map_view = importlib.import_module("app.map_view")
    coder = FakeGeocoder({"phường Phan Thiết, tỉnh Lâm Đồng": {
        "lat": 10.93, "lng": 108.1, "dia_chi": "Phường Phan Thiết"}})
    monkeypatch.setattr(map_view, "geocoder", lambda settings: coder)
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.sidebar.text_input(key="admin_input").set_value("s3cret").run()
    at.switch_page("views/documents.py").run()
    at.button(key="geocode|qd5400.pdf").click().run()
    assert not at.exception
    assert any("Tìm được 1" in s.value for s in at.success)
    assert sum(f.get("nguon") == "geocode" for f in repo.plan_rows) == 1


def test_extraction_places_items_without_the_admin_code(ui, monkeypatch):
    repo, _, _ = ui
    map_doc(repo, monkeypatch, vietmap_tile_key="t", vietmap_services_key="s")
    repo.taxonomy.clear()  # the map alone: one scripted LLM
    from tests.test_plan_map import FakeGeocoder, good_llm

    map_view = importlib.import_module("app.map_view")
    coder = FakeGeocoder({"phường Phan Thiết, tỉnh Lâm Đồng": {
        "lat": 10.93, "lng": 108.1, "dia_chi": "Phường Phan Thiết"}})
    monkeypatch.setattr(map_view, "geocoder", lambda settings: coder)
    monkeypatch.setattr("src.bootstrap.get_llm", lambda settings: good_llm())
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.switch_page("views/documents.py").run()
    at.button(key="extract|qd5400.pdf").click().run()
    assert not at.exception
    assert any(f.get("nguon") == "geocode" for f in repo.plan_rows)
    assert not any("chưa có vị trí nào" in i.value for i in map_tab(at).info)
