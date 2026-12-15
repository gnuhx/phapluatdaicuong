"""Tab "🗺️ Bản đồ" (Sprint 8, D-035): VietMap page embedded in an iframe (st.iframe).

The page (app/templates/plan_map.html) gets two JSON blobs: CONFIG (tile key, base style,
theme) and PLAN (src/application/documents/plan_view.map_payload). Only the tile key ever goes
into the page; the services key stays in the backend (geocoding button below the map).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import streamlit as st

from app import common
from app.charts import theme
from src.application.documents.plan_geo import (
    SKIP,
    apply_matches,
    geocode_plan,
    label,
    match_geojson,
    read_geojson,
)
from src.application.documents.plan_view import map_payload
from src.bootstrap import geocoder, map_config
from src.domain.plan_map import KINDS, PHASE_LABEL
from src.domain.text import fold

# Pages re-run on every click but this module is imported once: read common.* at call time
# (settings, stores and the admin check can change, and tests replace them).
TEMPLATE = Path(__file__).parent / "templates" / "plan_map.html"
HEIGHT = 680
MAX_GEOJSON_BYTES = 20 * 1024 * 1024


def safe_json(value: Any) -> str:
    """JSON that cannot close the <script> it sits in, whatever the document text holds."""
    return (json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")
            .replace(">", "\\u003e").replace("&", "\\u0026")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def page_html(config: dict[str, str], plan: dict[str, Any], dark: bool) -> str:
    """The full map page. `config` is map_config(): tile key + style, nothing else."""
    browser = {"tile_key": config["tile_key"], "style": config.get("style") or "lm",
               "dark": dark}
    return (TEMPLATE.read_text(encoding="utf-8")
            .replace("/*__CONFIG__*/null", safe_json(browser))
            .replace("/*__PLAN__*/null", safe_json(plan)))


def export_html(config: dict[str, str], plan: dict[str, Any], dark: bool) -> str:
    """The same page as a standalone file, WITHOUT the tile key: a downloaded file gets sent
    around. It opens on a plain background and offers a box for the reader's own key."""
    browser = {"tile_key": "", "style": config.get("style") or "lm", "dark": dark,
               "export": True}
    return (TEMPLATE.read_text(encoding="utf-8")
            .replace("/*__CONFIG__*/null", safe_json(browser))
            .replace("/*__PLAN__*/null", safe_json(plan)))


def export_name(plan: dict[str, Any]) -> str:
    """'5400/QĐ-UBND' -> 'ban-do-5400-qd-ubnd.html'."""
    name = plan["meta"].get("so_hieu") or plan["meta"].get("source") or "quy-hoach"
    return f"ban-do-{re.sub(r'[^a-z0-9]+', '-', fold(name)).strip('-')}.html"


def embed(html: str) -> None:
    """st.iframe on Streamlit >= 1.5x; components.v1.html (deprecated there) on older ones."""
    if hasattr(st, "iframe"):
        st.iframe(html, height=HEIGHT)
    else:  # pragma: no cover - older Streamlit
        import streamlit.components.v1 as components

        components.html(html, height=HEIGHT, scrolling=False)


def map_tab_wanted(has_plan_doc: bool) -> bool:
    """The tab exists only for planning decisions, and only with a tile key."""
    return has_plan_doc and map_config(common.settings) is not None


