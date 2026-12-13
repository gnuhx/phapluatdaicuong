"""Plotly charts: impact heatmap (groups × chapters/items) and the 2-year land-use bars.

Standard: docs/design/heatmap-tac-dong.html. Background is never set (theme="streamlit"
paints it), cell fills are translucent so they sit on either theme, and meaning never rests
on colour alone: every cell prints ↑ ↓ ↕ –, borders tell quoted (solid) from AI (dotted).
"""

from __future__ import annotations

from typing import Any

import plotly.graph_objects as go
import streamlit as st

from app.common import chunks_by_id
from src.domain.legal.land_use import key_figures, vn
from src.domain.text import strip_breadcrumb

SYMBOL = {"g": "↑", "r": "↓", "a": "↕", "n": "–"}
NAME = {"g": "Có lợi", "r": "Bất lợi", "a": "Cả hai", "n": "Không đề cập"}
CODE = {"n": 0, "g": 1, "r": 2, "a": 3}
# Status palette (good / critical / warning) + neutral; alpha: normal, dimmed.
RGB = {"n": (128, 128, 128), "g": (10, 172, 35), "r": (220, 60, 61), "a": (251, 179, 21)}
ALPHA, DIM, NEUTRAL = 0.6, 0.14, 0.12
# Categorical slots 1-2, stepped per theme (validated: CVD ΔE ≥ 26 in both modes).
YEAR_COLORS = {"light": ("#257de0", "#f47230"), "dark": ("#338ced", "#e76624")}
LEGEND = ("↑ Có lợi · ↓ Bất lợi · ↕ Cả hai · – Không đề cập · "
          "viền liền = văn bản ghi rõ · viền chấm = AI nhận định")


def theme() -> str:
    try:
        return "dark" if st.context.theme.type == "dark" else "light"
    except Exception:  # older Streamlit or bare mode
        return "light"


def ink() -> str:
    return "#efefef" if theme() == "dark" else "#191919"


# ---- impact heatmap ----------------------------------------------------------------------

def _rgba(v: str, alpha: float) -> str:
    r, g, b = RGB[v]
    return f"rgba({r},{g},{b},{alpha})"


def _scale() -> list[list[Any]]:
    """Discrete scale: codes 0-3 normal, 4-7 dimmed (not cited by the answer)."""
    colors = [_rgba(v, NEUTRAL if v == "n" else ALPHA) for v in CODE]
    colors += [_rgba(v, NEUTRAL / 2 if v == "n" else DIM) for v in CODE]
    out = []
    for k, c in enumerate(colors):
        out += [[k / len(colors), c], [(k + 1) / len(colors), c]]
    return out


def _hover(group: str, col: str, cell: dict[str, Any]) -> str:
    head = f"<b>{group}</b> × {col}<br>{SYMBOL[cell['v']]} {NAME[cell['v']]}"
    if cell["nguon"]:
        head += " · " + ("văn bản ghi rõ" if cell["nguon"] == "van_ban" else "AI nhận định")
    lines = [f"• {i['vi_tri']}: {i['giai_thich']}"[:110] for i in cell["items"][:4]]
    more = len(cell["items"]) - 4
    return "<br>".join([head, *lines] + ([f"… và {more} đoạn khác"] if more > 0 else []))


