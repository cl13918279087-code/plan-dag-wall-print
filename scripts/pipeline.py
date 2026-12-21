#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""End-to-end orchestrator for plan-dag-wall-print (Phase A + Phase B + Phase C)."""
import argparse
import json
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


def run_cmd(cmd):
    print("[run]", " ".join(cmd))
    subprocess.run(cmd, check=True)


def run_phase_c(cfg, scripts_dir, py, prefix, vtag, out_dir, work_dir, big_pdf, pages):
    """Phase C: 从 big.pdf 派生带出血整幅稿与《印制交稿说明》。启未配置 print 段则跳过。"""
    pc = cfg.get("print") or {}
    if not pc.get("enabled", False):
        print("[phase-c] print.enabled is false, skipped")
        return
    if not os.path.exists(big_pdf):
        raise SystemExit(f"big pdf not found: {big_pdf} (run phase-b first)")

    import pymupdf
    doc = pymupdf.open(big_pdf)
    w_pt, h_pt = doc[0].rect.width, doc[0].rect.height
    doc.close()
    bleed = float(pc.get("bleed_mm", 3.0))
    k = 25.4 / 72.0
    w_mm = round(w_pt * k, 2)
    h_mm = round(h_pt * k, 2)
    total_w_mm = round(w_mm + 2 * bleed, 2)
    total_h_mm = round(h_mm + 2 * bleed, 2)

    master = os.path.join(
        out_dir, f"{prefix}{vtag}-整幅印刷稿-%dx%dmm-含{bleed:g}mm出血.pdf" % (round(total_w_mm), round(total_h_mm)))
    preview = os.path.join(work_dir, f"{prefix}{vtag}-整幅预览.png")

    cmd_m = [py, os.path.join(scripts_dir, "make_print_master.py"),
             "--src", big_pdf, "--out", master, "--bleed-mm", str(bleed),
             "--preview", preview, "--preview-dpi", str(float(pc.get("preview_dpi", 24.0)))]
    if pc.get("title"):
        cmd_m += ["--title", str(pc["title"]).format(project_name=cfg.get("project", {}).get("name", prefix))]
    if pc.get("author"):
        cmd_m += ["--author", str(pc["author"])]
    if pc.get("keywords"):
        cmd_m += ["--keywords", str(pc["keywords"])]
    if pc.get("check_words"):
        cmd_m += ["--check-words", ",".join(pc["check_words"])]
    if pc.get("expect_year"):
        cmd_m += ["--expect-year", str(pc["expect_year"])]
    run_cmd(cmd_m)

    spec = pc.get("spec") or {}
    if not spec.get("enabled", True):
        print("[phase-c] print.spec.enabled is false, skipped spec pdf")
        return

    spec_pdf = os.path.join(out_dir, f"{prefix}{vtag}-印制交稿说明.pdf")
    cmd_s = [py, os.path.join(scripts_dir, "make_print_spec.py"),
             "--out", spec_pdf,
             "--product-w-mm", str(w_mm), "--product-h-mm", str(h_mm),
             "--bleed-mm", str(bleed),
             "--main-file", os.path.basename(master),
             "--preview", f"{os.path.basename(preview)}:整幅缩略预览，供确认版式",
             "--title", cfg.get("project", {}).get("name", prefix)]
    if spec.get("subtitle_note"):
        cmd_s += ["--subtitle-note", str(spec["subtitle_note"])]
    for key, flag in (("task_count", "--task-count"), ("edge_count", "--edge-count"),
                      ("summary_count", "--summary-count"), ("sandbox_count", "--sandbox-count")):
        if spec.get(key) is not None:
            cmd_s += [flag, str(spec[key])]
    if pc.get("expect_year"):
        cmd_s += ["--year", str(pc["expect_year"])]
    run_cmd(cmd_s)
    print("[phase-c] done:", master, spec_pdf, "pages=%d" % pages)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--stage", default="all",
                    choices=["phase-a", "phase-b", "phase-c", "all"])
    ap.add_argument("--pages", type=int, default=None)
    ap.add_argument("--paper", default=None)
    ap.add_argument("--browser", default=None)
    args = ap.parse_args()

    from _config_util import load_config
    cfg = load_config(args.config)
    scripts_dir = _HERE
    py = sys.executable

    proj = cfg.get("project", {})
    out_cfg = cfg.get("output", {})
    prefix = proj.get("prefix", "project")
    vtag = out_cfg.get("version_tag", "")
    out_dir = out_cfg.get("out_dir", ".")
    work_dir = out_cfg.get("work_dir", "work")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(work_dir, exist_ok=True)

    wall_html = os.path.join(out_dir, f"{prefix}{vtag}-wall_print.html")
    big_pdf = os.path.join(work_dir, f"{prefix}{vtag}-big.pdf")
    meta_json = os.path.join(work_dir, f"{prefix}{vtag}-meta.json")
    probe_json = os.path.join(work_dir, f"{prefix}{vtag}-probe.json")

    if args.stage in ("phase-a", "all"):
        run_cmd([py, os.path.join(scripts_dir, "build_dag_html.py"), "--config", args.config])

    if args.stage in ("phase-b", "all"):
        if not os.path.exists(wall_html):
            raise SystemExit(f"wall print html not found: {wall_html} (run phase-a first)")
        cmd_r = [py, os.path.join(scripts_dir, "render_html_pdf.py"),
                 "--html", wall_html, "--out", big_pdf, "--json", meta_json]
        if args.browser:
            cmd_r += ["--browser", args.browser]
        run_cmd(cmd_r)

        meta = json.load(open(meta_json, encoding="utf-8-sig"))
        pb = cfg.get("phase_b", {})
        unit_w = pb.get("unit_w") or meta.get("unit_w") or meta["page_w_pt"]
        unit_h = pb.get("unit_h") or meta.get("unit_h") or meta["page_h_pt"]

        top_pad = float(pb.get("band_top_pad", 0.0))
        bot_pad = float(pb.get("band_bottom_pad", 6.0))
        run_cmd([
            py, os.path.join(scripts_dir, "probe_layout.py"),
            "--pdf", big_pdf, "--unit-w", str(unit_w), "--unit-h", str(unit_h),
            "--top-pad", str(top_pad), "--bottom-pad", str(bot_pad), "--json", probe_json,
        ])

        pages = args.pages or int(pb.get("pages", 18))
        paper = args.paper or pb.get("paper", "A3")
        out_pdf = os.path.join(out_dir, f"{prefix}{vtag}-上墙打印稿-{paper}-{pages}页.pdf")

        cmd_s = [
            py, os.path.join(scripts_dir, "split_wall_pdf.py"),
            "--config", args.config, "--src", big_pdf, "--out", out_pdf,
            "--pages", str(pages), "--paper", paper,
            "--unit-w", str(unit_w), "--unit-h", str(unit_h),
            "--auto-band-json", probe_json,
        ]
        run_cmd(cmd_s)

        size_map = {"A4": "297x210", "A3": "420x297", "A2": "594x420", "A1": "841x594"}
        sz = pb.get("paper_size") or size_map.get(paper.upper(), "420x297")
        hdr_mm = pb.get("header_height_mm")
        cmd_v = [
            py, os.path.join(scripts_dir, "verify_pdf.py"),
            "--pdf", out_pdf, "--pages", str(pages), "--size", sz,
            "--json", os.path.join(work_dir, "verify.json"),
        ]
        if hdr_mm:
            cmd_v += ["--header-mm", str(hdr_mm)]
        run_cmd(cmd_v)

    if args.stage in ("phase-c", "all"):
        run_phase_c(cfg, scripts_dir, py, prefix, vtag, out_dir, work_dir, big_pdf,
                    args.pages or int(cfg.get("phase_b", {}).get("pages", 18)))


if __name__ == "__main__":
    main()