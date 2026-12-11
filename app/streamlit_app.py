"""Streamlit entry point. Run: streamlit run app/streamlit_app.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st  # noqa: E402

st.set_page_config(page_title="Trợ lý văn bản pháp luật", page_icon="⚖️", layout="wide")
st.title("⚖️ Trợ lý văn bản pháp luật")
st.info("Trang chat sẽ làm ở Sprint 3. Hiện có trang **Tài liệu** để nạp và duyệt văn bản.")
st.page_link("pages/1_Tai_lieu.py", label="Mở trang Tài liệu", icon="📂")
