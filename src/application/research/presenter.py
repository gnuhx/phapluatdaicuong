"""Display helpers shared by every UI: labels, grouping, relative times. No Streamlit here."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

TIERS = {"tra_cuu": "Tra cứu", "giai_thich": "Giải thích", "phan_tich": "Phân tích"}
STEP_ICONS = {"thought": "💭", "tool_call": "🔧", "tool_result": "📄", "web": "🌐", "verify": "✅",
              "handoff": "📋", "answer": "💬", "error": "❌"}
PHASES = {"researcher": "🔎 Researcher", "handoff": "📋 Bàn giao (ResearchNotes)",
          "writer": "✍️ Writer"}
_ANCHORS = ("Điều", "Phụ lục", "Mục")
_LOWER = ("Khoản", "Điểm")


def phase_of(step: dict[str, Any]) -> str | None:
    """The agent box a step opens: researcher / handoff / writer (multi-agent nodes only).

    Tool results and verify return None: they stay in the box that is already open. Single
    agent runs have none of these nodes, so they get no boxes at all.
    """
    if step["type"] == "handoff":
        return "handoff"
    return step["node"] if step["node"] in ("researcher", "writer") else None


def short_position(vi_tri: str) -> str:
    """'Chương II > Điều 12 > Khoản 2' -> 'Điều 12 khoản 2'.

    Keeps the path from the first Điều / Phụ lục / Mục (the chapter adds nothing to a
    citation); documents without those keep their last two levels.
    """
    parts = [p.strip() for p in vi_tri.split(">") if p.strip()]
    start = next((i for i, p in enumerate(parts) if p.startswith(_ANCHORS)), None)
    kept = parts[start:] if start is not None else parts[-2:]
    if not kept:
        return ""
    words = [kept[0]] + [p[0].lower() + p[1:] if p.startswith(_LOWER) else p for p in kept[1:]]
    return " ".join(words)


def cite_label(citation: dict[str, Any]) -> str:
    """Expander title of one citation: 'Điều 12 khoản 2 · 100/2015/QH13'."""
    position = short_position(citation.get("vi_tri") or "") or citation["id"]
    return f"{position} · {citation.get('van_ban') or ''}".rstrip(" ·")


def toc_groups(muc_luc: list[dict[str, str]]) -> list[tuple[str, list[dict[str, str]]]]:
    """Table of contents grouped by chapter, in document order.

    Entries without a chapter (appendices, documents without chapters) form their own group,
    labelled "" when the document has no chapters at all.
    """
    has_chapters = any(t.get("chuong") for t in muc_luc)
    groups: dict[str, list[dict[str, str]]] = {}
    for t in muc_luc:
        key = t.get("chuong") or ("Phụ lục và phần khác" if has_chapters else "")
        groups.setdefault(key, []).append(t)
    return list(groups.items())


def suggestion_tiers(suggestions: list[dict[str, Any]]) -> dict[str, list[str]]:
    """{'Tra cứu': [...], 'Giải thích': [...], 'Phân tích': [...]} (empty tiers kept)."""
    out: dict[str, list[str]] = {label: [] for label in TIERS.values()}
    for s in suggestions:
        label = TIERS.get(s.get("tier", ""))
        if label and s.get("question") and s["question"] not in out[label]:
            out[label].append(s["question"])
    return out


def ago(iso: str | None, now: datetime | None = None) -> str:
    """'vừa xong', '5 phút trước', '3 giờ trước', '2 ngày trước'."""
    if not iso:
        return ""
    then = datetime.fromisoformat(iso)
    if then.tzinfo is None:
        then = then.replace(tzinfo=UTC)
    minutes = int(((now or datetime.now(UTC)) - then).total_seconds() // 60)
    if minutes < 1:
        return "vừa xong"
    if minutes < 60:
        return f"{minutes} phút trước"
    if minutes < 1440:
        return f"{minutes // 60} giờ trước"
    return f"{minutes // 1440} ngày trước"


VN_TZ = timezone(timedelta(hours=7))  # the users are in Vietnam; the server runs in UTC
DAY_GROUPS = ("Hôm nay", "Hôm qua", "Cũ hơn")


def day_group(iso: str | None, now: datetime | None = None) -> str:
    """Sidebar history heading for a conversation, by its last update (Vietnam time)."""
    if not iso:
        return DAY_GROUPS[2]
    then = datetime.fromisoformat(iso)
    if then.tzinfo is None:
        then = then.replace(tzinfo=UTC)
    days = ((now or datetime.now(UTC)).astimezone(VN_TZ).date()
            - then.astimezone(VN_TZ).date()).days
    return DAY_GROUPS[min(max(days, 0), 2)]


def by_day(rows: list[dict[str, Any]], now: datetime | None = None
           ) -> list[tuple[str, list[dict[str, Any]]]]:
    """Rows (newest first) grouped under Hôm nay / Hôm qua / Cũ hơn; empty groups dropped."""
    groups: dict[str, list[dict[str, Any]]] = {g: [] for g in DAY_GROUPS}
    for row in rows:
        groups[day_group(row.get("updated_at"), now)].append(row)
    return [(g, items) for g, items in groups.items() if items]


def clip(text: str, limit: int = 30) -> str:
    """Cut at a word boundary so a title fits on one sidebar line."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return (text[:limit].rsplit(" ", 1)[0] or text[:limit]) + "…"


def meta_line(meta: dict[str, Any]) -> str:
    """'3 lần gọi LLM · 2 lần gọi tool · 9.812 token · 6,4 s'."""
    tok = f"{meta.get('tok', 0):,}".replace(",", ".")
    secs = f"{meta.get('secs', 0):.1f}".replace(".", ",")
    return (f"{meta.get('llm', 0)} lần gọi LLM · {meta.get('tool', 0)} lần gọi tool · "
            f"{tok} token · {secs} s")