def impact_figure(m: dict[str, Any]) -> go.Figure:
    rows, cols, cells = m["rows"], m["cols"], m["cells"]
    dim = m.get("highlight")
    z = [[CODE[c["v"]] + (4 if dim and not c["hit"] else 0) for c in line] for line in cells]
    text = [[SYMBOL[c["v"]] for c in line] for line in cells]
    hover = [[_hover(g, col, c) for col, c in zip(cols, line, strict=True)]
             for g, line in zip(rows, cells, strict=True)]
    fig = go.Figure(go.Heatmap(
        z=z, x=list(range(len(cols))), y=list(range(len(rows))), text=text,
        texttemplate="%{text}", textfont={"size": 15, "color": ink()}, customdata=hover,
        hovertemplate="%{customdata}<extra></extra>", colorscale=_scale(), zmin=-0.5,
        zmax=7.5, showscale=False, xgap=3, ygap=3))
    for i, line in enumerate(cells):
        for j, c in enumerate(line):
            if not c["nguon"]:
                continue
            lit = dim and c["hit"]
            fig.add_shape(type="rect", x0=j - 0.44, x1=j + 0.44, y0=i - 0.4, y1=i + 0.4,
                          line={"color": ink() if lit else _rgba(c["v"], 0.95),
                                "width": 2.5 if lit else 1.2,
                                "dash": "solid" if c["nguon"] == "van_ban" else "dot"})
    fig.update_xaxes(tickvals=list(range(len(cols))), ticktext=cols, side="top",
                     showgrid=False, zeroline=False, tickangle=-30 if len(cols) > 6 else 0)
    fig.update_yaxes(tickvals=list(range(len(rows))), ticktext=rows, autorange="reversed",
                     showgrid=False, zeroline=False)
    top = 90 if len(cols) > 6 else 40
    fig.update_layout(height=top + 20 + 44 * len(rows),
                      margin={"l": 10, "r": 10, "t": top, "b": 10}, separators=",.",
                      hoverlabel={"align": "left"})
    return fig


def _cell_options(m: dict[str, Any]) -> list[tuple[int, int]]:
    """Non-empty cells, the ones cited by the answer first."""
    found = [(i, j) for i, line in enumerate(m["cells"]) for j, c in enumerate(line)
             if c["v"] != "n"]
    return sorted(found, key=lambda ij: not m["cells"][ij[0]][ij[1]]["hit"])


def cell_detail(m: dict[str, Any], i: int, j: int) -> None:
    """Quoted evidence opens the passage; AI reasoning shows as Nhận định / Cần thêm nguồn."""
    cell = m["cells"][i][j]
    for item in cell["items"]:
        mark = SYMBOL[{"co_loi": "g", "bat_loi": "r", "ca_hai": "a"}[item["tac_dong"]]]
        if item["nguon"] == "van_ban":
            with st.expander(f"📘 {mark} {item['vi_tri']} · {item['giai_thich']}"):
                st.markdown(f"> {item['trich']}")
                chunk = (chunks_by_id((item["chunk_id"],)) or {}).get(item["chunk_id"])
                if chunk:
                    st.markdown(strip_breadcrumb(chunk["text"]))
        else:
            st.info(f"**💭 Nhận định** {mark} ({item['vi_tri']}): {item['giai_thich']}\n\n"
                    "❓ **Cần thêm nguồn:** văn bản không ghi thẳng tác động này; cần số liệu "
                    "hoặc tài liệu khác để khẳng định.")


def impact_section(m: dict[str, Any], key: str) -> None:
    title = m.get("so_hieu") or m.get("source")
    st.markdown(f"**{title}** · {m.get('ten') or ''}")
    st.caption(LEGEND + (" · ô viền đậm = đoạn được trích trong câu trả lời"
                         if m.get("highlight") else ""))
    st.plotly_chart(impact_figure(m), theme="streamlit", key=f"{key}|heat",
                    config={"displayModeBar": False})
    options = _cell_options(m)
    if not options:
        return

    def label(ij: tuple[int, int]) -> str:
        i, j = ij
        c = m["cells"][i][j]
        star = "★ " if c["hit"] else ""
        src = "văn bản" if c["nguon"] == "van_ban" else "AI nhận định"
        return f"{star}{m['rows'][i]} × {m['cols'][j]} · {SYMBOL[c['v']]} {NAME[c['v']]} · {src}"

    picked = st.selectbox("Xem căn cứ của một ô", options, format_func=label, index=None,
                          placeholder="Chọn ô…", key=f"{key}|cell")
    if picked:
        cell_detail(m, *picked)


# ---- land use: 2 years side by side ----------------------------------------------------

