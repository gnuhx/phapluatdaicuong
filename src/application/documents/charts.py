"""Chart data for the UI. Plain Python and plain dicts, so it is stored as-is in `conversations`.

Nothing here calls an LLM: the impact matrix was computed at ingest time
(src/application/ingestion/impacts.py) and the land-use numbers are read from table chunks.
"""

from __future__ import annotations

from typing import Any

from src.domain.legal.land_use import find_tables
from src.domain.ports import ChunkStore, ImpactStore

LEVEL = {"co_loi": "g", "bat_loi": "r", "ca_hai": "a"}


def cell_value(items: list[dict[str, Any]]) -> str:
    """g = có lợi, r = bất lợi, a = cả hai (or mixed), n = không đề cập."""
    kinds = {LEVEL[i["tac_dong"]] for i in items}
    if not kinds:
        return "n"
    return kinds.pop() if len(kinds) == 1 else "a"


def build_matrix(run: dict[str, Any], records: list[dict[str, Any]],
                 hits: set[str] | None = None) -> dict[str, Any]:
    """Rows = groups, columns = chapters or planning items; each cell keeps its evidence.

    `hits` are chunk ids cited by an answer: their cells are marked, the rest is dimmed.
    """
    rows, cols = list(run["groups"]), list(run["columns"])
    for r in records:  # groups approved after the run still show up
        if r["doi_tuong"] not in rows:
            rows.append(r["doi_tuong"])
    grid: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in records:
        if r["hang_muc"] in cols:
            grid.setdefault((r["doi_tuong"], r["hang_muc"]), []).append(r)
    cells = []
    for g in rows:
        line = []
        for c in cols:
            items = sorted(grid.get((g, c), []), key=lambda i: i["nguon"] != "van_ban")
            line.append({
                "v": cell_value(items),
                "nguon": ("van_ban" if any(i["nguon"] == "van_ban" for i in items)
                          else "nhan_dinh" if items else ""),
                "hit": bool(hits) and any(i["chunk_id"] in hits for i in items),
                "items": [{k: i.get(k, "") for k in ("chunk_id", "vi_tri", "tac_dong", "nguon",
                                                     "trich", "giai_thich")} for i in items],
            })
        cells.append(line)
    # Drop groups with no impact at all: an all-grey row says nothing.
    keep = [i for i, line in enumerate(cells) if any(c["v"] != "n" for c in line)]
    return {"source": run.get("source"), "so_hieu": run.get("so_hieu"), "ten": run.get("ten"),
            "rows": [rows[i] for i in keep], "cols": cols, "cells": [cells[i] for i in keep],
            "highlight": bool(hits)}


class ChartService:
    def __init__(self, impacts: ImpactStore, chunks: ChunkStore):
        self.impacts, self.chunks = impacts, chunks

    def impact_matrix(self, source: str, hits: set[str] | None = None) -> dict[str, Any] | None:
        run = self.impacts.impact_run(source)
        if not run:
            return None
        matrix = build_matrix(run, self.impacts.impacts(source), hits)
        return matrix if matrix["rows"] else None

    def tables(self, source: str) -> list[dict[str, Any]]:
        return [t.to_dict() for t in find_tables(self.chunks.list_chunks(source))]

    def for_answer(self, chunk_ids: list[str]) -> dict[str, Any]:
        """Charts under one answer: impact heatmaps of the cited documents (cited cells lit)
        and the 2-year tables the answer quoted. Empty dict when nothing applies."""
        ids = [i for i in chunk_ids if i]
        if not ids:
            return {}
        hits = set(ids)
        sources = []
        for r in self.impacts.impacts_for_chunks(ids):
            if r["source"] not in sources:
                sources.append(r["source"])
        impacts = [m for m in (self.impact_matrix(s, hits) for s in sources) if m]

        tables, seen = [], set()
        for c in self.chunks.get_by_ids(ids):
            m = c.metadata
            key = (m.get("source"), m.get("phu_luc") or m.get("tieu_de"))
            if m.get("kind") != "table" or key in seen:
                continue
            seen.add(key)
            for t in self.tables(m["source"]):
                if c.id in t["chunk_ids"]:
                    tables.append({**t, "source": m["source"], "so_hieu": m.get("so_hieu")})
        out: dict[str, Any] = {}
        if impacts:
            out["impacts"] = impacts
        if tables:
            out["tables"] = tables
        return out
