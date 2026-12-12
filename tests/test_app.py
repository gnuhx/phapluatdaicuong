import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from src.config.settings import ROOT, get_settings
from src.retrieval.mongo_repository import MongoVectorRepository
from tests.conftest import FakeRepo, raw_file

PAGE = str(ROOT / "app/pages/1_Tai_lieu.py")


@pytest.fixture(autouse=True)
def no_real_services(monkeypatch):
    """The page reads .env through get_settings(): blank the keys so nothing real is called."""
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()
    st.cache_resource.clear()
    yield
    get_settings.cache_clear()
    st.cache_resource.clear()


def test_documents_page_preview_flow():
    raw_file("company_faq.txt")
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    assert not at.exception
    at.selectbox[0].select("company_faq.txt")
    at.run()
    at.button[0].click().run()
    assert not at.exception
    assert "①" in at.markdown[0].value or any("①" in m.value for m in at.markdown)
    auto = next(b for b in at.button if "Tự duyệt" in b.label)
    auto.click().run()
    assert not at.exception
    assert "Xem trước" in at.success[0].value


def test_pending_groups_can_be_approved_or_rejected(monkeypatch):
    repo = FakeRepo()
    repo.taxonomy["BỘ LUẬT"] = ["Người phạm tội"]
    repo.add_pending_groups("BỘ LUẬT", ["Người lao động", "Người nghỉ phép"], "labor.md")
    monkeypatch.setattr(MongoVectorRepository, "connect", classmethod(lambda cls, s: repo))

    at = AppTest.from_file(PAGE, default_timeout=60).run()
    assert not at.exception
    assert any("Nhóm mới cần duyệt (2)" in e.label for e in at.expander)
    next(b for b in at.button if b.key == "ok|BỘ LUẬT|Người lao động").click().run()
    next(b for b in at.button if b.key == "no|BỘ LUẬT|Người nghỉ phép").click().run()
    assert not at.exception
    assert repo.taxonomy["BỘ LUẬT"] == ["Người phạm tội", "Người lao động"]
    assert repo.pending == []
    assert [r["approved"] for r in repo.reviews] == [True, False]
    assert not at.expander  # queue empty: the box disappears
