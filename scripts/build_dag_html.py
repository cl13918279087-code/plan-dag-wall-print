#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Phase A: normalize tasks (JSON/CSV/XLSX) -> interactive DAG HTML + wall_print HTML.

Enforces strict start_str (YYYY-MM-DD HH:MM) horizontal staggering within date bands,
reuses identical coordinates in wall_print HTML, embeds configurable red-flag markers,
and emits XML-escaped SVG.
"""
import argparse
import csv
import datetime as dt
import html as htmllib
import json
import math
import os
import re
import sys
from typing import Any, Dict, List, Tuple

EXCEL_EPOCH = dt.datetime(1899, 12, 30)

# D-01: scripts must be able to import their sibling _config_util.py even when they
# are launched from another cwd or embedded by a wrapper.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


def parse_dt(val: Any, ctx: str | None = None) -> dt.datetime:
    """Parse a task datetime.

    Accepts datetime, ISO-like strings, Excel serial numbers (46000 -> 2025-12-14)
    and, when ctx is None, falls back to a placeholder instead of failing.
    When ctx is given (the data path always passes it) an unparsable value raises a
    ValueError that names the row and the field, instead of a bare
    "Invalid isoformat string".
    """
    if isinstance(val, dt.datetime):
        return val
    if isinstance(val, dt.date):
        return dt.datetime(val.year, val.month, val.day)
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return EXCEL_EPOCH + dt.timedelta(days=float(val))
    s = str(val or "").strip()
    where = f" [{ctx}]" if ctx else ""
    if not s:
        return dt.datetime(2026, 1, 1, 0, 0)
    if re.fullmatch(r"\d{8}", s):                      # 20261220
        s = f"{s[:4]}-{s[4:6]}-{s[6:]}"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        s = s + " 00:00"
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M", "%Y/%m/%d %H:%M:%S",
                "%Y.%m.%d %H:%M", "%Y-%m-%d %H:%M:%S.%f"):
        try:
            return dt.datetime.strptime(s[:26], fmt)
        except ValueError:
            continue
    if re.fullmatch(r"\d+(\.\d+)?", s):               # Excel serial as text
        return EXCEL_EPOCH + dt.timedelta(days=float(s))
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError as exc:
        if ctx:
            raise ValueError(
                f"无法解析日期 {val!r}{where}；支持 2026-12-20 / 2026-12-20 09:30 / 2026/12/20 09:30 "
                f"/ Excel 日期序列号，原始错误: {exc}"
            ) from exc
        print(f"[warn] unparsable datetime {val!r}, using placeholder 2026-01-01 00:00", file=sys.stderr)
        return dt.datetime(2026, 1, 1, 0, 0)


def parse_preds(val: Any) -> List[str]:
    if val is None:
        return []
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    s = str(val).strip()
    if not s:
        return []
    if s.startswith("["):
        try:
            arr = json.loads(s)
            if isinstance(arr, list):
                return [str(x).strip() for x in arr if str(x).strip()]
        except Exception:
            pass
    return [p.strip() for p in re.split(r"[,;，；|]+", s) if p.strip()]


# Only columns with no usable fallback are mandatory: uid falls back to t001, code to uid,
# every other role is optional. name/start cannot be guessed, so they are hard requirements.
REQUIRED_ROLES = ("name", "start")


def require_columns(available: List[str], cols: Dict[str, str], where: str) -> None:
    """Fail loudly when a mapped column does not exist in the source.

    A wrong name used to yield empty name/dept/owner values and a silently wrong
    chart, so a missing required column is a configuration error (D-11). Optional
    columns only warn, so partial sources keep working.
    """
    known = {str(x).strip() for x in available if str(x).strip()}
    missing_req, missing_opt = [], []
    for role, name in (cols or {}).items():
        if not name or name in known:
            continue
        (missing_req if role in REQUIRED_ROLES else missing_opt).append(f"{role} -> {name!r}")
    if missing_opt:
        print(f"[warn] 可选列映射未命中 ({where}): " + ", ".join(missing_opt) +
              f"; 可用列: {sorted(known)}", file=sys.stderr)
    if missing_req:
        raise SystemExit(
            f"列映射指向不存在的列 ({where}): " + ", ".join(missing_req) +
            f"; 可用列: {sorted(known)}"
        )


def load_tasks(source: str, cols: Dict[str, str], default_dur: int, sheet: str | None = None) -> List[Dict[str, Any]]:
    ext = os.path.splitext(source)[1].lower()
    raw_rows: List[Dict[str, Any]] = []
    if ext == ".json":
        with open(source, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        raw_rows = data.get("tasks", data) if isinstance(data, dict) else data
        if raw_rows and isinstance(raw_rows[0], dict):
            require_columns(list(raw_rows[0].keys()), cols, f"{os.path.basename(source)} 首行字段")
    elif ext == ".csv":
        with open(source, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            require_columns(reader.fieldnames or [], cols, f"{os.path.basename(source)} 表头")
            raw_rows = list(reader)
    elif ext in (".xlsx", ".xls"):
        try:
            import openpyxl
        except ImportError as exc:
            raise SystemExit("openpyxl is required to read .xlsx files") from exc
        wb = openpyxl.load_workbook(source, data_only=True)
        if sheet:
            if sheet not in wb.sheetnames:
                raise SystemExit(
                    f"worksheet {sheet!r} not found in {os.path.basename(source)}; "
                    f"available: {wb.sheetnames}"
                )
            ws = wb[sheet]
        else:
            ws = wb.active
        headers = [str(c.value or "").strip() for c in next(ws.iter_rows(min_row=1, max_row=1))]
        require_columns(headers, cols, f"{os.path.basename(source)}!{ws.title} 表头")
        for row in ws.iter_rows(min_row=2, values_only=True):
            raw_rows.append({headers[i]: row[i] for i in range(min(len(headers), len(row)))})
    else:
        raise SystemExit(f"unsupported input format: {ext}")

    tasks: List[Dict[str, Any]] = []
    for idx, r in enumerate(raw_rows):
        row_ctx = f"第 {idx + 2} 行"
        uid = str(r.get(cols.get("uid", "uid")) or f"t{idx+1:03d}").strip()
        code = str(r.get(cols.get("code", "code")) or uid).strip()
        name = str(r.get(cols.get("name", "name")) or "").strip()
        start_dt = parse_dt(r.get(cols.get("start", "start_str")), f"{row_ctx} uid={uid} 字段=start")
        dur_raw = r.get(cols.get("dur", "dur"))
        try:
            dur = int(float(dur_raw)) if dur_raw not in (None, "") else default_dur
        except Exception:
            dur = default_dur
        end_raw = r.get(cols.get("end", "end_str"))
        end_dt = (parse_dt(end_raw, f"{row_ctx} uid={uid} 字段=end")
                  if end_raw not in (None, "") else (start_dt + dt.timedelta(minutes=max(0, dur))))
        if end_dt < start_dt:
            end_dt = start_dt + dt.timedelta(minutes=max(0, dur))
        start_str = start_dt.strftime("%Y-%m-%d %H:%M")
        end_str = end_dt.strftime("%Y-%m-%d %H:%M")
        time_range = f"{start_dt.strftime('%H:%M')}-{end_dt.strftime('%H:%M')}"
        tasks.append({
            "uid": uid,
            "code": code,
            "name": name,
            "date": start_dt.strftime("%Y-%m-%d"),
            "start_str": start_str,
            "end_str": end_str,
            "time_range": time_range,
            "start_ts": int(start_dt.timestamp()),
            "end_ts": int(end_dt.timestamp()),
            "dept": str(r.get(cols.get("dept", "dept")) or "").strip(),
            "sys": str(r.get(cols.get("sys", "sys")) or "").strip(),
            "owner": str(r.get(cols.get("owner", "owner")) or "").strip(),
            "wbs": str(r.get(cols.get("wbs", "wbs")) or "").strip(),
            "dur": dur,
            "preds": parse_preds(r.get(cols.get("preds", "preds"))),
            "status": str(r.get(cols.get("status", "status")) or "pending").strip().lower(),
            "drill": str(r.get(cols.get("drill", "drill")) or "").strip(),
            "is_summary": str(r.get(cols.get("summary", "summary")) or "").strip().lower() in ("是", "1", "true", "y", "yes"),
        })
    return tasks


def apply_year_override(tasks: List[Dict[str, Any]], year: Any) -> List[Dict[str, Any]]:
    """Force every task onto a target calendar year.

    Source plans often carry a stale or placeholder year in the text cells while the
    month/day/time are correct. Rewriting only the year keeps the编排 intact.
    """
    if year in (None, "", 0):
        return tasks
    target = int(year)
    changed = 0
    for t in tasks:
        sdt = parse_dt(t["start_str"])
        edt = parse_dt(t["end_str"])
        if sdt.year != target or edt.year != target:
            try:
                sdt = sdt.replace(year=target)
                edt = edt.replace(year=target)
            except ValueError:
                print(f"[warn] cannot move {t['uid']} to year {target}")
                continue
            t["start_str"] = sdt.strftime("%Y-%m-%d %H:%M")
            t["end_str"] = edt.strftime("%Y-%m-%d %H:%M")
            t["date"] = sdt.strftime("%Y-%m-%d")
            t["time_range"] = sdt.strftime("%H:%M") + "-" + edt.strftime("%H:%M")
            t["start_ts"] = int(sdt.timestamp())
            t["end_ts"] = int(edt.timestamp())
            changed += 1
    if changed:
        print(f"[info] year_override={target}: re-dated {changed} task(s)")
    return tasks


def esc_xml(s: Any) -> str:
    return htmllib.escape(str(s or ""), quote=True)


def layout_dag(tasks: List[Dict[str, Any]], cfg: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, str]]]:
    lcfg = cfg.get("dag_layout", {})
    day_gap_x = float(lcfg.get("day_gap_x", 96))
    col_gap_x = float(lcfg.get("col_gap_x", 48))
    node_h = float(lcfg.get("node_h", 54))
    min_w = float(lcfg.get("node_min_w", 240))
    max_w = float(lcfg.get("node_max_w", 460))
    palette = lcfg.get("day_palette") or ["#F8FAFC", "#F3F7FC", "#F7FAF8"]

    uid_set = {t["uid"] for t in tasks}
    edges: List[Dict[str, str]] = []
    seen_edges = set()
    for t in tasks:
        for p in t["preds"]:
            if p not in uid_set:
                print(f"[warn] drop missing pred {p} -> {t['uid']}")
                continue
            key = (p, t["uid"])
            if key not in seen_edges:
                seen_edges.add(key)
                edges.append({"from": p, "to": t["uid"]})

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
            return sum(10.4 if ord(c) > 0x2E80 else 5.6 for c in s)

        need = max(
            _text_w(t["name"]) + 28,
            _text_w(t["code"]) + 28,
            _text_w(t["time_range"]) + 28,
        )
        w = max(min_w, min(max_w, need))
        t["w"] = round(w, 1)
        t["h"] = node_h

    # First pass: compute max column height for centering
    max_col_h = 0.0
    for d in dates:
        buckets = day_buckets[d]
        for hhmm in sorted(buckets.keys()):
            items = sorted(buckets[hhmm], key=lambda x: (x["end_ts"], x["code"]))
            col_h = len(items) * node_h + max(0, len(items) - 1) * 18
            if col_h > max_col_h:
                max_col_h = col_h

    band_pad_x = 24.0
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
            col_h = len(items) * node_h + max(0, len(items) - 1) * 18
            y_start = band_top_pad + (content_h - col_h) / 2.0

            for idx, it in enumerate(items):
                it["x"] = round(x_cur, 1)
                it["y"] = round(y_start + idx * (node_h + 18.0), 1)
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


def build_svg(payload: Dict[str, Any], cfg: Dict[str, Any], wall_mode: bool) -> str:
    tasks = {t["uid"]: t for t in payload["tasks"]}
    edges = payload["edges"]
    day_bands = payload["day_bands"]
    time_ticks = payload["time_ticks"]
    cw = payload["canvas_w"]
    ch = payload["canvas_h"]

    lcfg = cfg.get("dag_layout", {})
    wcfg = cfg.get("wall_print_html", {})
    pcfg = cfg.get("project", {})
    rf = lcfg.get("red_flag", {})
    rf_enabled = bool(rf.get("enabled", True))
    rf_r = float(rf.get("radius", 8))
    rf_stroke = rf.get("stroke", "#DC2626")
    rf_fill = rf.get("fill", "#FEF2F2")
    rf_dash = rf.get("dash", "2,2")
    rf_done_fill = rf.get("completed_fill", "#DC2626")

    # Sandbox / drill tasks can be visually separated from live-cutover tasks.
    sb = lcfg.get("sandbox", {})
    sb_enabled = bool(sb.get("enabled", False))
    sb_values = [str(v) for v in (sb.get("values") or ["沙"])]
    sb_fill = sb.get("fill", "#FFF7ED")
    sb_stroke = sb.get("stroke", "#EA580C")
    sb_dash = sb.get("dash", "6,3")
    sb_badge = sb.get("badge", "沙盘")
    sb_badge_fill = sb.get("badge_fill", "#EA580C")
    sb_badge_text = sb.get("badge_text", "#FFFFFF")
    sb_text = sb.get("text", "#7C2D12")

    # Summary rows (摘要项) are kept as real nodes, but need their own look.
    sm = lcfg.get("summary", {})
    sm_enabled = bool(sm.get("enabled", True))
    sm_fill = sm.get("fill", "#EFF6FF")
    sm_stroke = sm.get("stroke", "#1D4ED8")
    sm_inner = sm.get("inner_stroke", "#BFDBFE")
    sm_badge = sm.get("badge", "汇总")
    sm_badge_fill = sm.get("badge_fill", "#1D4ED8")
    sm_badge_text = sm.get("badge_text", "#FFFFFF")
    sm_text = sm.get("text", "#1E3A8A")

    top_off = float(wcfg.get("banner_height", 76)) if wall_mode else 0.0
    bot_h = float(wcfg.get("legend_height", 54)) if wall_mode else 0.0
    total_w = cw
    total_h = int(math.ceil(ch + top_off + bot_h))

    edge_color = lcfg.get("edge_color", "#94A3B8")
    cross_color = lcfg.get("cross_day_color", "#334155")
    cross_dash = lcfg.get("cross_day_dash", "4,3")

    parts = [
        f'<svg id="scene" xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="{total_h}" '
        f'viewBox="0 0 {total_w} {total_h}" style="background:#FFFFFF;font-family:\'PingFang SC\',\'Microsoft YaHei\',sans-serif;">',
        '<defs>',
        f'  <marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 8 4 L 0 7 z" fill="{edge_color}" /></marker>',
        f'  <marker id="arrowCross" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 1 L 8 4 L 0 7 z" fill="{cross_color}" /></marker>',
        '</defs>',
    ]

    if wall_mode:
        banner_bg = wcfg.get("banner_bg", "#1E3A5F")
        pname = esc_xml(pcfg.get("name", "项目关键任务依赖图"))
        psub = esc_xml(pcfg.get("subtitle", ""))
        rule = esc_xml(pcfg.get("rule_summary", ""))
        parts.append(f'<rect x="26" y="14" width="{total_w-52}" height="{top_off-22}" rx="10" fill="{banner_bg}" />')
        parts.append(f'<text x="52" y="50" font-size="24" font-weight="700" fill="#FFFFFF">{pname} · 关键任务依赖关系图（上墙作战打印版）</text>')
        n_sum = sum(1 for v in tasks.values() if v.get("is_summary"))
        sum_note = f"（含 {n_sum} 汇总项）" if n_sum else ""
        parts.append(f'<text x="{total_w-52}" y="48" font-size="14" fill="#E2E8F0" text-anchor="end">{psub} ｜ {len(tasks)} 任务{sum_note} ｜ {len(edges)} 依赖 ｜ {rule}</text>')

    for b in day_bands:
        by = 12 + top_off
        bh = ch - 24
        parts.append(f'<rect x="{b["x"]}" y="{by}" width="{b["w"]}" height="{bh}" rx="12" fill="{b["bg"]}" stroke="#94A3B8" stroke-width="1.6" stroke-dasharray="8,5" />')
        parts.append(f'<text x="{b["x"]+18}" y="{by+28}" font-size="16" font-weight="700" fill="#1E3A5F">{esc_xml(b["label"])}</text>')
        parts.append(f'<text x="{b["x"]+b["w"]-18}" y="{by+27}" font-size="12" font-weight="700" fill="#334155" text-anchor="end">{b["count"]} 项关键任务</text>')

    for tk in time_ticks:
        tx = tk["x"]
        tw = tk["w"]
        ty1 = 54 + top_off
        ty2 = ch - 16 + top_off
        parts.append(f'<line x1="{tx}" y1="{ty1}" x2="{tx}" y2="{ty2}" stroke="#CBD5E1" stroke-width="1" stroke-dasharray="3,4" />')
        cx = tx + tw / 2.0
        parts.append(f'<rect x="{cx-26}" y="{ty1-12}" width="52" height="19" rx="9" fill="#FFFFFF" stroke="#94A3B8" stroke-width="1" />')
        parts.append(f'<text x="{cx}" y="{ty1+1}" font-size="10.5" font-weight="700" fill="#334155" text-anchor="middle">{esc_xml(tk["label"])}</text>')

    # Edges
    in_map: Dict[str, List[Dict[str, str]]] = {}
    out_map: Dict[str, List[Dict[str, str]]] = {}
    for e in edges:
        in_map.setdefault(e["to"], []).append(e)
        out_map.setdefault(e["from"], []).append(e)
    for k in in_map:
        in_map[k].sort(key=lambda e: tasks[e["from"]]["y"])
    for k in out_map:
        out_map[k].sort(key=lambda e: tasks[e["to"]]["y"])

    for e in edges:
        s = tasks[e["from"]]
        t = tasks[e["to"]]
        out_list = out_map[e["from"]]
        out_idx = out_list.index(e)
        out_off = ((out_idx - (len(out_list) - 1) / 2.0) * min(6.0, 24.0 / len(out_list))) if len(out_list) > 1 else 0.0
        in_list = in_map[e["to"]]
        in_idx = in_list.index(e)
        in_off = ((in_idx - (len(in_list) - 1) / 2.0) * min(6.0, 24.0 / len(in_list))) if len(in_list) > 1 else 0.0

        x1 = s["x"] + s["w"]
        y1 = s["y"] + s["h"] / 2.0 + out_off + top_off
        x2 = t["x"]
        y2 = t["y"] + t["h"] / 2.0 + in_off + top_off

        if x1 <= x2 - 12:
            mid_x = x1 + max(16.0, min(36.0, (x2 - x1) * 0.45))
            d = f"M {x1} {y1} L {mid_x} {y1} L {mid_x} {y2} L {x2} {y2}"
        else:
            detour_y = (max(s["y"] + s["h"], t["y"] + t["h"]) + 14 + top_off) if y1 <= y2 else (min(s["y"], t["y"]) - 14 + top_off)
            d = f"M {x1} {y1} L {x1+14} {y1} L {x1+14} {detour_y} L {x2-14} {detour_y} L {x2-14} {y2} L {x2} {y2}"

        cross = s["date"] != t["date"]
        stroke = cross_color if cross else edge_color
        dash = f' stroke-dasharray="{cross_dash}"' if cross else ""
        marker = "url(#arrowCross)" if cross else "url(#arrow)"
        parts.append(
            f'<path class="edge" data-from="{esc_xml(e["from"])}" data-to="{esc_xml(e["to"])}" '
            f'data-cross="{1 if cross else 0}" d="{d}" fill="none" stroke="{stroke}" '
            f'stroke-width="1.35"{dash} marker-end="{marker}" />'
        )

    # Nodes
    for t in payload["tasks"]:
        x, y, w, h = t["x"], t["y"] + top_off, t["w"], t["h"]
        rx = h / 2.0
        parts.append(
            f'<g class="node" data-uid="{esc_xml(t["uid"])}" data-code="{esc_xml(t["code"])}" '
            f'data-name="{esc_xml(t["name"])}" data-dept="{esc_xml(t["dept"])}" data-sys="{esc_xml(t["sys"])}" '
            f'data-owner="{esc_xml(t["owner"])}" data-wbs="{esc_xml(t["wbs"])}" data-dur="{esc_xml(t["dur"])}" '
            f'data-range="{esc_xml(t["time_range"])}" data-preds="{esc_xml(",".join(t["preds"]))}" data-drill="{esc_xml(t.get("drill", ""))}" data-summary="{1 if t.get("is_summary") else 0}">'
        )
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" ry="{rx}" fill="#FFFFFF" stroke="#334155" stroke-width="1.4" />')
        text_shift = 0.0
        is_summary = sm_enabled and bool(t.get("is_summary"))
        is_sandbox = sb_enabled and t.get("drill", "") in sb_values
        if is_summary:
            # Double frame: outer deep blue capsule + inner light frame.
            parts.append(
                f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" ry="{rx}" '
                f'fill="{sm_fill}" stroke="{sm_stroke}" stroke-width="2.2" />'
            )
            parts.append(
                f'<rect x="{x+4}" y="{y+4}" width="{w-8}" height="{h-8}" rx="{max(2.0, rx-4)}" ry="{max(2.0, rx-4)}" '
                f'fill="none" stroke="{sm_inner}" stroke-width="1.2" />'
            )
            badge_w = 30 + 11 * max(0, len(sm_badge) - 2)
            bx = x + w - badge_w - 8
            parts.append(
                f'<rect x="{bx}" y="{y-9}" width="{badge_w}" height="17" rx="8.5" fill="{sm_badge_fill}" />'
            )
            parts.append(
                f'<text x="{bx+badge_w/2}" y="{y+3}" font-size="9.5" font-weight="700" '
                f'fill="{sm_badge_text}" text-anchor="middle">{esc_xml(sm_badge)}</text>'
            )
        elif is_sandbox:
            # Overlay the sandbox styling on top of the base capsule.
            parts.append(
                f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" ry="{rx}" '
                f'fill="{sb_fill}" stroke="{sb_stroke}" stroke-width="1.8" stroke-dasharray="{sb_dash}" />'
            )
            badge_w = 34 + 11 * max(0, len(sb_badge) - 2)
            bx = x + w - badge_w - 8
            parts.append(
                f'<rect x="{bx}" y="{y-9}" width="{badge_w}" height="17" rx="8.5" '
                f'fill="{sb_badge_fill}" />'
            )
            parts.append(
                f'<text x="{bx+badge_w/2}" y="{y+3}" font-size="9.5" font-weight="700" '
                f'fill="{sb_badge_text}" text-anchor="middle">{esc_xml(sb_badge)}</text>'
            )
        if rf_enabled:
            is_done = t.get("status") in ("done", "completed", "finished")
            fill_c = rf_done_fill if is_done else rf_fill
            parts.append(
                f'<circle cx="{x+18}" cy="{y+h/2}" r="{rf_r}" fill="{fill_c}" '
                f'stroke="{rf_stroke}" stroke-width="1.2" stroke-dasharray="{rf_dash}" />'
            )
            text_shift = 8.0
        cx = x + w / 2.0 + text_shift
        if is_summary:
            name_color = sm_text
        elif is_sandbox:
            name_color = sb_text
        else:
            name_color = "#1E293B"
        parts.append(f'<text x="{cx}" y="{y+17}" font-size="11" font-weight="700" fill="#0F172A" text-anchor="middle">{esc_xml(t["code"])}</text>')
        parts.append(f'<text x="{cx}" y="{y+32}" font-size="10.2" fill="{name_color}" text-anchor="middle">{esc_xml(t["name"])}</text>')
        parts.append(f'<text x="{cx}" y="{y+46}" font-size="9.2" fill="#475569" text-anchor="middle">{esc_xml(t["time_range"])}</text>')
        parts.append("</g>")

    if wall_mode:
        ly = ch + top_off + 8
        legend_txt = esc_xml(wcfg.get("legend_text", ""))
        parts.append(f'<rect x="26" y="{ly}" width="{total_w-52}" height="{bot_h-16}" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.2" />')
        parts.append(f'<text x="52" y="{ly+24}" font-size="13.5" fill="#334155">{legend_txt}</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def build_interactive_html(payload: Dict[str, Any], svg_xml: str, cfg: Dict[str, Any]) -> str:
    pname = htmllib.escape(cfg.get("project", {}).get("name", "项目关键任务依赖图"))
    data_json = json.dumps(payload, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<title>{pname} · 交互式 DAG</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "PingFang SC", "Microsoft YaHei", sans-serif; background: #F1F5F9; color: #0F172A; }}
  .toolbar {{ position: fixed; top: 0; left: 0; right: 0; height: 48px; background: #FFFFFF; border-bottom: 1px solid #CBD5E1; display: flex; align-items: center; gap: 10px; padding: 0 16px; z-index: 50; }}
  .toolbar input {{ width: 260px; padding: 6px 10px; border: 1px solid #CBD5E1; border-radius: 6px; font-size: 13px; }}
  .toolbar button {{ padding: 6px 12px; border: 1px solid #CBD5E1; background: #F8FAFC; border-radius: 6px; cursor: pointer; font-size: 13px; }}
  .toolbar button:hover {{ background: #E2E8F0; }}
  .viewport {{ margin-top: 48px; width: 100vw; height: calc(100vh - 48px); overflow: auto; }}
  .stage {{ transform-origin: 0 0; display: inline-block; }}
  .dim {{ opacity: 0.16; }}
  .hi-node rect {{ stroke: #1C4FDB !important; stroke-width: 2.6 !important; }}
  .hi-edge {{ stroke: #1C4FDB !important; stroke-width: 2.4 !important; opacity: 1 !important; }}
  .tooltip {{ position: fixed; pointer-events: none; display: none; background: #0F172A; color: #F8FAFC; padding: 10px 12px; border-radius: 8px; font-size: 12px; line-height: 1.5; max-width: 360px; z-index: 100; }}
</style>
</head>
<body>
<div class="toolbar">
  <b>{pname}</b>
  <input id="q" type="search" placeholder="搜索编号 / 名称 / 系统 / 部门..." />
  <button id="toggleEdges">隐藏/显示连线</button>
  <button id="fitBtn">适应视图</button>
  <button id="zoomOut">-</button>
  <span id="zoomPct">100%</span>
  <button id="zoomIn">+</button>
</div>
<div class="viewport" id="vp">
  <div class="stage" id="stage">{svg_xml}</div>
</div>
<div class="tooltip" id="tip"></div>
<script>
const DATA = {data_json};
let scale = 1, edgesVisible = true;
const stage = document.getElementById('stage');
const vp = document.getElementById('vp');
const tip = document.getElementById('tip');
const pct = document.getElementById('zoomPct');
function applyScale() {{
  stage.style.transform = `scale(${{scale}})`;
  pct.textContent = `${{Math.round(scale * 100)}}%`;
}}
function fitView() {{
  const svg = document.getElementById('scene');
  const w = parseFloat(svg.getAttribute('width')) || 1;
  const h = parseFloat(svg.getAttribute('height')) || 1;
  scale = Math.min((vp.clientWidth - 24) / w, (vp.clientHeight - 24) / h, 1);
  if (scale <= 0) scale = 0.2;
  applyScale();
}}
document.getElementById('zoomIn').onclick = () => {{ scale = Math.min(3, scale * 1.2); applyScale(); }};
document.getElementById('zoomOut').onclick = () => {{ scale = Math.max(0.08, scale / 1.2); applyScale(); }};
document.getElementById('fitBtn').onclick = fitView;
document.getElementById('toggleEdges').onclick = () => {{
  edgesVisible = !edgesVisible;
  document.querySelectorAll('.edge').forEach(e => e.style.display = edgesVisible ? '' : 'none');
}};
document.getElementById('q').addEventListener('input', (ev) => {{
  const kw = ev.target.value.trim().toLowerCase();
  document.querySelectorAll('.node').forEach(n => {{
    const txt = (n.dataset.code + n.dataset.name + n.dataset.sys + n.dataset.dept).toLowerCase();
    n.classList.toggle('dim', !!kw && !txt.includes(kw));
  }});
}});
const nodes = [...document.querySelectorAll('.node')];
const edges = [...document.querySelectorAll('.edge')];
function clearHighlight() {{
  nodes.forEach(n => n.classList.remove('dim', 'hi-node'));
  edges.forEach(e => {{
    e.classList.remove('dim', 'hi-edge');
    const cross = e.dataset.cross === '1';
    e.setAttribute('stroke', cross ? '#334155' : '#94A3B8');
    e.setAttribute('stroke-width', '1.35');
  }});
}}
nodes.forEach(n => {{
  n.addEventListener('mouseenter', () => {{
    const uid = n.dataset.uid;
    const rel = new Set([uid]);
    edges.forEach(e => {{
      if (e.dataset.from === uid) rel.add(e.dataset.to);
      if (e.dataset.to === uid) rel.add(e.dataset.from);
    }});
    nodes.forEach(x => {{
      x.classList.toggle('hi-node', x.dataset.uid === uid);
      x.classList.toggle('dim', !rel.has(x.dataset.uid));
    }});
    edges.forEach(e => {{
      const hit = e.dataset.from === uid || e.dataset.to === uid;
      e.classList.toggle('hi-edge', hit);
      e.classList.toggle('dim', !hit);
    }});
    tip.style.display = 'block';
    tip.innerHTML = `<b>${{n.dataset.code}}</b> ${{n.dataset.name}}<br>时间: ${{n.dataset.range}} (${{n.dataset.dur}}m)<br>归属: ${{n.dataset.dept}} / ${{n.dataset.sys}}<br>负责人: ${{n.dataset.owner}} | WBS: ${{n.dataset.wbs}}<br>前置: ${{n.dataset.preds || '无'}}`;
  }});
  n.addEventListener('mousemove', (ev) => {{
    tip.style.left = (ev.clientX + 14) + 'px';
    tip.style.top = (ev.clientY + 14) + 'px';
  }});
  n.addEventListener('mouseleave', () => {{
    tip.style.display = 'none';
    clearHighlight();
  }});
}});
window.addEventListener('load', fitView);
</script>
</body>
</html>"""


