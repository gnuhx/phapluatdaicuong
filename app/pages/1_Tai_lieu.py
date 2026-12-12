"""Nạp tài liệu: xem trước chunk, hoặc nạp thật với 3 điểm người duyệt."""

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pymupdf  # noqa: E402
import streamlit as st  # noqa: E402
from langgraph.types import Command  # noqa: E402

from src.config.settings import get_settings  # noqa: E402
from src.ingestion.loaders import SUPPORTED  # noqa: E402
from src.ingestion.pipeline import prepare  # noqa: E402
from src.ingestion.review_graph import build_ingest_graph, make_deps  # noqa: E402
from src.llm.factory import MissingConfig  # noqa: E402
from src.retrieval.mongo_repository import MongoVectorRepository  # noqa: E402

TYPES = ["BỘ LUẬT", "LUẬT", "NGHỊ ĐỊNH", "THÔNG TƯ", "QUYẾT ĐỊNH", "KHÁC"]
STATUS = {"indexed": "Đã nạp", "skipped": "File không đổi, bỏ qua", "preview": "Xem trước",
          "cancelled": "Đã dừng, hãy tải bản chữ khác lên"}

settings = get_settings()
st.set_page_config(page_title="Tài liệu", page_icon="📂", layout="wide")
st.title("📂 Tài liệu")
st.caption("File không đổi được bỏ qua nhờ so hash, không tốn tiền embed.")


@st.cache_resource
def get_graph(preview: bool):
    # Cached so paused threads survive Streamlit reruns.
    return build_ingest_graph(make_deps(settings, preview))


def step(payload) -> None:
    job = st.session_state.job
    config = {"configurable": {"thread_id": job["thread"]}}
    with st.spinner("Đang xử lý (bản scan mất vài phút ở lần đầu)…"):
        state = get_graph(job["preview"]).invoke(payload, config)
    job["state"] = {k: v for k, v in state.items() if k != "__interrupt__"}
    job["question"] = state["__interrupt__"][0].value if "__interrupt__" in state else None


def resume(answer: dict) -> None:
    step(Command(resume=answer))
    st.rerun()


def auto_approve() -> None:
    """Accept the default at every remaining checkpoint."""
    # LangGraph treats an empty resume value as "no answer", so send something.
    while st.session_state.job["question"]:
        step(Command(resume={"ok": True}))
    st.rerun()


@st.cache_resource
def get_repo():
    try:
        return MongoVectorRepository.connect(settings)
    except MissingConfig:
        return None  # no MONGODB_URI: preview-only mode


def pending_queue() -> None:
    """Groups found after the taxonomy was approved wait here instead of entering silently."""
    repo = get_repo()
    if repo is None:
        return
    try:
        pending = repo.pending_groups()
    except Exception as exc:  # unreachable database must not break the upload flow
        st.caption(f"Không đọc được hàng chờ nhóm mới ({type(exc).__name__}).")
        return
    if not pending:
        return
    with st.expander(f"🆕 Nhóm mới cần duyệt ({len(pending)})", expanded=True):
        st.caption("AI gặp các nhóm này sau khi danh sách đã được duyệt. "
                   "Thêm vào danh sách chính thức hoặc bỏ đi.")
        for loai in sorted({p["loai_van_ban"] for p in pending}):
            st.markdown(f"**{loai}** · đang có: {', '.join(repo.groups(loai) or []) or '(trống)'}")
            for p in (p for p in pending if p["loai_van_ban"] == loai):
                name, src, ok, no = st.columns([3, 3, 1, 1])
                name.write(p["group"])
                src.caption(", ".join(p.get("sources", [])))
                key = f"{loai}|{p['group']}"
                if ok.button("Thêm", key=f"ok|{key}"):
                    repo.resolve_pending_group(loai, p["group"], approve=True)
                    st.rerun()
                if no.button("Bỏ", key=f"no|{key}"):
                    repo.resolve_pending_group(loai, p["group"], approve=False)
                    st.rerun()


pending_queue()

uploaded = st.file_uploader("Kéo thả file vào đây", type=[s[1:] for s in SUPPORTED])
existing = sorted(p.name for p in settings.data_dir.glob("*") if p.suffix.lower() in SUPPORTED)
chosen = st.selectbox("Hoặc chọn file đã có", existing, index=None, placeholder="Chọn file…")
left, right = st.columns(2)
preview = left.checkbox("Chỉ xem trước chunk (không embed)", value=True)
auto = right.checkbox("Tự duyệt hết", value=False)

