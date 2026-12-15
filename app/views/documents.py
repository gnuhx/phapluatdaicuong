"""Tài liệu: browse the table of contents + suggestions, or upload with 3 human checkpoints."""

from __future__ import annotations

import uuid
from pathlib import Path

import httpx
import pymupdf
import streamlit as st
from langgraph.types import Command

from app.charts import impact_section, land_use_section
from app.common import (
    CHAT_PAGE,
    ask,
    chunks_by_id,
    documents,
    get_charts,
    get_service,
    get_source_files,
    get_stores,
    is_admin,
    page_header,
    prefill,
    settings,
)
from app.map_view import auto_geocode, map_section, map_tab_wanted
from src.application.documents.deletion import delete_document
from src.application.ingestion.impacts import run_for_document
from src.application.ingestion.plan_map import is_plan_document, run_plan_for_document
from src.application.ingestion.review_graph import build_ingest_graph
from src.application.research.presenter import suggestion_tiers, toc_groups
from src.bootstrap import (
    chat_counter,
    get_llm,
    import_from_web,
    make_deps,
    map_config,
    prepare,
)
from src.domain.errors import DocumentError, MissingConfig
from src.domain.models import SUPPORTED
from src.domain.text import strip_breadcrumb

TYPES = ["BỘ LUẬT", "LUẬT", "NGHỊ ĐỊNH", "THÔNG TƯ", "QUYẾT ĐỊNH", "KHÁC"]
STATUS = {"indexed": "Đã nạp", "skipped": "File không đổi, bỏ qua", "preview": "Xem trước",
          "cancelled": "Đã dừng, hãy tải bản chữ khác lên"}


# ---- browse: table of contents + suggestions ----------------------------------------

@st.dialog("Nguyên văn", width="large")
def show_section(van_ban: str, entry: dict[str, str]) -> None:
    st.markdown(f"**{entry['label']}** · {entry['title']}")
    try:
        section = get_service().get_section(van_ban, entry["label"])
        if section.get("ghi_chu"):
            st.caption(section["ghi_chu"])
        for c in section["chunks"]:
            st.markdown(c["noi_dung"])
            for note in c.get("sua_doi") or []:
                st.caption(f"✏️ Sửa đổi: {note}")
    except (DocumentError, MissingConfig):
        # Labels outside the legal pattern (e.g. handbook headings): open the chunk itself.
        found = get_stores().chunk_store.get_by_ids([entry["chunk_id"]])
        st.markdown(strip_breadcrumb(found[0].text) if found else "Không tìm thấy đoạn này.")
    if st.button("💬 Hỏi về mục này", type="primary"):
        prefill(f"{entry['label']} của {van_ban} quy định gì?")
        st.switch_page(CHAT_PAGE)


def browse() -> None:
    if done := st.session_state.pop("deleted_doc", None):
        st.success(f"Đã xoá {done[0]} khỏi kho ({done[1]} file trên đĩa).")
    stores = get_stores()
    docs = documents()
    if stores is None or not docs:
        st.info("Chưa có văn bản nào trong kho (hoặc chưa kết nối MongoDB). Bước tiếp theo: "
                "mở tab **⬆️ Nạp tài liệu**, chọn file, duyệt rồi nạp.", icon="📭")
        return
    st.dataframe(document_table(docs), hide_index=True, width="stretch")
    names = {d["source"]: f"{d.get('so_hieu') or d['source']} · {d.get('ten') or ''}"
             for d in docs}
    source = st.selectbox("Văn bản", list(names), format_func=names.get)
    doc = stores.catalog.get_document(source) or {}
    van_ban = doc.get("so_hieu") or source
    a, b, c = st.columns(3)
    a.metric("Loại", doc.get("loai_van_ban") or "—")
    b.metric("Chunk", doc.get("so_chunk") or 0)
    c.metric("Số trang", doc.get("so_trang") or "—")
    if is_admin():
        st.button("🗑 Xoá tài liệu này", key="delete_doc", on_click=ask_delete_doc,
                  args=(source,), help="Xoá khỏi kho: chunk, biểu đồ, mục lục, file gốc, S3.")
    if st.session_state.get("doc_to_delete") and is_admin():
        confirm_delete_doc(st.session_state.doc_to_delete)

    labels = ["📑 Mục lục & câu gợi ý", "📊 Biểu đồ"]
    with_map = map_tab_wanted(is_plan_document(doc))
    tabs = st.tabs([*labels, "🗺️ Bản đồ"] if with_map else labels)
    with tabs[1]:
        charts(source, doc)
    with tabs[0]:
        toc_and_suggestions(source, doc, van_ban)
    if with_map:
        with tabs[2]:
            map_section(source)


