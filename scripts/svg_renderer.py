#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V1.2.4 Phase A module: XML-escaped SVG builder for interactive and wall-print views."""
import datetime as dt
import html
import math
import re
from typing import Any, Dict, List

try:
    from _config_util import safe_color as _safe_color
except Exception:  # pragma: no cover - kept for odd import orders
    import re as _re

    _HEX = _re.compile(r"^#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")

    def _safe_color(value: Any, default: str, where: str = "") -> str:
        s = str(value or "").strip()
        return s if _HEX.match(s) else default


def esc_xml(s: Any) -> str:
    return html.escape(str(s or ""), quote=True)



def build_svg(payload: Dict[str, Any], cfg: Dict[str, Any], wall_mode: bool) -> str:
    tasks = {t["uid"]: t for t in payload["tasks"]}
    edges = payload["edges"]
    day_bands = payload["day_bands"]
    time_ticks = payload["time_ticks"]
    cw = payload["canvas_w"]
    ch = payload["canvas_h"]

    lcfg = cfg.get("dag_layout", {})
    nscale = float(lcfg.get("node_scale", 1.0) or 1.0)
    nradius = lcfg.get("node_radius")
    try:
        nradius = None if nradius in (None, "", "auto") else float(nradius)
    except (TypeError, ValueError):
        nradius = None
    wcfg = cfg.get("wall_print_html", {})
    pcfg = cfg.get("project", {})
    rf = lcfg.get("red_flag", {})
    rf_enabled = bool(rf.get("enabled", True))
    rf_r = float(rf.get("radius", 8))
    rf_stroke = _safe_color(rf.get("stroke"), "#DC2626", "dag_layout.red_flag.stroke")
    rf_fill = _safe_color(rf.get("fill"), "#FEF2F2", "dag_layout.red_flag.fill")
    rf_dash = rf.get("dash") or "2,2"
    rf_done_fill = _safe_color(rf.get("completed_fill"), "#DC2626", "dag_layout.red_flag.completed_fill")

    # Sandbox / drill tasks can be visually separated from live-cutover tasks.
    sb = lcfg.get("sandbox", {})
    sb_enabled = bool(sb.get("enabled", False))
    sb_values = [str(v) for v in (sb.get("values") or ["沙"])]
    sb_fill = _safe_color(sb.get("fill"), "#FFF7ED", "dag_layout.sandbox.fill")
    sb_stroke = _safe_color(sb.get("stroke"), "#EA580C", "dag_layout.sandbox.stroke")
    sb_dash = sb.get("dash") or "6,3"
    sb_badge = sb.get("badge") or "沙盘"
    sb_badge_fill = _safe_color(sb.get("badge_fill"), "#EA580C", "dag_layout.sandbox.badge_fill")
    sb_badge_text = _safe_color(sb.get("badge_text"), "#FFFFFF", "dag_layout.sandbox.badge_text")
    sb_text = _safe_color(sb.get("text"), "#7C2D12", "dag_layout.sandbox.text")

    # Summary rows (摘要项) are kept as real nodes, but need their own look.
    sm = lcfg.get("summary", {})
    sm_enabled = bool(sm.get("enabled", True))
    sm_fill = _safe_color(sm.get("fill"), "#EFF6FF", "dag_layout.summary.fill")
    sm_stroke = _safe_color(sm.get("stroke"), "#1D4ED8", "dag_layout.summary.stroke")
    sm_inner = _safe_color(sm.get("inner_stroke"), "#BFDBFE", "dag_layout.summary.inner_stroke")
    sm_badge = sm.get("badge") or "汇总"
    sm_badge_fill = _safe_color(sm.get("badge_fill"), "#1D4ED8", "dag_layout.summary.badge_fill")
    sm_badge_text = _safe_color(sm.get("badge_text"), "#FFFFFF", "dag_layout.summary.badge_text")
    sm_text = _safe_color(sm.get("text"), "#1E3A8A", "dag_layout.summary.text")

    top_off = float(wcfg.get("banner_height", 76)) if wall_mode else 0.0
    bot_h = float(wcfg.get("legend_height", 54)) if wall_mode else 0.0
    total_w = cw
    total_h = int(math.ceil(ch + top_off + bot_h))

    edge_color = _safe_color(lcfg.get("edge_color"), "#94A3B8", "dag_layout.edge_color")
    cross_color = _safe_color(lcfg.get("cross_day_color"), "#334155", "dag_layout.cross_day_color")
    cross_dash = lcfg.get("cross_day_dash") or "4,3"

    parts = [
        f'<svg id="scene" xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="{total_h}" '
        f'viewBox="0 0 {total_w} {total_h}" style="background:#FFFFFF;font-family:\'PingFang SC\',\'Microsoft YaHei\',sans-serif;">',
        '<defs>',
        f'  <marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 8 4 L 0 7 z" fill="{edge_color}" /></marker>',
        f'  <marker id="arrowCross" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 1 L 8 4 L 0 7 z" fill="{cross_color}" /></marker>',
        '</defs>',
    ]

    if wall_mode:
        banner_bg = _safe_color(wcfg.get("banner_bg"), "#1E3A5F", "wall_print_html.banner_bg")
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
        parts.append(f'<rect x="{b["x"]}" y="{by}" width="{b["w"]}" height="{bh}" rx="12" fill="{_safe_color(b.get("bg"), "#F8FAFC", "dag_layout.day_palette")}" stroke="#94A3B8" stroke-width="1.6" stroke-dasharray="8,5" />')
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
        rx = nradius if nradius is not None else h / 2.0
        parts.append(
            f'<g class="node" data-uid="{esc_xml(t["uid"])}" data-code="{esc_xml(t["code"])}" '
            f'data-name="{esc_xml(t["name"])}" data-dept="{esc_xml(t["dept"])}" data-sys="{esc_xml(t["sys"])}" '
            f'data-owner="{esc_xml(t["owner"])}" data-wbs="{esc_xml(t["wbs"])}" data-dur="{esc_xml(t["dur"])}" '
            f'data-range="{esc_xml(t["time_range"])}" data-preds="{esc_xml(",".join(t["preds"]))}" data-drill="{esc_xml(t.get("drill", ""))}" data-summary="{1 if t.get("is_summary") else 0}">'
        )
        # Native SVG tooltip: renders on hover in browsers and in printed PDF viewers.
        _tip = " / ".join(
            str(v) for v in (t.get("code"), t.get("name"), t.get("dept"), t.get("owner"), t.get("time_range")) if str(v or "").strip()
        )
        parts.append(f'<title>{esc_xml(_tip)}</title>')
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
            badge_w = (30 + 11 * max(0, len(sm_badge) - 2)) * nscale
            bx = x + w - badge_w - 8
            parts.append(
                f'<rect x="{bx}" y="{y-9}" width="{badge_w}" height="17" rx="8.5" fill="{sm_badge_fill}" />'
            )
            parts.append(
                f'<text x="{bx+badge_w*nscale/2}" y="{y+3*nscale}" font-size="{9.5*nscale:g}" font-weight="700" '
                f'fill="{sm_badge_text}" text-anchor="middle">{esc_xml(sm_badge)}</text>'
            )
        elif is_sandbox:
            # Overlay the sandbox styling on top of the base capsule.
            parts.append(
                f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" ry="{rx}" '
                f'fill="{sb_fill}" stroke="{sb_stroke}" stroke-width="1.8" stroke-dasharray="{sb_dash}" />'
            )
            badge_w = (34 + 11 * max(0, len(sb_badge) - 2)) * nscale
            bx = x + w - badge_w - 8
            parts.append(
                f'<rect x="{bx}" y="{y-9*nscale}" width="{badge_w*nscale}" height="{17*nscale}" rx="{8.5*nscale}" '
                f'fill="{sb_badge_fill}" />'
            )
            parts.append(
                f'<text x="{bx+badge_w*nscale/2}" y="{y+3*nscale}" font-size="{9.5*nscale:g}" font-weight="700" '
                f'fill="{sb_badge_text}" text-anchor="middle">{esc_xml(sb_badge)}</text>'
            )
        if rf_enabled:
            is_done = t.get("status") in ("done", "completed", "finished")
            fill_c = rf_done_fill if is_done else rf_fill
            parts.append(
                f'<circle cx="{x+18*nscale}" cy="{y+h/2}" r="{rf_r*nscale}" fill="{fill_c}" '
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
        # 文本可用区：左让开红圈，右留 8 单位内边距（nscale=1 且单行时与原版等价）
        if rf_enabled:
            _lf = x + 18 * nscale + rf_r * nscale + 6.0
        else:
            _lf = x + 8.0 * nscale
        _rt = x + w - 9.0 * nscale
        _aw = max(40.0 * nscale, _rt - _lf - 3.0 * nscale)
        cx = (_lf + _rt) / 2.0

        def _wrap_name(s, aw):
            lines, cur, cw = [], "", 0.0
            for ch in str(s):
                wch = (10.4 if ord(ch) > 0x2E80 else 5.9) * nscale
                if cur and cw + wch > aw:
                    lines.append(cur)
                    cur, cw = ch, wch
                else:
                    cur += ch
                    cw += wch
            if cur:
                lines.append(cur)
            return lines or [""]

        _lines = _wrap_name(t["name"], _aw)
        _k = len(_lines)
        _top = max(0.0, (h - (46.0 + 13.0 * (_k - 1)) * nscale) / 2.0 - 4.0)
        _ly1 = y + _top + 17 * nscale
        _ly3 = y + _top + (32.0 + 13.0 * (_k - 1) + 14.0) * nscale
        parts.append(f'<text x="{cx}" y="{_ly1}" font-size="{11 * nscale:g}" font-weight="700" fill="#0F172A" text-anchor="middle">{esc_xml(t["code"])}</text>')
        for _i, _ln in enumerate(_lines):
            _ly = y + _top + (32.0 + 13.0 * _i) * nscale
            parts.append(f'<text x="{cx}" y="{_ly}" font-size="{10.2 * nscale:g}" fill="{name_color}" text-anchor="middle">{esc_xml(_ln)}</text>')
        parts.append(f'<text x="{cx}" y="{_ly3}" font-size="{9.2 * nscale:g}" fill="#475569" text-anchor="middle">{esc_xml(t["time_range"])}</text>')
        parts.append("</g>")

    if wall_mode:
        ly = ch + top_off + 8
        legend_txt = esc_xml(wcfg.get("legend_text", ""))
        parts.append(f'<rect x="26" y="{ly}" width="{total_w-52}" height="{bot_h-16}" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.2" />')
        parts.append(f'<text x="52" y="{ly+24}" font-size="13.5" fill="#334155">{legend_txt}</text>')

    parts.append("</svg>")
    return "\n".join(parts)


__all__ = ["build_svg", "esc_xml"]
