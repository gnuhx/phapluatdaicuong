"""Chunk inspector: how each document was cut, with full text and metadata per chunk."""

from __future__ import annotations

import streamlit as st

from app.common import documents, get_stores, page_header
from src.domain.text import fold


@st.cache_data(ttl=60, show_spinner=False)
def rows(source: str) -> list[dict]:
    return [{"id": c.id, "text": c.text, "metadata": c.metadata}
            for c in get_stores().chunk_store.list_chunks(source)]


page_header("🔍", "Chunk inspector", "Xem hệ thống đã cắt tài liệu thành những chunk nào. "
            "Bấm một dòng để xem nguyên văn và metadata.")

docs = documents()
if get_stores() is None or not docs:
    st.info("Chưa có văn bản nào để xem (hoặc chưa kết nối MongoDB). Bước tiếp theo: nạp "
            "tài liệu ở **📂 Tài liệu → ⬆️ Nạp tài liệu**.", icon="📭")
    st.stop()

names = {d["source"]: f"{d.get('so_hieu') or d['source']} · {d.get('ten') or ''}" for d in docs}
left, right = st.columns([2, 3])
source = left.selectbox("Văn bản", list(names), format_func=names.get)
query = right.text_input("Tìm theo tiêu đề / số Điều", placeholder="vd: Điều 12, thử việc")

chunks = rows(source)
if query.strip():
    wanted = fold(query)
    chunks = [c for c in chunks if wanted in fold(" ".join(c["metadata"].get("path", [])) + " "
                                                  + (c["metadata"].get("tieu_de") or ""))]
st.caption(f"{len(chunks)} chunk")

table = [{"id": c["id"], "vị trí": " > ".join(c["metadata"].get("path", [])),
          "tiêu đề": c["metadata"].get("tieu_de"), "trang": c["metadata"].get("page"),
          "ký tự": len(c["text"]), "ocr": bool(c["metadata"].get("ocr")),
          "sửa đổi": bool(c["metadata"].get("sua_doi")),
          "cách cắt": c["metadata"].get("chunk_strategy")} for c in chunks]
picked = st.dataframe(table, hide_index=True, on_select="rerun", selection_mode="single-row",
                      key=f"inspector|{source}|{query}")

selected = picked.selection.rows if picked else []
if selected:
    c = chunks[selected[0]]
    st.markdown(f"#### {c['id']}")
    text_col, meta_col = st.columns([3, 2])
    text_col.code(c["text"], language=None, wrap_lines=True)
    meta_col.json(c["metadata"], expanded=True)
else:
    st.caption("Chọn một dòng trong bảng để xem nguyên văn.")