def document_table(docs: list[dict]) -> list[dict]:
    return [{"Trạng thái": "✅ Đã nạp", "Loại": d.get("loai_van_ban") or "—",
             "Số hiệu": d.get("so_hieu") or "—", "Tên": d.get("ten") or d["source"],
             "Số chunk": d.get("so_chunk") or 0,
             "Ngày nạp": (d.get("indexed_at") or "")[:10] or "—"} for d in docs]


def ask_delete_doc(source: str) -> None:
    st.session_state.doc_to_delete = source


@st.dialog("Xoá tài liệu khỏi kho?")
def confirm_delete_doc(source: str) -> None:
    st.markdown(f"Sắp xoá **{source}**: mọi chunk, mục lục, câu gợi ý, ma trận tác động, "
                "file gốc, cache OCR và bản trên S3. Agent sẽ không trích được nữa. "
                "Không hoàn tác được.")
    typed = st.text_input("Gõ lại tên file để xác nhận", key="delete_doc_typed",
                          placeholder=source)
    yes, no = st.columns(2)
    if yes.button("Xoá vĩnh viễn", type="primary", key="confirm_delete_doc",
                  disabled=typed.strip() != source, width="stretch"):
        if is_admin():  # re-checked on the click itself
            result = delete_document(source, get_stores().ingest_writer, get_source_files())
            st.session_state.deleted_doc = (source, len(result.files))
        close_delete_doc()
        st.rerun()
    if no.button("Huỷ", key="cancel_delete_doc", width="stretch"):
        close_delete_doc()
        st.rerun()


def close_delete_doc() -> None:
    st.session_state.doc_to_delete = None
    st.session_state.pop("delete_doc_typed", None)
    documents.clear()
    chunks_by_id.clear()


def toc_and_suggestions(source: str, doc: dict, van_ban: str) -> None:
    toc_col, sug_col = st.columns([3, 2], gap="large")
    with toc_col:
        st.markdown("#### Mục lục")
        groups = toc_groups(doc.get("muc_luc") or [])
        if not groups:
            st.caption("Văn bản này không có mục lục.")
        for chuong, entries in groups:
            with st.expander(f"{chuong or 'Toàn văn'} ({len(entries)})",
                             expanded=len(groups) == 1):
                for i, e in enumerate(entries):
                    label = f"{e['label']} · {e['title']}"[:90]
                    if st.button(label, key=f"toc|{source}|{chuong}|{i}", type="tertiary"):
                        show_section(van_ban, e)
    with sug_col:
        st.markdown("#### Câu hỏi gợi ý")
        st.caption("Bấm để mở trang Chat với câu hỏi điền sẵn, sửa rồi gửi.")
        tiers = suggestion_tiers(doc.get("suggestions") or [])
        for tab, (label, questions) in zip(st.tabs(list(tiers)), tiers.items(), strict=True):
            with tab:
                if not questions:
                    st.caption(f"Chưa có câu {label.lower()}.")
                for i, q in enumerate(questions):
                    if st.button(q, key=f"sug|{source}|{label}|{i}", width="stretch"):
                        prefill(q)
                        st.switch_page(CHAT_PAGE)


# ---- charts: numbers from tables (free) + impact matrix (LLM once per file version) ------

def charts(source: str, doc: dict) -> None:
    service = get_charts()
    if service is None:
        return
    tables = service.tables(source)
    for n, t in enumerate(tables):
        land_use_section(t, f"doc|{source}|tbl{n}")
        st.divider()

    st.markdown("#### Tác động theo nhóm đối tượng")
    matrix = service.impact_matrix(source)
    run = get_stores().impact_store.impact_run(source)
    if matrix:
        impact_section(matrix, f"doc|{source}|imp")
    elif not run:
        st.caption("📭 Chưa có ma trận tác động cho văn bản này. Bước tiếp theo: xem ước tính "
                   "token bên dưới rồi bấm 🧮 Trích tác động.")
    elif run:
        st.caption("Đã trích nhưng không có tác động nào tới các nhóm đã duyệt.")
    if run:
        st.caption(f"Trích lúc {run.get('at', '')[:16].replace('T', ' ')} · {run.get('records')}"
                   f" ô dữ liệu · {run.get('batches')} lần gọi LLM · {run.get('downgraded')} "
                   "trích dẫn không khớp nguyên văn đã hạ xuống Nhận định")
        if run.get("failed_batches"):
            st.warning(f"{run['failed_batches']} lần gọi LLM bị lỗi: ma trận còn thiếu, "
                       "hãy chạy lại.")
    extract(source, doc, bool(run))


