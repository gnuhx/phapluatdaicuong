from streamlit.testing.v1 import AppTest

from src.config.settings import ROOT
from tests.conftest import raw_file


def test_documents_page_preview_flow():
    raw_file("company_faq.txt")
    at = AppTest.from_file(str(ROOT / "app/pages/1_Tai_lieu.py"), default_timeout=60).run()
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
