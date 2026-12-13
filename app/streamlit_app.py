"""Streamlit entry point. Run: streamlit run app/streamlit_app.py

Calls the LangGraph graph directly (no API in between). Pages live in app/views/; this file
only sets up navigation and the shared sidebar.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st  # noqa: E402

from app.common import CHAT_PAGE, DOCS_PAGE, init_state, sidebar  # noqa: E402

st.set_page_config(page_title="Trợ lý văn bản pháp luật", page_icon="⚖️", layout="wide")
init_state()
page = st.navigation([
    st.Page(CHAT_PAGE, title="Chat", icon="💬", default=True),
    st.Page(DOCS_PAGE, title="Tài liệu", icon="📂"),
    st.Page("views/inspector.py", title="Chunk inspector", icon="🔍"),
])
sidebar()
page.run()