NO_COST = {"batches": 0, "input_tokens": 0, "output_tokens": 0}


def extract(source: str, doc: dict, has_run: bool) -> None:
    """Costs money: show the token estimate first, run only on click.

    A planning decision gets its map data from the same click (Sprint 8): the estimate is the
    sum of both runs. The map needs no approved groups, so it can run when the heatmap cannot."""
    stores = get_stores()
    counter = chat_counter(settings.chat_model)
    with_map = is_plan_document(doc) and stores.plan_store is not None
    with_heat = True
    try:
        cost = run_for_document(source, stores, None, estimate_only=True, counter=counter)
    except ValueError as exc:
        st.info(str(exc))
        with_heat, cost = False, NO_COST
    if not with_heat and not with_map:
        return
    map_cost = (run_plan_for_document(source, stores, None, estimate_only=True, counter=counter)
                if with_map else NO_COST)
    has_map = with_map and stores.plan_store.plan_run(source) is not None
    redo = has_run if with_heat else has_map
    if not with_map:  # laws, handbooks: the heatmap alone, as before Sprint 8
        label = "🔁 Trích lại tác động" if redo else "🧮 Trích tác động (gọi LLM một lần)"
    else:
        what = "tác động + dữ liệu bản đồ" if with_heat else "dữ liệu bản đồ"
        label = f"🔁 Trích lại {what}" if redo else f"🧮 Trích {what} (gọi LLM)"
    rough = (" (ước tính thô, ~3 ký tự/token)" if cost.get("rough") or map_cost.get("rough")
             else "")
    tokens_in, tokens_out = (f"{cost[k] + map_cost[k]:,}".replace(",", ".")
                             for k in ("input_tokens", "output_tokens"))
    calls = cost["batches"] + map_cost["batches"]
    split = (f" (heatmap {cost['batches']} + bản đồ {map_cost['batches']})"
             if with_map and with_heat else "")
    st.caption(f"Ước tính{rough}: {calls} lần gọi{split} · ~{tokens_in} token vào · "
               f"~{tokens_out} token ra ({settings.chat_model}). File không đổi thì không "
               "trích lại.")
    if with_map and map_config(settings) is None:
        st.caption("🗺️ Đặt `VIETMAP_TILE_KEY` trong `.env` để xem dữ liệu bản đồ ở tab Bản đồ.")
    if st.button(label, key=f"extract|{source}"):
        result: dict = {}
        try:
            llm = get_llm(settings)
            if with_heat:
                with st.spinner("Đang trích tác động theo từng Điều…"):
                    result = run_for_document(source, stores, llm, force=has_run,
                                              counter=counter)
            if with_map:
                with st.spinner("Đang trích phân khu, tuyến đường, trọng tâm…"):
                    plan = run_plan_for_document(source, stores, llm, force=has_map,
                                                 counter=counter)
                st.session_state[f"plan_failed|{source}"] = plan.get("failed_batches") or 0
                auto_geocode(source)
        except (MissingConfig, ValueError) as exc:
            st.error(str(exc))
            return
        if result.get("unknown_groups"):
            st.warning("Nhóm lạ đã vào hàng chờ duyệt: " + ", ".join(result["unknown_groups"]))
        st.rerun()
    if failed := st.session_state.get(f"plan_failed|{source}"):
        st.warning(f"{failed} lần gọi LLM cho bản đồ bị lỗi: dữ liệu bản đồ còn thiếu, hãy "
                   "chạy lại.")


# ---- upload: ingest with 3 human checkpoints ----------------------------------------

@st.cache_resource
def get_ingest(preview: bool):
    # Cached so paused threads survive Streamlit reruns; deps kept for the progress hook.
    deps = make_deps(settings, preview)
    return build_ingest_graph(deps), deps