def build_wall_print_html(svg_xml: str, cfg: Dict[str, Any], width_px: int, height_px: int) -> str:
    wcfg = cfg.get("wall_print_html", {})
    dpi = float(wcfg.get("dpi", 96.0))
    w_mm = round(width_px * 25.4 / dpi, 2)
    h_mm = round(height_px * 25.4 / dpi, 2)
    pname = htmllib.escape(cfg.get("project", {}).get("name", "项目关键任务依赖图"))
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<title>{pname} · 上墙打印版</title>
<style>
  @page {{ size: {w_mm}mm {h_mm}mm; margin: 0; }}
  html, body {{ margin: 0; padding: 0; background: #FFFFFF; width: {w_mm}mm; height: {h_mm}mm; overflow: hidden; }}
  svg {{ display: block; width: {w_mm}mm; height: {h_mm}mm; }}
</style>
</head>
<body>
{svg_xml}
</body>
</html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=None)
    ap.add_argument("--input", default=None)
    ap.add_argument("--sheet", default=None)
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--prefix", default=None)
    ap.add_argument("--project-name", default=None)
    ap.add_argument("--no-red-flag", action="store_true")
    args = ap.parse_args()

    from _config_util import deep_merge, load_config
    base_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "config.example.json")
    with open(base_path, "r", encoding="utf-8-sig") as f:
        base_cfg = json.load(f)
    cfg = deep_merge(base_cfg, load_config(args.config))

    if args.input:
        cfg["input"]["source"] = args.input
    if args.sheet:
        cfg["input"]["sheet_name"] = args.sheet
    if args.out_dir:
        cfg["output"]["out_dir"] = args.out_dir
    if args.prefix:
        cfg["project"]["prefix"] = args.prefix
    if args.project_name:
        cfg["project"]["name"] = args.project_name
    if args.no_red_flag:
        cfg["dag_layout"]["red_flag"]["enabled"] = False

    src = cfg["input"]["source"]
    if not src or not os.path.exists(src):
        raise SystemExit(f"input source not found: {src}")

    tasks = load_tasks(src, cfg["input"].get("columns", {}), int(cfg["input"].get("default_dur_minutes", 30)), cfg["input"].get("sheet_name"))
    if not tasks:
        raise SystemExit(f"no task rows loaded from {src}; check the sheet name and column mapping")
    tasks = apply_year_override(tasks, cfg["input"].get("year_override"))
    payload, _ = layout_dag(tasks, cfg)

    svg_inter = build_svg(payload, cfg, wall_mode=False)
    svg_wall = build_svg(payload, cfg, wall_mode=True)

    out_dir = cfg["output"].get("out_dir", ".")
    os.makedirs(out_dir, exist_ok=True)
    prefix = cfg["project"].get("prefix", "project")
    vtag = cfg["output"].get("version_tag", "")

    dag_path = os.path.join(out_dir, f"{prefix}{vtag}-dag.html")
    wall_path = os.path.join(out_dir, f"{prefix}{vtag}-wall_print.html")

    with open(dag_path, "w", encoding="utf-8") as f:
        f.write(build_interactive_html(payload, svg_inter, cfg))

    top_off = float(cfg["wall_print_html"].get("banner_height", 76))
    bot_h = float(cfg["wall_print_html"].get("legend_height", 54))
    wall_h = int(math.ceil(payload["canvas_h"] + top_off + bot_h))

    with open(wall_path, "w", encoding="utf-8") as f:
        f.write(build_wall_print_html(svg_wall, cfg, payload["canvas_w"], wall_h))

    print(json.dumps({
        "dag_html": os.path.abspath(dag_path),
        "wall_print_html": os.path.abspath(wall_path),
        "tasks": len(payload["tasks"]),
        "edges": len(payload["edges"]),
        "canvas_w": payload["canvas_w"],
        "wall_h": wall_h,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
