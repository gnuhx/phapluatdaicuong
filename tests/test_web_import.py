"""Import a law found on the web (Sprint 7 card 4, D-034). No network: fakes and MockTransport."""

from __future__ import annotations

import importlib

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from src.application.documents.web_import import ImportedFile, download_original
from src.domain.errors import DocumentError
from src.domain.web import FetchedFile, file_links, is_preferred, safe_filename
from src.infrastructure.settings import Settings
from src.infrastructure.web.fetcher import HttpFetcher
from tests.test_app import APP, ui  # noqa: F401 (fixture)

DOMAINS = ["vbpl.vn", "gov.vn"]
PDF = b"%PDF-1.7\n...bo luat dan su..."
PAGE = "https://vbpl.vn/TW/Pages/vbpq-toanvan.aspx?ItemID=95942"
HTML = ("<html><a href='https://luatsu.vn/blds.pdf'>bản luật sư</a>"
        "<a href=\"/FileData/TW/Lists/vbpq/Attachments/95942/VanBanGoc_BLDS%202015.pdf\">Gốc</a>"
        "<a onclick=\"dl(&quot;/x/BLDS.doc&quot;)\">Word</a></html>").encode()


class FakeFetcher:
    def __init__(self, responses: dict[str, bytes]):
        self.responses, self.calls = responses, []

    def fetch(self, url, max_bytes):
        self.calls.append(url)
        if url not in self.responses:
            raise DocumentError(f"404 {url}")
        return FetchedFile(url, "", self.responses[url])


class FakeFiles:
    def __init__(self, existing=()):
        self.saved: dict[str, bytes] = {n: b"old" for n in existing}

    def exists(self, name):
        return name in self.saved

    def save(self, name, data):
        assert name not in self.saved
        self.saved[name] = data
        return f"/data/raw/{name}"

    def delete(self, source):
        return []


GOC = "https://vbpl.vn/FileData/TW/Lists/vbpq/Attachments/95942/VanBanGoc_BLDS%202015.pdf"


# ---- domain ---------------------------------------------------------------------------

def test_file_links_resolve_and_put_pdf_first():
    assert file_links(HTML.decode(), PAGE) == [
        "https://luatsu.vn/blds.pdf", GOC, "https://vbpl.vn/x/BLDS.doc"]


def test_safe_filename_has_no_folders_or_accents():
    assert safe_filename(GOC) == "vanbangoc_blds-2015.pdf"
    assert safe_filename("https://vbpl.vn/a/..%2F..%2Fetc%2Fpasswd") == "passwd.pdf"
    assert safe_filename("https://vbpl.vn/") == "van-ban.pdf"


# ---- use case -------------------------------------------------------------------------

def test_official_page_links_the_original_pdf():
    fetcher, files = FakeFetcher({PAGE: HTML, GOC: PDF}), FakeFiles()
    got = download_original(PAGE, fetcher, files, DOMAINS)
    assert got == ImportedFile("vanbangoc_blds-2015.pdf", PAGE, GOC)
    assert files.saved["vanbangoc_blds-2015.pdf"] == PDF
    assert "https://luatsu.vn/blds.pdf" not in fetcher.calls  # unofficial link never fetched


def test_page_that_is_itself_a_pdf():
    url = "https://moj.gov.vn/vb/blds.pdf"
    got = download_original(url, FakeFetcher({url: PDF}), FakeFiles(), DOMAINS)
    assert got.file_url == url and got.name == "blds.pdf"


def test_unofficial_page_is_refused_before_any_download():
    fetcher = FakeFetcher({})
    with pytest.raises(DocumentError, match="trang nhà nước"):
        download_original("https://luatsu.vn/blds", fetcher, FakeFiles(), DOMAINS)
    assert fetcher.calls == []


def test_no_original_file_is_reported_and_html_is_not_imported():
    files = FakeFiles()
    with pytest.raises(DocumentError, match="Không tìm thấy file gốc"):
        download_original(PAGE, FakeFetcher({PAGE: b"<html>chi co HTML</html>"}), files, DOMAINS)
    word = b"<a href='/x/BLDS.docx'>Word</a>"
    with pytest.raises(DocumentError, match="bản Word"):
        download_original(PAGE, FakeFetcher({PAGE: word}), files, DOMAINS)
    fake_pdf = b"<a href='/x/a.pdf'>pdf</a>"  # link says .pdf but serves an HTML error page
    with pytest.raises(DocumentError, match="Không tìm thấy file gốc"):
        download_original(PAGE, FakeFetcher({PAGE: fake_pdf, "https://vbpl.vn/x/a.pdf":
                                             b"<html>loi</html>"}), files, DOMAINS)
    assert files.saved == {}


def test_existing_name_is_never_overwritten():
    files = FakeFiles(existing=["vanbangoc_blds-2015.pdf"])
    got = download_original(PAGE, FakeFetcher({PAGE: HTML, GOC: PDF}), files, DOMAINS)
    assert got.name.startswith("vanbangoc_blds-2015-") and files.saved[got.name] == PDF
    assert files.saved["vanbangoc_blds-2015.pdf"] == b"old"
    again = download_original(PAGE, FakeFetcher({PAGE: HTML, GOC: PDF}), files, DOMAINS)
    assert again.existed and again.name == got.name


# ---- adapters -------------------------------------------------------------------------