def step(payload) -> None:
    job = st.session_state.job
    config = {"configurable": {"thread_id": job["thread"]}}
    graph, deps = get_ingest(job["preview"])
    bar = st.progress(0.0, text="Đang xử lý (bản scan mất vài phút ở lần đầu)…")
    if deps.embedder is not None:
        deps.embedder.on_progress = lambda done, total: bar.progress(
            done / total, text=f"Đang embed {done}/{total} chunk…")
    try:
        state = graph.invoke(payload, config)
    finally:
        if deps.embedder is not None:
            deps.embedder.on_progress = None
        bar.empty()
    job["state"] = {k: v for k, v in state.items() if k != "__interrupt__"}
    job["question"] = state["__interrupt__"][0].value if "__interrupt__" in state else None
    if job["state"].get("status") == "indexed":
        documents.clear()  # sidebar and browse tab show the new document right away


def resume(answer: dict) -> None:
    step(Command(resume=answer))
    st.rerun()


def auto_approve() -> None:
    """Accept the default at every remaining checkpoint."""
    # LangGraph treats an empty resume value as "no answer", so send something.
    while st.session_state.job["question"]:
        step(Command(resume={"ok": True}))
    st.rerun()


def pending_queue() -> None:
    """Groups found after the taxonomy was approved wait here instead of entering silently."""
    stores = get_stores()
    if stores is None:
        return
    taxonomy = stores.taxonomy_repo
    try:
        pending = taxonomy.pending_groups()
    except Exception as exc:  # unreachable database must not break the upload flow
        st.caption(f"Không đọc được hàng chờ nhóm mới ({type(exc).__name__}).")
        return
    if not pending:
        return
    with st.expander(f"🆕 Nhóm mới cần duyệt ({len(pending)})", expanded=True):
        st.caption("AI gặp các nhóm này sau khi danh sách đã được duyệt. "
                   "Thêm vào danh sách chính thức hoặc bỏ đi.")
        for loai in sorted({p["loai_van_ban"] for p in pending}):
            have = ", ".join(taxonomy.groups(loai) or []) or "(trống)"
            st.markdown(f"**{loai}** · đang có: {have}")
            for p in (p for p in pending if p["loai_van_ban"] == loai):
                name, src, ok, no = st.columns([3, 3, 1, 1])
                name.write(p["group"])
                src.caption(", ".join(p.get("sources", [])))
                key = f"{loai}|{p['group']}"
                if ok.button("Thêm", key=f"ok|{key}"):
                    taxonomy.resolve_pending_group(loai, p["group"], approve=True)
                    st.rerun()
                if no.button("Bỏ", key=f"no|{key}"):
                    taxonomy.resolve_pending_group(loai, p["group"], approve=False)
                    st.rerun()


def checkpoint(q: dict, path: Path) -> None:
    with st.container(border=True):
        st.markdown(f"#### {q['title']}")
        if q["step"] == "meta":
            m = q["meta"]
            if q.get("trung_so_hieu"):
                st.warning(f"Số hiệu {m['so_hieu']} đã có trong kho (file "
                           f"{q['trung_so_hieu']}). Nạp tiếp thì hai văn bản cùng số hiệu, id "
                           "chunk của file này sẽ kèm tên file (D-009). Nếu đây là cùng một "
                           "văn bản, hãy dừng lại.", icon="⚠️")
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
            choices = {"ocr": "OCR lại các trang này", "skip": "Bỏ các trang này",
                       "cancel": "Dừng, tôi sẽ tải bản chữ khác"}
            if not q["can_ocr"]:
                choices.pop("ocr")
                st.info("Muốn OCR, chạy: bash scripts/setup_ocr.sh")
            choice = st.radio("Xử lý thế nào?", list(choices), format_func=choices.get)
            if st.button("✅ Duyệt", type="primary"):
                resume({"choice": choice})
        elif q["step"] == "groups":
            st.caption("Mỗi dòng một nhóm. Duyệt một lần cho loại văn bản này.")
            text = st.text_area("Nhóm đối tượng", "\n".join(q["groups"]), height=220)
            if st.button("✅ Duyệt", type="primary"):
                resume({"groups": text.splitlines()})
        if st.button("⏩ Tự duyệt các bước còn lại"):
            auto_approve()


