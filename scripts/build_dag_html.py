#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Phase A orchestrator for plan-dag-wall-print (V1.2.3).

All domain logic has been moved into focused modules:
  - io_loader.py      (ingestion, column validation, datetime & year normalization)
  - layout_engine.py  (DAG edge normalization, strict time-staggered layout)
  - svg_renderer.py   (XML-escaped SVG generation)
  - html_packager.py  (interactive & wall-print HTML packaging)

This file remains as the CLI entry point and backwards-compatible facade.
"""
import argparse
import json
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from _config_util import load_config, require_python, validate_config  # noqa: E402
from html_packager import build_interactive_html, build_wall_print_html  # noqa: E402
from io_loader import (  # noqa: E402
    EXCEL_EPOCH,
    REQUIRED_ROLES,
    apply_year_override,
    load_tasks,
    parse_dt,
    parse_preds,
    require_columns,
)
from layout_engine import layout_dag  # noqa: E402
from svg_renderer import build_svg, esc_xml  # noqa: E402


def main():
    require_python()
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
    base_cfg = {}
    if os.path.exists(base_path):
        with open(base_path, "r", encoding="utf-8-sig") as f:
            base_cfg = json.load(f)
    else:
        raise SystemExit(
            "缺少必需资源 assets/config.example.json；请完整安装技能包（缺省配置段由该文件提供）")
    cfg = deep_merge(base_cfg, load_config(args.config))

    _cfg_errors, _cfg_warnings = validate_config(cfg)
    for _w in _cfg_warnings:
        print(f"[warn] config: {_w}", file=sys.stderr)
    for _e in _cfg_errors:
        print(f"[error] config: {_e}", file=sys.stderr)
    if _cfg_errors:
        raise SystemExit(2)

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
