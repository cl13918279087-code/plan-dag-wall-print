#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V1.2.4 Phase A module: DAG edge normalization and strict time-staggered layout."""
import datetime as dt
import math
from typing import Any, Dict, List, Tuple


def layout_dag(tasks: List[Dict[str, Any]], cfg: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, str]]]:
    lcfg = cfg.get("dag_layout", {})
    day_gap_x = float(lcfg.get("day_gap_x", 96))
    col_gap_x = float(lcfg.get("col_gap_x", 48))
    node_h = float(lcfg.get("node_h", 54))
    node_scale = float(lcfg.get("node_scale", 1.0) or 1.0)
    row_gap = float(lcfg.get("row_gap", 18.0) or 0.0)
    min_w = float(lcfg.get("node_min_w", 240))
    fixed_w = lcfg.get("node_fixed_w")
    fixed_w = None if fixed_w in (None, "", "auto", 0) else float(fixed_w)
    max_w = float(lcfg.get("node_max_w", 460))
    palette = lcfg.get("day_palette") or ["#F8FAFC", "#F3F7FC", "#F7FAF8"]

    uid_set = {t["uid"] for t in tasks}
    edges: List[Dict[str, str]] = []
    seen_edges = set()
    for t in tasks:
        for p in t["preds"]:
            if p == t["uid"]:
                print(f"[warn] drop self dependency {p} -> {t['uid']}")
                continue
            if p not in uid_set:
                print(f"[warn] drop missing pred {p} -> {t['uid']}")
                continue
            key = (p, t["uid"])
            if key not in seen_edges:
                seen_edges.add(key)
                edges.append({"from": p, "to": t["uid"]})

    # 环依赖：只告警并保留边（时间错位布局不依赖拓扑序），避免静默成环
    _adj: Dict[str, List[str]] = {}
    for e in edges:
        _adj.setdefault(e["from"], []).append(e["to"])
    # D1: 迭代式 DFS 取代递归，单链上万任务也不会触发 RecursionError。
    _state: Dict[str, int] = {}
    for _u in sorted({t["uid"] for t in tasks}):
        if _state.get(_u, 0) == 2:
            continue
        _stack: List[Tuple[str, int]] = [(_u, 0)]
        _path: List[str] = []
        while _stack:
            u, idx = _stack[-1]
            if idx == 0:
                if _state.get(u, 0) == 2:
                    _stack.pop()
                    continue
                _state[u] = 1
                _path.append(u)
            _nbrs = _adj.get(u, [])
            if idx < len(_nbrs):
                _stack[-1] = (u, idx + 1)
                v = _nbrs[idx]
                st = _state.get(v, 0)
                if st == 1:
                    if v in _path:
                        cyc = _path[_path.index(v):] + [v]
                        print("[warn] cycle detected: " + " -> ".join(cyc))
                    else:
                        print("[warn] cycle detected: %s -> %s" % (u, v))
                elif st == 0:
                    _stack.append((v, 0))
            else:
                _stack.pop()
                if _path and _path[-1] == u:
                    _path.pop()
                _state[u] = 2

    dates = sorted({t["date"] for t in tasks})
    day_buckets: Dict[str, Dict[str, List[Dict[str, Any]]]] = {d: {} for d in dates}
    for t in tasks:
        hhmm = t["start_str"][11:16]
        day_buckets[t["date"]].setdefault(hhmm, []).append(t)

    # Estimate width per node
    for t in tasks:
        # Width by rendered text: CJK glyphs are ~10.2px at the 10.2px font size,
        # ASCII ~5.6px. Counting every char as 7.2 overflowed long Chinese names.
        def _text_w(s: str) -> float:
            # node_scale 放大节点时，文本宽度估算同比放大，避免长名字被挤爆。
            return sum(10.4 if ord(c) > 0x2E80 else 5.6 for c in s) * node_scale

        need = max(
            _text_w(t["name"]) + 28 * node_scale,
            _text_w(t["code"]) + 28 * node_scale,
            _text_w(t["time_range"]) + 28 * node_scale,
        )
        w = fixed_w if fixed_w else max(min_w, min(max_w, need))
        t["w"] = round(w, 1)
        t["h"] = node_h

    # First pass: compute max column height for centering
    max_col_h = 0.0
    for d in dates:
        buckets = day_buckets[d]
        for hhmm in sorted(buckets.keys()):
            items = sorted(buckets[hhmm], key=lambda x: (x["end_ts"], x["code"]))
            col_h = len(items) * node_h + max(0, len(items) - 1) * row_gap
            if col_h > max_col_h:
                max_col_h = col_h

    band_pad_x = float(lcfg.get("band_pad_x", 24.0) or 24.0)
    band_top_pad = 78.0
    content_h = max(360.0, max_col_h)

    day_bands = []
    time_ticks = []
    cursor_x = 26.0
    prev_max_start_ts = -1

    for di, d in enumerate(dates):
        buckets = day_buckets[d]
        hhmms = sorted(buckets.keys())
        band_start_x = cursor_x
        x_cur = cursor_x + band_pad_x

        for hhmm in hhmms:
            items = sorted(buckets[hhmm], key=lambda x: (x["end_ts"], x["code"]))
            col_w = max(it["w"] for it in items)
            col_h = len(items) * node_h + max(0, len(items) - 1) * row_gap
            y_start = band_top_pad + (content_h - col_h) / 2.0

            for idx, it in enumerate(items):
                it["x"] = round(x_cur, 1)
                it["y"] = round(y_start + idx * (node_h + row_gap), 1)
                if it["start_ts"] < prev_max_start_ts:
                    print(f"[warn] out-of-order start_ts on {it['uid']} ({it['start_str']})")
            prev_max_start_ts = max(prev_max_start_ts, max(it["start_ts"] for it in items))

            time_ticks.append({
                "date": d,
                "label": hhmm,
                "x": round(x_cur, 1),
                "w": round(col_w, 1),
            })
            x_cur += col_w + col_gap_x

        band_w = max(320.0, (x_cur - col_gap_x + band_pad_x) - band_start_x)
        day_bands.append({
            "date": d,
            "label": d,
            "bg": palette[di % len(palette)],
            "x": round(band_start_x, 1),
            "w": round(band_w, 1),
            "count": sum(len(v) for v in buckets.values()),
        })
        cursor_x = band_start_x + band_w + day_gap_x

    canvas_w = int(math.ceil(cursor_x - day_gap_x + 26.0))
    canvas_h = int(math.ceil(band_top_pad + content_h + 44.0))
    if not tasks:
        # 空任务集：给出可渲染的空画布，不输出负宽度
        canvas_w, canvas_h = 640, 220

    # Strict horizontal stagger assertion across distinct start_ts
    by_ts = sorted(tasks, key=lambda x: x["start_ts"])
    for i in range(1, len(by_ts)):
        if by_ts[i]["start_ts"] > by_ts[i - 1]["start_ts"] and by_ts[i]["x"] <= by_ts[i - 1]["x"]:
            raise AssertionError(
                f"Stagger violation: {by_ts[i]['uid']} ({by_ts[i]['start_str']}) x={by_ts[i]['x']} "
                f"<= {by_ts[i-1]['uid']} ({by_ts[i-1]['start_str']}) x={by_ts[i-1]['x']}"
            )

    payload = {
        "tasks": tasks,
        "edges": edges,
        "day_bands": day_bands,
        "time_ticks": time_ticks,
        "canvas_w": canvas_w,
        "canvas_h": canvas_h,
    }
    return payload, edges


__all__ = ["layout_dag"]