def result(job: dict, path: Path) -> None:
    state = job["state"]
    st.success(f"{STATUS.get(state.get('status'), 'Xong')} · {state.get('chunks', 0)} chunk · "
               f"{state.get('tokens', 0)} token embed")
    for w in state.get("warnings", []):
        st.warning(w)
    if state.get("status") == "indexed":
        st.page_link(CHAT_PAGE, label="Hỏi ngay về văn bản này", icon="💬")
        if job.get("ask_again"):
            if st.button(f"🔁 Hỏi lại: «{job['ask_again']}»", type="primary", key="ask_again"):
                ask(job["ask_again"])
                st.session_state.pop("web_import", None)
                st.switch_page(CHAT_PAGE)
    if state.get("status") in ("preview", "indexed"):
        skip = state["bad_pages"] if state.get("ocr_choice") == "skip" else None
        doc = prepare(path, settings, skip_pages=skip)
        st.dataframe(
            [{"id": c.id, "vị trí": " > ".join(c.metadata["path"]),
              "tiêu đề": c.metadata["tieu_de"], "trang": c.metadata["page"],
              "ký tự": len(c.text), "ocr": c.metadata["ocr"],
              "cách cắt": c.metadata["chunk_strategy"]} for c in doc.chunks],
            hide_index=True,
        )
        with st.expander(f"Phần đã bỏ khi làm sạch ({len(doc.dropped)})"):
            st.dataframe([{"lý do": d.reason, "trang": d.page, "nội dung": d.text[:300]}
                          for d in doc.dropped], hide_index=True)


def upload() -> None:
    pending_queue()
    uploaded = st.file_uploader("Kéo thả file vào đây", type=[s[1:] for s in SUPPORTED])
    existing = sorted(p.name for p in settings.data_dir.glob("*")
                      if p.suffix.lower() in SUPPORTED)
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
        start_job(path, preview, auto)

    job = st.session_state.get("job")
    if job and not job.get("web"):
        job_view(job)


def start_job(path: Path, preview: bool, auto: bool, **extra) -> bool:
    st.session_state.job = {"thread": uuid.uuid4().hex, "path": str(path), "preview": preview,
                            "question": None, "state": {}, **extra}
    try:
        step({"path": str(path), "auto": auto, "force": False})
    except MissingConfig as exc:
        del st.session_state["job"]
        st.error(f"{exc} Điền theo .env.example, hoặc bật 'Chỉ xem trước chunk'.")
        return False
    return True


def web_import() -> None:
    """Card 4: an official source from a chat answer -> original PDF -> the usual 3 checkpoints.

    Shown above the tabs because Streamlit cannot open a tab from code."""
    request = st.session_state.get("web_import")
    if not request:
        return
    with st.container(border=True):
        st.markdown("#### 📥 Nạp văn bản tìm được trên web")
        st.markdown(f"Nguồn: {request['url']}")
        if not is_admin():
            st.warning("Cần mã quản trị (ô 🔐 Quản trị ở sidebar) để nạp văn bản.")
            return
        job = st.session_state.get("job")
        if not (job and job.get("web") == request["url"]):
            st.caption("Hệ thống chỉ tải bản gốc (PDF) từ trang nhà nước, rồi chạy đủ 3 điểm "
                       "duyệt như khi tải file lên. Không nạp bản HTML của trang.")
            go, cancel = st.columns(2)
            if go.button("⬇️ Tải bản gốc và bắt đầu nạp", type="primary", key="web_import_go"):
                try:
                    got = import_from_web(request["url"], settings)
                except (DocumentError, httpx.HTTPError) as exc:
                    st.error(f"Không nạp được: {exc}")
                    return
                note = "đã có sẵn trong data/raw" if got.existed else "đã lưu vào data/raw"
                st.toast(f"{got.name}: {note}")
                if start_job(settings.data_dir / got.name, preview=False, auto=False,
                             web=request["url"], ask_again=request.get("question")):
                    st.rerun()
            if cancel.button("Huỷ", key="web_import_cancel"):
                del st.session_state["web_import"]
                st.rerun()
            return
        job_view(job)


def job_view(job: dict) -> None:
    path = Path(job["path"])
    st.divider()
    st.subheader(path.name)
    if job["question"]:
        checkpoint(job["question"], path)
    else:
        result(job, path)


page_header("📂", "Tài liệu", "Kho văn bản agent tra cứu: xem mục lục, câu gợi ý, biểu đồ; "
            "nạp tài liệu mới qua 3 điểm duyệt.")
web_import()
browse_tab, upload_tab = st.tabs(["📚 Mục lục & câu gợi ý", "⬆️ Nạp tài liệu"])
with browse_tab:
    browse()
with upload_tab:
    st.caption("Nạp ngay trong tiến trình app (không chạy song song 2 tiến trình ghi DB). "
               "File không đổi được bỏ qua nhờ so hash, không tốn tiền embed.")
    upload()