def map_section(source: str) -> None:
    config = map_config(common.settings)
    stores = common.get_stores()
    if config is None or stores is None or stores.plan_store is None:
        st.info("Chưa bật bản đồ: đặt `VIETMAP_TILE_KEY` trong `.env` (xem README, mục Bản đồ).",
                icon="🗺️")
        return
    plan = map_payload(source, stores.plan_store, stores.chunk_store)
    if plan is None:
        st.info("Chưa có dữ liệu bản đồ cho văn bản này. Bước tiếp theo: mở tab **📊 Biểu đồ**, "
                "xem ước tính token rồi bấm nút trích (một lần ra cả heatmap lẫn dữ liệu bản "
                "đồ).", icon="🗺️")
        return
    saved_note(source)
    counts = plan["counts"]
    if not plan["geo"]["features"]:
        st.info(f"Đã trích {counts['tong']} đối tượng nhưng chưa có vị trí nào. "
                + next_step(source, plan), icon="📍")
    elif plan["meta"]["loi_vi_tri"]:
        st.warning(f"Lần tra vị trí gần nhất chưa xong: {plan['meta']['loi_vi_tri']}")
    st.caption(f"{counts['tong']} đối tượng: {counts['so_hoa']} ranh giới số hoá · "
               f"{counts['geocode']} vị trí ước lượng theo địa danh · {counts['chua_ve']} chưa "
               "có vị trí (chỉ liệt kê). Bấm một đối tượng để xem nguồn và căn cứ.")
    dark = theme() == "dark"
    embed(page_html(config, plan, dark))
    st.download_button("⬇️ Tải bản đồ (HTML)", export_html(config, plan, dark),
                       file_name=export_name(plan), mime="text/html", key=f"map_html|{source}",
                       on_click="ignore",
                       help="Mở được bằng trình duyệt, không cần app. Không kèm key VietMap: "
                            "dán key của bạn trong file để hiện nền bản đồ.")
    unplaced(plan)
    if common.is_admin():
        admin_tools(source, plan)


def next_step(source: str, plan: dict[str, Any]) -> str:
    """Why nothing is placed and what to do, without naming a button the reader cannot see."""
    if geocoder(common.settings) is None:
        return ("Đặt `VIETMAP_SERVICES_KEY` trong `.env` để app tự tra vị trí gần đúng theo địa "
                "danh.")
    how = ("bấm **📍 Tra toạ độ theo địa danh** ở dưới bản đồ" if common.is_admin()
           else f"chạy `python scripts/extract_impacts.py {source} --geocode`")
    if error := plan["meta"]["loi_vi_tri"]:
        return f"{error} Sửa xong thì {how} (không gọi lại LLM)."
    return f"Bước tiếp theo: {how} (không gọi lại LLM)."


def auto_geocode(source: str) -> None:
    """Right after the extraction: approximate positions without another click. A failure is
    saved on the run and shown on the map tab, the extraction itself stays valid."""
    stores, coder = common.get_stores(), geocoder(common.settings)
    if coder is not None and stores.plan_store.plan_run(source) is not None:
        with st.spinner("Đang tra vị trí gần đúng theo địa danh…"):
            geocode_plan(source, stores.plan_store, coder, stores.geocode_cache)


def unplaced(plan: dict[str, Any]) -> None:
    rows = plan["danh_sach"]
    if not rows:
        return
    with st.expander(f"📋 {len(rows)} đối tượng văn bản có nêu nhưng chưa có vị trí (không vẽ)"):
        st.dataframe([{"Giai đoạn": PHASE_LABEL.get(r["giai_doan"], r["giai_doan"]),
                       "Loại": KINDS.get(r["loai"], r["loai"]), "Tên": r["ten"],
                       "Định hướng": r["mo_ta"], "Căn cứ": r["vi_tri"]} for r in rows],
                     hide_index=True, width="stretch")


# ---- admin: geocoding and digitised boundaries ---------------------------------------------

def admin_tools(source: str, plan: dict[str, Any]) -> None:
    st.markdown("##### 🔐 Vị trí trên bản đồ (quản trị)")
    geo, upload = st.columns(2, gap="large")
    with geo:
        geocode_button(source)
    with upload:
        geojson_upload(source)
    review_matches(source)