def fetcher_with(handler):
    return HttpFetcher(lambda u: is_preferred(u, DOMAINS),
                       client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_fetcher_follows_redirects_only_to_allowed_hosts():
    def handler(request):
        if request.url.path == "/a":
            return httpx.Response(302, headers={"location": "/b.pdf"})
        if request.url.path == "/b.pdf":
            return httpx.Response(200, content=PDF)
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/"})

    got = fetcher_with(handler).fetch("https://vbpl.vn/a", 10_000)
    assert got.url == "https://vbpl.vn/b.pdf" and got.body == PDF
    with pytest.raises(DocumentError, match="ngoài danh sách"):
        fetcher_with(handler).fetch("https://vbpl.vn/evil", 10_000)
    with pytest.raises(DocumentError, match="ngoài danh sách"):
        fetcher_with(handler).fetch("file:///etc/passwd", 10_000)


def test_fetcher_caps_the_size():
    big = fetcher_with(lambda r: httpx.Response(200, content=b"%PDF" + b"0" * 5000))
    with pytest.raises(DocumentError, match="lớn hơn"):
        big.fetch("https://vbpl.vn/big.pdf", 1000)


def test_local_source_files_save_never_overwrites(tmp_path):
    from src.infrastructure.documents.source_files import LocalSourceFiles

    files = LocalSourceFiles(tmp_path, ocr=None)
    path = files.save("../../escape.pdf", PDF)
    assert path == str(tmp_path / "escape.pdf") and files.exists("escape.pdf")
    with pytest.raises(FileExistsError):
        files.save("escape.pdf", b"other")


# ---- UI -------------------------------------------------------------------------------

def _web_answer_page(admin: bool):
    def page(admin, official_url):
        import streamlit as st

        from app import render
        from src.domain.contracts import LegalAnswer

        st.session_state.admin_ok = admin
        ans = LegalAnswer(tom_tat="t", theo_van_ban=[], nhan_dinh=[], can_them_nguon=[],
                          cau_hoi_goi_y=[], tu_web=[
                              {"noi_dung": "a", "url": official_url, "trich": "x",
                               "chinh_thuc": True},
                              {"noi_dung": "b", "url": "https://luatsu.vn/b", "trich": "y"}])
        render.answer(ans.model_dump(), "t|1", "Trẻ 5 tuổi gây tai nạn?")

    return AppTest.from_function(page, kwargs={"admin": admin, "official_url": GOC})


def test_import_button_only_for_admin_and_official_sources(monkeypatch):
    common = importlib.import_module("app.common")
    monkeypatch.setattr(common, "is_admin", lambda: True)
    monkeypatch.setattr("app.render.is_admin", lambda: True)
    at = _web_answer_page(True).run()
    labels = [b.label for b in at.button]
    assert labels == ["📥 Nạp văn bản này vào kho · vbpl.vn"]
    monkeypatch.setattr("app.render.is_admin", lambda: False)
    assert not _web_answer_page(False).run().button


def test_documents_page_imports_then_runs_the_review_flow(ui, monkeypatch, tmp_path):  # noqa: F811
    common = importlib.import_module("app.common")
    monkeypatch.setattr(common, "settings", Settings(_env_file=None, admin_token="s3cret",
                                                     data_dir=tmp_path))
    calls = []

    def fake_import(url, settings):
        calls.append(url)
        (tmp_path / "blds.pdf").write_bytes(PDF)
        return ImportedFile("blds.pdf", url, GOC)

    monkeypatch.setattr("src.bootstrap.import_from_web", fake_import)

    at = AppTest.from_file(APP, default_timeout=30).run()
    at.session_state.web_import = {"url": PAGE, "question": "Trẻ 5 tuổi gây tai nạn?"}
    at.switch_page("views/documents.py").run()
    assert any("Cần mã quản trị" in w.value for w in at.warning)  # not admin yet
    at.sidebar.text_input(key="admin_input").set_value("s3cret").run()
    assert at.button(key="web_import_go")
    at.button(key="web_import_go").click().run()
    assert calls == [PAGE] and not at.exception
    # The import goes into the normal flow: without OpenAI/Mongo keys it stops at config,
    # i.e. it never embeds without the checkpoints (preview=False, auto=False).
    assert any(".env.example" in e.value for e in at.error)
    at.button(key="web_import_cancel").click().run()
    assert "web_import" not in at.session_state


def test_after_import_the_old_question_is_asked_again(ui, monkeypatch, tmp_path):  # noqa: F811
    common = importlib.import_module("app.common")
    monkeypatch.setattr(common, "settings", Settings(_env_file=None, admin_token="s3cret",
                                                     data_dir=tmp_path))
    law = tmp_path / "blds.txt"
    law.write_text("BỘ LUẬT DÂN SỰ\nĐiều 586. Năng lực chịu trách nhiệm bồi thường\n"
                   "1. Người chưa đủ mười lăm tuổi gây thiệt hại thì cha, mẹ phải bồi thường.\n",
                   encoding="utf-8")
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.session_state.web_import = {"url": PAGE, "question": "Trẻ 5 tuổi gây tai nạn?"}
    at.session_state.job = {"thread": "t", "path": str(law), "preview": False, "question": None,
                            "state": {"status": "indexed", "chunks": 1}, "web": PAGE,
                            "ask_again": "Trẻ 5 tuổi gây tai nạn?"}
    at.switch_page("views/documents.py").run()
    at.sidebar.text_input(key="admin_input").set_value("s3cret").run()
    at.button(key="ask_again").click().run()
    assert not at.exception
    assert "web_import" not in at.session_state
    assert any(m.value == "Trẻ 5 tuổi gây tai nạn?" for m in at.markdown)  # asked in the chat