def land_use_figure(t: dict[str, Any], group: str | None) -> go.Figure:
    rows = ([r for r in t["rows"] if r["level"] == "group"] if group is None
            else [r for r in t["rows"] if r["level"] == "item" and r["group"] == group])
    names = [("⚠ " if r["unsure"] else "") + r["name"] for r in rows]
    fig = go.Figure()
    for k, (year, color) in enumerate(zip(t["years"], YEAR_COLORS[theme()], strict=True)):
        hover = [f"<b>{r['name']}</b><br>{year}: {vn(r['area'][k])} ha"
                 + (f" ({vn(r['share'][k])}%)" if r["share"][k] is not None else "")
                 + ("<br>⚠ số đọc từ bản scan chưa chắc: " + "; ".join(r["unsure"])[:120]
                    if r["unsure"] else "") for r in rows]
        fig.add_bar(name=year, y=names, x=[r["area"][k] for r in rows], orientation="h",
                    marker={"color": color}, customdata=hover,
                    hovertemplate="%{customdata}<extra></extra>")
    fig.update_yaxes(autorange="reversed", showgrid=False)
    # Missing value = no bar (not a zero); ticks printed the Vietnamese way: 2.000
    fig.update_xaxes(title_text="Diện tích (ha)", tickformat=",d")
    fig.update_layout(barmode="group", bargap=0.25, bargroupgap=0.08, barcornerradius=4,
                      height=120 + 46 * len(rows), separators=",.",
                      legend={"orientation": "h", "y": 1.02, "x": 0, "yanchor": "bottom"},
                      margin={"l": 10, "r": 10, "t": 30, "b": 10})
    return fig


def figures(t: dict[str, Any]) -> None:
    figs = key_figures(t)
    if not figs:
        return
    cols = st.columns(min(len(figs), 5))
    for col, f in zip(cols, figs, strict=False):
        y1, y2 = f["years"]
        delta = f["after"] - f["before"]
        col.metric(f"{f['label']} ({y1} → {y2})", f"{vn(f['after'])} {f['unit']}",
                   delta=None if abs(delta) < 1e-9 else f"{vn(delta)} {f['unit']}",
                   help=f"{y1}: {vn(f['before'])} {f['unit']}")


def land_use_section(t: dict[str, Any], key: str) -> None:
    st.markdown(f"**{t['title']}**")
    figures(t)
    groups = [r["name"] for r in t["rows"] if r["level"] == "group"]
    choice = st.segmented_control("Xem", ["Theo khu", *groups], default="Theo khu",
                                  key=f"{key}|group")
    group = None if choice in (None, "Theo khu") else choice
    st.plotly_chart(land_use_figure(t, group), theme="streamlit", key=f"{key}|bars",
                    config={"displayModeBar": False})
    if t.get("ocr"):
        unsure = sum(1 for r in t["rows"] if r["unsure"])
        st.caption(f"⚠ Số đọc từ bản scan (OCR), cần đối chiếu bản gốc. {unsure} dòng có số "
                   "đọc chưa chắc, đánh dấu ⚠.")
    with st.expander("Bảng số liệu"):
        y1, y2 = t["years"]
        st.dataframe([{"TT": r["tt"], "Loại đất": r["name"],
                       f"{y1} (ha)": r["area"][0], f"{y1} (%)": r["share"][0],
                       f"{y2} (ha)": r["area"][1], f"{y2} (%)": r["share"][1],
                       "Cần kiểm": "; ".join(r["unsure"])} for r in t["rows"]],
                     hide_index=True)


# ---- under an answer ---------------------------------------------------------------------

def answer_charts(charts: dict[str, Any] | None, key: str) -> None:
    """Saved with the message, so reopening history shows the same charts."""
    if not charts:
        return
    with st.expander("📊 Tác động theo nhóm & số liệu", expanded=False):
        for n, m in enumerate(charts.get("impacts") or []):
            impact_section(m, f"{key}|imp{n}")
        for n, t in enumerate(charts.get("tables") or []):
            land_use_section(t, f"{key}|tbl{n}")
