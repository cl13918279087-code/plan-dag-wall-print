#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V1.2.1 Phase A module: interactive DAG HTML and wall-print HTML packagers."""
import html
import json
from typing import Any, Dict


def json_for_inline_script(obj: Any) -> str:
    """D6: 把对象序列化成可安全内联进 <script> 的 JSON。

    json.dumps 不会转义 `<`，任务名里的 `</script>` 会提前闭合脚本，
    形成结构性 XSS。JSON 允许 \u003c 这类转义，且不影响 JSON.parse，
    因此统一把 <, >, & 和 U+2028/U+2029 转掉。
    """
    s = json.dumps(obj, ensure_ascii=False)
    return (
        s.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def build_interactive_html(payload: Dict[str, Any], svg_xml: str, cfg: Dict[str, Any]) -> str:
    pname = html.escape(cfg.get("project", {}).get("name", "项目关键任务依赖图"))
    data_json = json_for_inline_script(payload)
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
    pname = html.escape(cfg.get("project", {}).get("name", "项目关键任务依赖图"))
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<title>{pname} · 上墙打印版</title>
<style>
  @page {{ size: {w_mm}mm {h_mm}mm; margin: 0; }}
  html, body {{ margin: 0; padding: 0; background: #FFFFFF; width: {w_mm}mm; height: {h_mm}mm; overflow: hidden;
    -webkit-print-color-adjust: exact; print-color-adjust: exact; color-adjust: exact; }}
  svg {{ display: block; width: {w_mm}mm; height: {h_mm}mm;
    -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
</style>
</head>
<body>
{svg_xml}
</body>
</html>"""


__all__ = ["build_interactive_html", "build_wall_print_html"]