def geocode_button(source: str) -> None:
    coder = geocoder(common.settings)
    st.caption("App tự tra sau mỗi lần trích; bấm để tra lại (vd vừa đổi key). Gọi VietMap từ "
               "máy chủ, có cache. Kết quả là **vị trí "
               "ước lượng**, không phải ranh giới.")
    if coder is None:
        st.caption("Thiếu `VIETMAP_SERVICES_KEY`: chưa tra được toạ độ.")
        return
    if st.button("📍 Tra toạ độ theo địa danh", key=f"geocode|{source}"):
        if not common.is_admin():  # re-checked on the click itself
            return
        stores = common.get_stores()
        with st.spinner("Đang tra địa danh…"):
            try:
                result = geocode_plan(source, stores.plan_store, coder, stores.geocode_cache)
            except ValueError as exc:
                st.error(str(exc))
                return
        st.session_state[f"geocoded|{source}"] = result
        st.rerun()
    if result := st.session_state.get(f"geocoded|{source}"):
        msg = (f"Tìm được {result['found']} · không tìm được {result['missing']} · "
               f"{result['calls']} lần gọi VietMap · {result['cached']} lấy từ cache.")
        if result.get("loi"):
            st.warning(f"{result['loi']} Đã dừng giữa chừng. {msg}")
        else:
            st.success(msg)


def geojson_upload(source: str) -> None:
    st.caption("Ranh giới thật: số hoá bản vẽ quy hoạch (vd QGIS) → GeoJSON, mỗi đối tượng có "
               "thuộc tính `ten`. Duyệt từng cặp ghép trước khi lưu.")
    file = st.file_uploader("Nạp GeoJSON ranh giới", type=["geojson", "json"],
                            key=f"geojson|{source}")
    if file is None or st.session_state.get(f"geo_read|{source}") == file.file_id:
        return  # nothing new: a rerun must not reopen a review that was saved or cancelled
    st.session_state[f"geo_read|{source}"] = file.file_id
    if file.size > MAX_GEOJSON_BYTES:
        st.error("File GeoJSON quá lớn (tối đa 20 MB).")
        return
    try:
        geo = read_geojson(json.loads(file.getvalue().decode("utf-8")))
    except (ValueError, UnicodeDecodeError) as exc:
        st.error(f"Không đọc được file: {exc}")
        return
    features = common.get_stores().plan_store.plan_features(source)
    st.session_state[f"geo_review|{source}"] = {"name": file.name, "geo": geo,
                                                 "rows": match_geojson(features, geo)}


def review_matches(source: str) -> None:
    pending = st.session_state.get(f"geo_review|{source}")
    if not pending:
        return
    features = common.get_stores().plan_store.plan_features(source)
    names = {f["key"]: label(f) for f in features}
    options = [SKIP, *names.values()]
    by_label = {v: k for k, v in names.items()}
    st.markdown(f"**Duyệt ghép: {pending['name']}** ({len(pending['geo'])} đối tượng). Sửa cột "
                "*Ghép với* nếu sai, bỏ tích *Đúng* với cặp không chắc.")
    table = [{"Đối tượng trong GeoJSON": r["ten_geojson"], "Hình": r["hinh"],
              "Ghép với": names.get(r["key"], SKIP), "Đúng": r["key"] is not None}
             for r in pending["rows"]]
    edited = st.data_editor(
        table, hide_index=True, width="stretch", key=f"geo_editor|{source}",
        disabled=["Đối tượng trong GeoJSON", "Hình"],
        column_config={"Ghép với": st.column_config.SelectboxColumn(options=options,
                                                                    required=True),
                       "Đúng": st.column_config.CheckboxColumn()})
    save, cancel = st.columns(2)
    if save.button("💾 Lưu các cặp đã duyệt", type="primary", key=f"geo_save|{source}",
                   width="stretch"):
        if not common.is_admin():
            return
        rows = [{**r, "key": by_label.get(e["Ghép với"]), "ok": bool(e["Đúng"])}
                for r, e in zip(pending["rows"], edited, strict=True)]
        saved = apply_matches(source, common.get_stores().plan_store, pending["geo"], rows)
        st.session_state.pop(f"geo_review|{source}", None)
        st.session_state[f"geo_saved|{source}"] = saved
        st.rerun()
    if cancel.button("Huỷ", key=f"geo_cancel|{source}", width="stretch"):
        st.session_state.pop(f"geo_review|{source}", None)
        st.rerun()


def saved_note(source: str) -> None:
    if (saved := st.session_state.pop(f"geo_saved|{source}", None)) is not None:
        st.success(f"Đã lưu {saved} ranh giới số hoá.")