if st.button("Bắt đầu", type="primary", disabled=not (uploaded or chosen)):
    if uploaded:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        path = settings.data_dir / Path(uploaded.name).name
        path.write_bytes(uploaded.getvalue())
    else:
        path = settings.data_dir / chosen
    st.session_state.job = {"thread": uuid.uuid4().hex, "path": str(path), "preview": preview,
                            "question": None, "state": {}}
    try:
        step({"path": str(path), "auto": auto, "force": False})
    except MissingConfig as exc:
        del st.session_state["job"]
        st.error(f"{exc} Điền theo .env.example, hoặc bật 'Chỉ xem trước chunk'.")

job = st.session_state.get("job")
if not job:
    st.stop()

path = Path(job["path"])
st.divider()
st.subheader(path.name)
q = job["question"]

if q:
    with st.container(border=True):
        st.markdown(f"#### {q['title']}")
        if q["step"] == "meta":
            m = q["meta"]
            with st.form("meta"):
                ten = st.text_input("Tên văn bản", m["ten"])
                a, b, c = st.columns(3)
                loai = a.selectbox("Loại", TYPES, TYPES.index(m["loai_van_ban"]))
                so = b.text_input("Số hiệu", m["so_hieu"] or "")
                ngay = c.text_input("Ngày ban hành (YYYY-MM-DD)", m["ngay_ban_hanh"] or "")
                co_quan = st.text_input("Cơ quan ban hành", m["co_quan"] or "")
                if st.form_submit_button("✅ Duyệt", type="primary"):
                    resume({"meta": {"ten": ten, "loai_van_ban": loai, "so_hieu": so or None,
                                     "ngay_ban_hanh": ngay or None, "co_quan": co_quan or None}})
        elif q["step"] == "quality":
            st.warning(q["message"])
            page = st.selectbox("Xem thử trang", q["bad_pages"])
            with pymupdf.open(path) as pdf:
                a, b = st.columns(2)
                a.image(pdf[page - 1].get_pixmap(dpi=80).tobytes("png"), caption="Ảnh trang")
                b.text_area("Chữ máy đọc được khi chưa OCR", pdf[page - 1].get_text(), height=500)
            options = {"ocr": "OCR lại các trang này", "skip": "Bỏ các trang này",
                       "cancel": "Dừng, tôi sẽ tải bản chữ khác"}
            if not q["can_ocr"]:
                options.pop("ocr")
                st.info("Muốn OCR, chạy: bash scripts/setup_ocr.sh")
            choice = st.radio("Xử lý thế nào?", list(options), format_func=options.get)
            if st.button("✅ Duyệt", type="primary"):
                resume({"choice": choice})
        elif q["step"] == "groups":
            st.caption("Mỗi dòng một nhóm. Duyệt một lần cho loại văn bản này.")
            text = st.text_area("Nhóm đối tượng", "\n".join(q["groups"]), height=220)
            if st.button("✅ Duyệt", type="primary"):
                resume({"groups": text.splitlines()})
        if st.button("⏩ Tự duyệt các bước còn lại"):
            auto_approve()
    st.stop()

state = job["state"]
st.success(f"{STATUS.get(state.get('status'), 'Xong')} · {state.get('chunks', 0)} chunk · "
           f"{state.get('tokens', 0)} token embed")
for w in state.get("warnings", []):
    st.warning(w)

if state.get("status") in ("preview", "indexed"):
    skip = state["bad_pages"] if state.get("ocr_choice") == "skip" else None
    doc = prepare(path, settings, skip_pages=skip)
    st.dataframe(
        [{"id": c.id, "vị trí": " > ".join(c.metadata["path"]), "tiêu đề": c.metadata["tieu_de"],
          "trang": c.metadata["page"], "ký tự": len(c.text), "ocr": c.metadata["ocr"],
          "cách cắt": c.metadata["chunk_strategy"]} for c in doc.chunks],
        hide_index=True,
    )
    pick = st.selectbox("Xem nguyên văn chunk", range(len(doc.chunks)),
                        format_func=lambda i: doc.chunks[i].id)
    st.code(doc.chunks[pick].text, language=None, wrap_lines=True)
    st.json(doc.chunks[pick].metadata, expanded=False)
    with st.expander(f"Phần đã bỏ khi làm sạch ({len(doc.dropped)})"):
        st.dataframe([{"lý do": d.reason, "trang": d.page, "nội dung": d.text[:300]}
                      for d in doc.dropped], hide_index=True)
