#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Step 1: render an ultra-wide wall-print HTML into ONE large vector PDF.

Chrome/Edge headless honours CSS @page size, so a 17300x849 unit SVG declared as
4498mm x 221mm produces a single-page vector PDF that pymupdf can slice later.

Usage:
  python render_html_pdf.py --html <in.html> --out <big.pdf> [--json <meta.json>]
                            [--browser <chrome.exe>] [--scale 1]

Prints / writes a JSON meta block:
  {pdf, page_w_pt, page_h_pt, unit_w, unit_h, sx, sy, page_size_css}
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

# D-01: sibling imports must work from any cwd.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

PX_TO_MM = 25.4 / 96.0
CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/microsoft-edge",
]


BROWSER_ENV_VARS = ("PLAN_DAG_BROWSER", "CHROME_PATH", "BROWSER_PATH")


def find_browser(explicit=None):
    """Resolve a Chromium-based browser: explicit arg > env var > known paths."""
    explicit = explicit or next((os.environ.get(k) for k in BROWSER_ENV_VARS if os.environ.get(k)), None)
    if explicit:
        if os.path.exists(explicit):
            return explicit
        raise SystemExit(
            f"browser not found: {explicit}; pass a valid --browser <path> "
            f"or set PLAN_DAG_BROWSER/CHROME_PATH")
    for c in CANDIDATES:
        if os.path.exists(c):
            return c
    raise SystemExit(
        "no Chrome/Edge found. Searched: %s. Install Google Chrome "
        "(https://www.google.com/chrome/) or Microsoft Edge, then rerun; or set "
        "PLAN_DAG_BROWSER / CHROME_PATH to the executable, or pass --browser <path>."
        % "; ".join(CANDIDATES))


def parse_html(path):
    raw = open(path, "r", encoding="utf-8", errors="ignore").read()
    info = {}
    m = re.search(r"<svg[^>]*>", raw, re.I)
    if m:
        tag = m.group(0)
        vb = re.search(r'viewBox\s*=\s*"([^"]+)"', tag)
        if vb:
            parts = [float(x) for x in re.split(r"[,\s]+", vb.group(1).strip())]
            if len(parts) == 4:
                info["unit_w"], info["unit_h"] = parts[2], parts[3]
        if "unit_w" not in info:
            w = re.search(r'\bwidth\s*=\s*"([\d.]+)', tag)
            h = re.search(r'\bheight\s*=\s*"([\d.]+)', tag)
            if w and h:
                info["unit_w"], info["unit_h"] = float(w.group(1)), float(h.group(1))
    page = re.search(r"@page\s*\{([^}]*)\}", raw, re.I)
    if page:
        pm = re.search(r"size\s*:\s*([^;}]+)", page.group(1), re.I)
        if pm:
            info["page_size_css"] = pm.group(1).strip()
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=None)
    ap.add_argument("--html", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--json", default=None)
    ap.add_argument("--browser", default=None)
    ap.add_argument("--scale", default="1")
    ap.add_argument("--timeout", type=int, default=180)
    a = ap.parse_args()

    from _config_util import load_config
    cfg = load_config(a.config)
    html_in = a.html or cfg.get("wall_print_html_path")
    if not html_in:
        raise SystemExit("--html or config.wall_print_html_path required")
    html = os.path.abspath(html_in)
    out = os.path.abspath(a.out)
    if not os.path.exists(html):
        raise SystemExit("html not found: %s" % html)

    info = parse_html(html)
    browser = find_browser(a.browser)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)

    profile = tempfile.mkdtemp(prefix="wallprint_")
    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--no-pdf-header-footer",
        "--run-all-compositor-stages-before-draw",
        "--virtual-time-budget=8000",
        "--user-data-dir=" + profile,
        "--print-to-pdf-no-header",
        "--print-to-pdf=" + out,
        "file:///" + html.replace("\\", "/").lstrip("/"),
    ]
    print("[render]", " ".join(cmd[:1] + cmd[1:6]))
    subprocess.run(cmd, timeout=a.timeout, check=False)

    if not os.path.exists(out) or os.path.getsize(out) == 0:
        raise SystemExit("render failed, no pdf written")

    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf
    doc = pymupdf.open(out)
    if doc.page_count != 1:
        print("[warn] expected 1 page, got %d. Set an explicit @page size." % doc.page_count,
              file=sys.stderr)
    page = doc[0]
    meta = {
        "pdf": out,
        "page_w_pt": round(page.rect.width, 3),
        "page_h_pt": round(page.rect.height, 3),
        "page_w_mm": round(page.rect.width / 72.0 * 25.4, 2),
        "page_h_mm": round(page.rect.height / 72.0 * 25.4, 2),
        "unit_w": info.get("unit_w"),
        "unit_h": info.get("unit_h"),
        "page_size_css": info.get("page_size_css"),
        "bytes": os.path.getsize(out),
    }
    if meta["unit_w"] and meta["unit_h"]:
        meta["sx"] = round(page.rect.width / meta["unit_w"], 6)
        meta["sy"] = round(page.rect.height / meta["unit_h"], 6)
        if abs(meta["sx"] - meta["sy"]) > 0.002 * meta["sx"]:
            print("[warn] sx/sy differ (%.6f vs %.6f): SVG aspect ratio does not match @page size."
                  % (meta["sx"], meta["sy"]), file=sys.stderr)
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
