#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Step 2: probe the single large PDF to decide the vertical content band.

The band is the y-range (in SVG user units) that each A3 page should show.
Two rules that matter in practice:

1. A header band at the very top (full-width filled rect, often a dark gradient)
   is usually NOT worth repeating on every page: it eats 15-25% of each sheet.
   Slice below it and draw your own header text instead.
2. Full-width horizontal rules / lane frame rects tell you where the real content
   starts and ends. Use the widest, tallest frame rect for the band.

Usage:
  python probe_layout.py --pdf <big.pdf> [--unit-h 849] [--json <out.json>]
"""
import argparse
import json
import os
import sys

try:
    import pymupdf
except ImportError:
    import fitz as pymupdf

# D-01: make sibling imports work regardless of the launching cwd.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--unit-h", type=float, default=None, help="SVG height in user units")
    ap.add_argument("--unit-w", type=float, default=None, help="SVG width in user units")
    ap.add_argument("--config", default=None)
    ap.add_argument("--top-pad", type=float, default=0.0)
    ap.add_argument("--bottom-pad", type=float, default=6.0)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()

    doc = pymupdf.open(a.pdf)
    page = doc[0]
    W, H = page.rect.width, page.rect.height
    unit_h = a.unit_h or H
    unit_w = a.unit_w or W
    ky = unit_h / H  # pt -> user units

    def u(v):
        return round(v * ky, 1)

    print("page: %.2f x %.2f pt = %.1f x %.1f mm" % (W, H, W / 72 * 25.4, H / 72 * 25.4))
    print("unit map: 1 unit = %.5f pt" % (H / unit_h))

    wide = []
    for d in page.get_drawings():
        r = d["rect"]
        # a full-page background rect spans nearly the whole height: not a band edge
        if r.height * ky > 0.85 * unit_h:
            continue
        if r.width > 0.40 * W and r.height > 0.5:
            wide.append({
                "y0": u(r.y0), "y1": u(r.y1), "h": round((r.y1 - r.y0) * ky, 1),
                "fill": d.get("fill"), "type": d.get("type"),
            })
    wide.sort(key=lambda x: x["y0"])

    print("\n-- full-width elements (candidate band edges) --")
    for w in wide[:40]:
        col = "filled" if w["fill"] else "stroke"
        print("  y %8.1f .. %8.1f  h=%7.1f  %s" % (w["y0"], w["y1"], w["h"], col))

    tb = [b[:4] for b in page.get_text("blocks")]
    text_y = (u(min(b[1] for b in tb)), u(max(b[3] for b in tb))) if tb else (0, 0)
    print("\ntext bbox y: %.1f .. %.1f  (%d blocks)" % (text_y[0], text_y[1], len(tb)))
    print("-- top text blocks (watch for the header band) --")
    for b in sorted(page.get_text("blocks"), key=lambda x: x[1])[:10]:
        txt = " ".join(b[4].split())[:34]
        print("  y %7.1f .. %7.1f  %s" % (u(b[1]), u(b[3]), txt))

    # ink row profile, one sample every 4 units
    step = max(1, int(4 / ky))
    profile = []
    for y in range(0, int(H), step):
        pix = page.get_pixmap(clip=pymupdf.Rect(0, y, W, y + step), dpi=20)
        samples = pix.samples
        n = len(samples)
        nonwhite = sum(1 for i in range(0, n, 3) if samples[i] < 245)
        ratio = nonwhite / max(1, (n // 3))
        profile.append((u(y), round(ratio, 3)))
    rows = [p for p in profile if p[1] > 0.02]
    if rows:
        print("ink rows y: %.1f .. %.1f" % (rows[0][0], rows[-1][0]))
    print("\n-- ink profile (unit y : coverage) --")
    for y, r in profile:
        if r > 0.005:
            bar = "#" * int(r * 40)
            print("  %8.1f  %.3f %s" % (y, r, bar))

    frames = [w for w in wide if w["h"] > 40]
    suggest = {}

    # --- band selection (D-03) -------------------------------------------------
    # The old rule took "the tallest full-width frame", which happily picked the
    # 54-unit title banner at the very top and produced a band of 14..68 (8% of the
    # sheet). The band must instead span the artwork area: below the header bar and
    # above the footer bar, verified against the text/drawing extent.
    full_w = [w for w in wide if w["h"] > 2]

    def is_bar(w):
        return w["h"] <= 0.16 * unit_h and w["h"] >= 6

    head_bar = None
    heads = [w for w in full_w if w["y0"] < 0.22 * unit_h and w["fill"] and is_bar(w)]
    if heads:
        head_bar = max(heads, key=lambda x: x["h"])
    foot_bar = None
    feet = [w for w in full_w if w["y0"] > 0.60 * unit_h and is_bar(w)]
    if feet:
        foot_bar = min(feet, key=lambda x: x["y0"])

    # artwork extent from every drawing/text element that is not a full-page plate
    ys0, ys1 = [], []
    for d in page.get_drawings():
        r = d["rect"]
        if r.height * ky > 0.85 * unit_h or (r.width * r.height) < 4:
            continue
        ys0.append(u(r.y0))
        ys1.append(u(r.y1))
    for b in page.get_text("blocks"):
        ys0.append(u(b[1]))
        ys1.append(u(b[3]))

    top_floor = head_bar["y1"] if head_bar else 0.0
    bottom_ceil = foot_bar["y0"] if foot_bar else unit_h
    inner0 = [y for y in ys0 if y >= top_floor - 1.5]
    inner1 = [y for y in ys1 if y <= bottom_ceil + 1.5]
    cand_top = min(inner0) if inner0 else top_floor
    cand_bottom = max(inner1) if inner1 else bottom_ceil
    if head_bar:
        cand_top = top_floor
    cand_top = max(0.0, round(cand_top, 1))
    cand_bottom = min(unit_h, round(cand_bottom, 1))

    if cand_bottom - cand_top < 0.30 * unit_h:
        # fall back to the ink profile, still ignoring the header/footer bars
        ink = [y for y, r in rows if top_floor - 1.5 <= y <= bottom_ceil + 1.5 and r > 0.01]
        if ink and (max(ink) - min(ink)) > (cand_bottom - cand_top):
            cand_top, cand_bottom = max(0.0, min(ink)), min(unit_h, max(ink))
        if cand_bottom - cand_top < 0.30 * unit_h:
            cand_top, cand_bottom = top_floor, (foot_bar["y0"] if foot_bar else unit_h)
            print("[warn] content extent looks too thin; using header/footer bounds", file=sys.stderr)

    suggest = {"band_top": cand_top, "band_bottom": cand_bottom}
    print("\n[suggest] band = %.1f .. %.1f  (artwork extent, h=%.1f = %.1f%% of unit height)"
          % (cand_top, cand_bottom, cand_bottom - cand_top,
             100.0 * (cand_bottom - cand_top) / unit_h))
    if head_bar:
        print("[suggest] top header bar %s..%s is excluded: slicing below it avoids repeating it"
              " on every page." % (head_bar["y0"], head_bar["y1"]))
    if foot_bar:
        print("[suggest] footer bar starts at %s and is excluded from the band." % foot_bar["y0"])
    if tb and u(max(b[3] for b in tb)) < 0.2 * unit_h:
        print("[hint] all text sits above y=%.0f; check whether a filled title band"
              " ends there and set --band-top just below it." % (0.2 * unit_h))

    out = {
        "pdf": a.pdf, "page_w_pt": W, "page_h_pt": H,
        "unit_w": unit_w, "unit_h": unit_h,
        "text_y": text_y, "wide_elements": wide[:80],
        "ink_rows": [list(p) for p in rows], "suggest": suggest,
    }
    if suggest:
        suggest["band_top_padded"] = round(suggest["band_top"] - a.top_pad, 1)
        suggest["band_bottom_padded"] = round(suggest["band_bottom"] + a.bottom_pad, 1)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        print("\nwrote", a.json)


if __name__ == "__main__":
    main()
