#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""End-to-end orchestrator for plan-dag-wall-print (Phase A + Phase B + Phase C)."""
import argparse
import datetime
import json
import math
import os
import platform
import re
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


import hashlib

def compute_file_sha256(path: str | None) -> str | None:
    if not path or not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run_doctor(cfg: dict) -> int:
    from _config_util import MIN_PYTHON, resolve_cjk_fonts, validate_config
    errors, warnings = validate_config(cfg)
    reg, bold = resolve_cjk_fonts(
        cfg.get("phase_b", {}).get("font"),
        cfg.get("phase_b", {}).get("font_bold"),
    )
    browser = None
    browser_error = None
    try:
        from render_html_pdf import find_browser
        browser = find_browser()
    except SystemExit as exc:
        browser_error = str(exc)

    deps = {}
    for mod in ("pymupdf", "reportlab", "openpyxl"):
        try:
            __import__(mod)
            deps[mod] = True
        except ImportError:
            deps[mod] = False

    suggestions = []
    py_ok = sys.version_info >= MIN_PYTHON
    if not py_ok:
        need = ".".join(str(x) for x in MIN_PYTHON)
        suggestions.append(
            f"Python {need}+ required; current is {sys.version.split()[0]}. "
            f"Install a newer Python (Windows: winget install Python.Python.3.12).")
    missing_deps = [m for m, ok in deps.items() if not ok]
    if missing_deps:
        suggestions.append(
            "Missing dependency: %s. Install with: pip install %s"
            % (", ".join(missing_deps), " ".join(missing_deps)))
        suggestions.append("缺少依赖 %s，请执行：pip install %s" % (", ".join(missing_deps), " ".join(missing_deps)))
    if not browser:
        suggestions.append(
            "No Chrome/Edge found. Install Google Chrome or Microsoft Edge, or set "
            "PLAN_DAG_BROWSER / CHROME_PATH to the executable, or pass --browser <path>.")
        suggestions.append("未找到 Chrome/Edge，请安装 Google Chrome 或 Microsoft Edge（也可用 --browser 指定路径）。")
    if not reg:
        suggestions.append(
            "No CJK font found. Install Microsoft YaHei (Windows), PingFang SC (macOS), "
            "or Noto Sans CJK (Linux: sudo apt install fonts-noto-cjk).")
        suggestions.append("未找到中文字体，请安装微软雅黑 / 苹方 / Noto Sans CJK。")

    report = {
        "version": "1.2.4",
        "python": "%d.%d.%d" % sys.version_info[:3],
        "python_ok": py_ok,
        "browser": browser,
        "browser_error": browser_error,
        "cjk_font_regular": reg,
        "cjk_font_bold": bold,
        "dependencies": deps,
        "missing_dependencies": missing_deps,
        "config_errors": errors,
        "config_warnings": warnings,
        "suggestions": suggestions,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    for s in suggestions:
        print("[doctor] action: " + s, file=sys.stderr)
    if errors:
        return 2
    if not py_ok or missing_deps or not reg or not browser:
        return 1
    return 0


def safe_print(text, file=None):
    """Print text even when the console encoding (e.g. GBK) cannot represent it."""
    stream = file if file is not None else sys.stdout
    try:
        print(text, file=stream)
    except UnicodeEncodeError:
        enc = getattr(stream, "encoding", None) or "utf-8"
        print(text.encode(enc, "replace").decode(enc, "replace"), file=stream)


def run_cmd(cmd, capture=False, check=True):
    print("[run]", " ".join(cmd))
    try:
        if capture:
            res = subprocess.run(cmd, check=check, capture_output=True, text=True,
                                 encoding="utf-8", errors="replace")
            if res.stderr:
                for line in res.stderr.strip().splitlines():
                    safe_print("[stderr] %s" % line, sys.stderr)
            return res
        subprocess.run(cmd, check=check)
        return None
    except subprocess.CalledProcessError as exc:
        for stream, tag in ((getattr(exc, "stdout", None), "stdout"),
                            (getattr(exc, "stderr", None), "stderr")):
            if stream:
                for line in str(stream).strip().splitlines()[-12:]:
                    safe_print("[%s] %s" % (tag, line), sys.stderr)
        print("[error] stage failed (rc=%d): %s"
              % (exc.returncode, os.path.basename(cmd[1] if len(cmd) > 1 else cmd[0])),
              file=sys.stderr)
        raise SystemExit(exc.returncode or 1)
    except FileNotFoundError as exc:
        print("[error] cannot execute stage: %s" % (exc,), file=sys.stderr)
        raise SystemExit(2)


def file_meta(path):
    """Path + size + sha256 for one artifact (None when the file is absent)."""
    if not path or not os.path.exists(path):
        return None
    return {"path": os.path.abspath(path), "bytes": os.path.getsize(path),
            "sha256": compute_file_sha256(path)}


def collect_env(cfg):
    """Runtime fingerprint so a manifest can explain how the PDF was produced."""
    env = {
        "python": "%d.%d.%d" % sys.version_info[:3],
        "platform": platform.platform(),
        "machine": platform.machine(),
    }
    for mod in ("pymupdf", "reportlab", "openpyxl"):
        try:
            m = __import__(mod)
            env[mod] = getattr(m, "__version__", None) or getattr(m, "Version", None) or "installed"
        except ImportError:
            env[mod] = None
    if mod_is_present("render_html_pdf"):
        try:
            from render_html_pdf import find_browser
            env["browser"] = find_browser()
        except SystemExit as exc:
            env["browser"] = None
            env["browser_error"] = str(exc)[:160]
    return env


def mod_is_present(name):
    return name in sys.modules or os.path.exists(os.path.join(_HERE, name + ".py"))


def config_fingerprint(cfg):
    blob = json.dumps(cfg, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


# 每次运行都会重写的中间产物：它们不是交付物，不能作为“被篡改”的判定依据，
# 否则上一阶段在 verify 之后失败时，重跑会被自己的日志文件锁住。
VOLATILE_ARTIFACTS = {"verify_json", "probe_json", "meta_json"}


def guard_manifest(manifest_path):
    """Refuse to run a stage when a registered artifact was tampered with or deleted."""
    if not os.path.exists(manifest_path):
        print("[warn] manifest missing: %s (continuing without artifact check)" % manifest_path,
              file=sys.stderr)
        return
    try:
        mf = json.load(open(manifest_path, encoding="utf-8-sig"))
    except Exception as exc:  # noqa: BLE001
        print("[warn] manifest unreadable: %r (continuing without artifact check)" % (exc,),
              file=sys.stderr)
        return
    problems = []
    for name, rec in sorted((mf.get("artifacts_sha256") or {}).items()):
        if name in VOLATILE_ARTIFACTS:
            continue
        p = rec.get("path")
        if not p or not os.path.exists(p):
            problems.append("missing artifact: %s" % name)
        elif rec.get("sha256") and compute_file_sha256(p) != rec["sha256"]:
            problems.append("sha256 mismatch: %s" % name)
    if problems:
        raise SystemExit("[manifest] artifact check failed: " + "; ".join(problems))


def verify_manifest(manifest_path, out_dir):
    """Check every registered artifact: exists, size, sha256, and no extras in out_dir."""
    if not os.path.exists(manifest_path):
        print("[verify-manifest] not found: %s" % manifest_path, file=sys.stderr)
        return 2
    mf = json.load(open(manifest_path, encoding="utf-8-sig"))
    problems = []
    meta = mf.get("artifacts_sha256") or {}
    if not meta:
        problems.append("manifest has no artifacts_sha256 section")
    for name, rec in sorted(meta.items()):
        if name in VOLATILE_ARTIFACTS:
            continue
        p = rec.get("path")
        if not p or not os.path.exists(p):
            problems.append("missing artifact: %s" % name)
            continue
        if rec.get("bytes") is not None and os.path.getsize(p) != rec["bytes"]:
            problems.append("size changed: %s (%d != %d)"
                            % (name, os.path.getsize(p), rec["bytes"]))
        if rec.get("sha256") and compute_file_sha256(p) != rec["sha256"]:
            problems.append("sha256 mismatch: %s" % name)
    if out_dir and os.path.isdir(out_dir) and meta:
        want = {os.path.basename(r.get("path") or "") for r in meta.values()}
        have = {fn for _root, _d, files in os.walk(out_dir) for fn in files}
        for extra in sorted(have - want):
            if extra.lower().endswith((".png", ".jpg", ".jpeg")):
                continue  # preview images live in out_dir/_preview by design
            problems.append("unexpected file in out dir: %s" % extra)
    print("[verify-manifest] %d artifacts, %d problem(s)" % (len(meta), len(problems)))
    for p in problems:
        print("  - " + p)
    print("RESULT:", "OK" if not problems else "ISSUES: " + "; ".join(problems[:10]))
    return 0 if not problems else 1


def cross_page_edge_stats(wall_html, cut_units):
    """Count dependency edges whose two ends land on different printed pages.

    A sliced wall chart keeps every edge on the composite sheet, so a high
    cross-page ratio only means the cut lines fall mid-edge (unavoidable and
    harmless). A re-laid-out deck, however, drops those edges entirely; the count
    is reported so the two cases can be told apart during acceptance.
    """
    if not wall_html or not cut_units or not os.path.exists(wall_html):
        return None
    try:
        html = open(wall_html, encoding="utf-8").read()
        head = html.index("const DATA = ") + len("const DATA = ")
        tail = html.index("\nlet scale", head)
        data = json.loads(html[head:tail].rstrip().rstrip(";"))
    except Exception:
        return None
    pos = {t.get("uid"): float(t.get("x", 0.0)) for t in data.get("tasks", [])}
    edges = data.get("edges", [])
    if not edges:
        return None

    def page_of(x):
        for i in range(len(cut_units) - 1):
            if cut_units[i] <= x < cut_units[i + 1]:
                return i + 1
        return len(cut_units) - 1

    cross = sum(1 for e in edges
                if e.get("from") in pos and e.get("to") in pos
                and page_of(pos[e["from"]]) != page_of(pos[e["to"]]))
    return {"edges": len(edges), "cross_page": cross,
            "cross_ratio": round(cross / float(len(edges)), 3)}


def make_segments(src_pdf, out_dir, prefix, vtag, widths, overlap_mm=10.0):
    """Slice the whole artwork into device-width segments (one page per segment)."""
    import math
    import pymupdf

    doc = pymupdf.open(src_pdf)
    page = doc[0]
    w_pt, h_pt = page.rect.width, page.rect.height
    mm = 72.0 / 25.4
    w_mm = w_pt / mm
    written = []
    for usable in widths:
        usable = float(usable)
        if usable <= 0:
            continue
        n = max(1, int(math.ceil(w_mm / usable)))
        seg_pt = w_pt / n
        out = pymupdf.open()
        for i in range(n):
            x0 = i * seg_pt
            x1 = w_pt if i == n - 1 else (i + 1) * seg_pt
            width = x1 - x0
            p = out.new_page(width=width, height=h_pt)
            p.show_pdf_page(pymupdf.Rect(0, 0, width, h_pt), doc, 0,
                            clip=pymupdf.Rect(x0, 0, x1, h_pt))
        fp = os.path.join(out_dir, f"{prefix}{vtag}-分段-{usable:g}mm-{n}段.pdf")
        try:
            out.save(fp, deflate=True, garbage=4, clean=True)
        except OSError as exc:
            print("[error] cannot write segment pdf %r: %s" % (fp, exc), file=sys.stderr)
            out.close()
            continue
        out.close()
        print("[phase-c] segments: %s (%d x %.1f mm, overlap %.0f mm)"
              % (fp, n, width / mm, overlap_mm))
        written.append(fp)
    doc.close()
    return written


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

    dev = (pc.get("device_widths_mm") or pc.get("device_widths")
           or (cfg.get("phase_b") or {}).get("device_widths"))
    if dev:
        ov = float((cfg.get("segments") or {}).get("overlap_mm", 10.0))
        make_segments(master, out_dir, prefix, vtag, dev, ov)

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
    spec_dev = (pc.get("device_widths") or (cfg.get("phase_b") or {}).get("device_widths")
                or (cfg.get("segments") or {}).get("device_widths"))
    if spec_dev:
        cmd_s += ["--device-widths", ",".join(str(x) for x in spec_dev)]
    run_cmd(cmd_s)

    # ---- hand-off note (markdown) : printable summary for the print shop ----
    note_path = os.path.join(out_dir, f"{prefix}{vtag}-印制说明.md")
    pb = cfg.get("phase_b", {})
    paper = pb.get("paper", "A3")
    spec_lines = [
        f"# {cfg.get('project', {}).get('name', prefix)} 印制交稿说明",
        "",
        f"- 整幅成品尺寸：{w_mm:g} × {h_mm:g} mm",
        f"- 含出血尺寸：{total_w_mm:g} × {total_h_mm:g} mm（出血 {bleed:g} mm/边）",
        f"- 上墙分幅：{paper} 横向，共 {pages} 页",
        f"- 单页拼接后总宽：{w_mm:g} mm（{pages} 页逐页对齐，重叠 {cfg.get('segments', {}).get('overlap_mm', 0)} mm）",
        "",
        "## 产物清单",
        f"- 整幅印刷稿：`{os.path.basename(master)}`",
        f"- 上墙分页稿：`{prefix}{vtag}-上墙打印稿-{paper}-{pages}页.pdf`",
        f"- 本说明：`{os.path.basename(spec_pdf)}`",
        "",
        "## 拼接与打印",
        "1. 按页码顺序从左到右横向粘贴，相邻页留出重叠带对齐。",
        "2. 先验证总宽与本页尺寸一致后再整体粘贴。",
        "3. 矢量稿建议直接 RIP，勿再栅格化。",
        "",
    ]
    with open(note_path, "w", encoding="utf-8") as f:
        f.write("\n".join(spec_lines))
    print("[phase-c] hand-off note:", note_path)
    print("[phase-c] done:", master, spec_pdf, "pages=%d" % pages)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--stage", default="all",
                    choices=["doctor", "phase-a", "phase-b", "phase-c", "verify-manifest", "all"])
    ap.add_argument("--pages", type=int, default=None)
    ap.add_argument("--auto-pages", action="store_true",
                    help="derive the page count from fit_width_mm and the printable width "
                         "instead of trusting phase_b.pages")
    ap.add_argument("--allow-shrink", action="store_true",
                    help="forward --allow-shrink to split_wall_pdf.py (scaled print)")
    ap.add_argument("--strict", action="store_true",
                    help="treat verify findings as fatal (same as phase_b.strict_verify)")
    ap.add_argument("--paper", default=None)
    ap.add_argument("--browser", default=None)
    args = ap.parse_args()

    from _config_util import load_config, require_python, validate_config
    require_python()
    cfg = load_config(args.config)
    cfg_errors, cfg_warnings = validate_config(cfg)
    for w in cfg_warnings:
        print(f"[warn] config: {w}", file=sys.stderr)
    if cfg_errors and args.stage == "doctor":
        return run_doctor(cfg)
    if cfg_errors:
        raise SystemExit("config validation failed: " + "; ".join(cfg_errors))
    if args.stage == "doctor":
        return run_doctor(cfg)
    scripts_dir = _HERE
    py = sys.executable

    proj = cfg.get("project", {})
    out_cfg = cfg.get("output", {})
    prefix = proj.get("prefix", "project")
    vtag = out_cfg.get("version_tag", "")
    out_dir = out_cfg.get("out_dir", ".")
    work_dir = out_cfg.get("work_dir", "work")
    for _d, _label in ((out_dir, "out_dir"), (work_dir, "work_dir")):
        try:
            os.makedirs(_d, exist_ok=True)
        except OSError as exc:
            print("[error] cannot create %s %r: %s" % (_label, _d, exc), file=sys.stderr)
            print("[error] check the drive exists and is writable "
                  "(network drives must be mapped first)", file=sys.stderr)
            raise SystemExit(2)

    wall_html = os.path.join(out_dir, f"{prefix}{vtag}-wall_print.html")
    big_pdf = os.path.join(work_dir, f"{prefix}{vtag}-big.pdf")
    meta_json = os.path.join(work_dir, f"{prefix}{vtag}-meta.json")
    probe_json = os.path.join(work_dir, f"{prefix}{vtag}-probe.json")

    manifest_path = os.path.join(work_dir, out_cfg.get("manifest_file", "manifest.json"))
    dag_html = os.path.join(out_dir, f"{prefix}{vtag}-dag.html")

    if args.stage == "verify-manifest":
        return verify_manifest(manifest_path, out_dir)

    layout_stats = {}
    if args.stage in ("phase-a", "all"):
        r = run_cmd([py, os.path.join(scripts_dir, "build_dag_html.py"), "--config", args.config],
                    capture=True)
        if r and (r.stdout or "").strip():
            safe_print(r.stdout.strip())
            try:
                layout_stats = json.loads(r.stdout)
            except Exception:
                layout_stats = {}

    if args.stage in ("phase-b", "all"):
        if not os.path.exists(wall_html):
            raise SystemExit(f"wall print html not found: {wall_html} (run phase-a first)")
        guard_manifest(manifest_path)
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
        dev_widths = pb.get("device_widths")
        if dev_widths:
            pages = len(dev_widths)
        else:
            want_auto = args.auto_pages or bool(pb.get("auto_pages"))
            if want_auto:
                paper_w = {"A4": 297.0, "A3": 420.0, "A2": 594.0, "A1": 841.0}.get(
                    paper.upper(), 420.0)
                # portrait: 纸张短边才是可打印宽度，需按 orientation 取短边
                if str(pb.get("orientation", "landscape")).lower() == "portrait":
                    paper_w = {"A4": 210.0, "A3": 297.0, "A2": 420.0, "A1": 594.0}.get(
                        paper.upper(), 297.0)
                avail_mm = paper_w - 2.0 * float(pb.get("side_mm", 4.0))
                fit_for_pages = float(pb.get("fit_width_mm") or meta.get("page_w_mm") or 0.0)
                if avail_mm > 0 and fit_for_pages > 0:
                    need = int(math.ceil(fit_for_pages / avail_mm))
                    if need != pages:
                        print("[info] auto pages %d -> %d (product %.1fmm / printable %.1fmm)"
                              % (pages, need, fit_for_pages, avail_mm), file=sys.stderr)
                        pages = need
        out_pdf = os.path.join(out_dir, f"{prefix}{vtag}-上墙打印稿-{paper}-{pages}页.pdf")

        cmd_s = [
            py, os.path.join(scripts_dir, "split_wall_pdf.py"),
            "--config", args.config, "--src", big_pdf, "--out", out_pdf,
            "--pages", str(pages), "--paper", paper,
            "--unit-w", str(unit_w), "--unit-h", str(unit_h),
            "--auto-band-json", probe_json,
        ]
        fit_w = pb.get("fit_width_mm") or meta.get("page_w_mm")
        if fit_w:
            cmd_s += ["--fit-width-mm", str(fit_w)]
        if dev_widths:
            cmd_s += ["--device-widths", ",".join(str(x) for x in dev_widths)]
        if args.allow_shrink or pb.get("allow_shrink"):
            cmd_s += ["--allow-shrink"]
        edges_n = layout_stats.get("edges") if isinstance(layout_stats, dict) else None
        if edges_n:
            cmd_s += ["--edge-count", str(edges_n)]
        split_rep_path = os.path.join(work_dir, "split_report.json")
        cmd_s += ["--report-json", split_rep_path]
        rs = run_cmd(cmd_s, capture=True)
        split_rep = {}
        if rs and rs.stdout:
            safe_print(rs.stdout.strip())
        if os.path.exists(split_rep_path):
            try:
                split_rep = json.load(open(split_rep_path, encoding="utf-8"))
            except Exception:
                split_rep = {}

        size_map = {"A4": "297x210", "A3": "420x297", "A2": "594x420", "A1": "841x594"}
        sz = pb.get("paper_size") or size_map.get(paper.upper(), "420x297")
        if str(pb.get("orientation", "landscape")).lower() == "portrait" and "x" in sz:
            _w, _h = sz.split("x", 1)
            sz = "%sx%s" % (_h, _w)  # portrait: expect short side first
        hdr_mm = pb.get("header_height_mm")
        cmd_v = [
            py, os.path.join(scripts_dir, "verify_pdf.py"),
            "--pdf", out_pdf, "--pages", str(pages), "--size", sz,
            "--json", os.path.join(work_dir, "verify.json"),
        ]
        if hdr_mm:
            cmd_v += ["--header-mm", str(hdr_mm)]
        guard = pb.get("artifact_guard") or {}
        if guard.get("enabled", True):
            cmd_v += ["--expect-drawings-stable", str(float(guard.get("drawings_spread", 0.05))),
                      "--min-font-pt", str(float(guard.get("min_font_pt", 6.0))),
                      "--forbid-ellipsis"]
            if fit_w:
                cmd_v += ["--expect-product-width", str(float(fit_w))]
        rv = run_cmd(cmd_v, capture=True, check=False)
        if rv and rv.stdout:
            safe_print(rv.stdout.strip())
        verify_rc = rv.returncode if rv else 0
        strict = bool(args.strict or pb.get("strict_verify") or guard.get("strict"))
        if verify_rc != 0:
            msg = ("verify reported issues (rc=%d); see %s"
                   % (verify_rc, os.path.join(work_dir, "verify.json")))
            if strict:
                raise SystemExit("[error] " + msg + " | phase_b.strict_verify is on")
            print("[warn] " + msg, file=sys.stderr)

        cross = cross_page_edge_stats(dag_html, split_rep.get("cut_units"))
        if cross:
            print("[info] edges %d, cross-page %d (%.1f%%) - a sliced sheet keeps all of them;"
                  " a re-laid-out deck would silently drop this share"
                  % (cross["edges"], cross["cross_page"], cross["cross_ratio"] * 100),
                  file=sys.stderr)
            try:
                json.dump(cross, open(os.path.join(work_dir, "edge_coverage.json"), "w",
                                      encoding="utf-8"), ensure_ascii=False, indent=1)
            except OSError:
                pass
            if cross["cross_ratio"] > 0.05 and guard.get("max_cross_page_ratio"):
                raise SystemExit("[error] %.1f%% of edges are cut by page boundaries (limit %.0f%%)"
                                 % (cross["cross_ratio"] * 100,
                                    float(guard["max_cross_page_ratio"]) * 100))

    if args.stage in ("phase-c", "all"):
        run_phase_c(cfg, scripts_dir, py, prefix, vtag, out_dir, work_dir, big_pdf,
                    args.pages or int(cfg.get("phase_b", {}).get("pages", 18)))

    # ---- manifest: full traceability record ----
    paper_name = args.paper or cfg.get("phase_b", {}).get("paper", "A3")
    split_pages = args.pages or int(cfg.get("phase_b", {}).get("pages", 18))
    _dev = (cfg.get("phase_b") or {}).get("device_widths")
    if _dev:
        split_pages = len(_dev)
    bleed = float((cfg.get("print") or {}).get("bleed_mm", 3.0))
    split_pdf = os.path.join(out_dir, f"{prefix}{vtag}-上墙打印稿-{paper_name}-{split_pages}页.pdf")
    master_glob = [f for f in os.listdir(out_dir) if f.endswith(".pdf") and "整幅印刷稿" in f] \
        if os.path.isdir(out_dir) else []
    spec_pdf = os.path.join(out_dir, f"{prefix}{vtag}-印制交稿说明.pdf")
    note_md = os.path.join(out_dir, f"{prefix}{vtag}-印制说明.md")
    master_pdf = os.path.join(out_dir, master_glob[0]) if master_glob else None

    artifact_paths = {
        "wall_print_html": wall_html,
        "dag_html": dag_html,
        "big_pdf": big_pdf,
        "meta_json": meta_json,
        "probe_json": probe_json,
        "wall_pdf": split_pdf,
        "print_master_pdf": master_pdf,
        "print_spec_pdf": spec_pdf,
        "print_note_md": note_md,
        "verify_json": os.path.join(work_dir, "verify.json"),
    }
    artifacts, artifacts_sha = {}, {}
    for name, p in artifact_paths.items():
        m = file_meta(p)
        artifacts[name] = m["path"] if m else None
        if m:
            artifacts_sha[name] = m

    if not layout_stats and os.path.exists(dag_html):
        try:
            raw = open(dag_html, encoding="utf-8", errors="ignore").read()
            m = re.search(r"const DATA = (\{.*?\});\n", raw, re.S)
            if m:
                data = json.loads(m.group(1))
                layout_stats = {"tasks": len(data.get("tasks") or []),
                                "edges": len(data.get("edges") or []),
                                "canvas_w": data.get("canvas_w")}
        except Exception:
            layout_stats = layout_stats or {}

    input_sha = compute_file_sha256(cfg.get("input", {}).get("source"))
    config_sha = config_fingerprint(cfg)
    manifest = {
        "version": "1.2.4",
        "stage": args.stage,
        "generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "project": proj,
        "input_source": cfg.get("input", {}).get("source"),
        "input_sha256": input_sha,
        "inputs": {"tasks": input_sha, "config": config_sha,
                   "config_path": os.path.abspath(args.config)},
        "config_sha256": config_sha,
        "config": cfg,
        "environment": collect_env(cfg),
        "task_count": layout_stats.get("tasks"),
        "edge_count": layout_stats.get("edges"),
        "canvas_w": layout_stats.get("canvas_w"),
        "output": {"out_dir": os.path.abspath(out_dir), "work_dir": os.path.abspath(work_dir),
                   "paper": paper_name, "pages": split_pages, "bleed_mm": bleed},
        "artifacts": artifacts,
        "artifacts_sha256": artifacts_sha,
    }
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"[manifest] wrote {manifest_path} ({len(artifacts_sha)} artifacts hashed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())