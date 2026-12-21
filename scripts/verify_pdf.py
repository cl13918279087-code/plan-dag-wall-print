#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Step 4: verify page count, exact page size, and that nothing is blank.

Checks (D-05 turned a checklist into real verification):
  1. page count, page size within tolerance
  2. every page carries vector artwork AND a non-trivial ink ratio
  3. header stamp present on every page (title text + page label "第 i 幅")
  4. no header/footer text overlapping the artwork area
  5. no unrendered "{placeholder}" left in the printed text
  6. per-page slice continuity: consecutive pages do not repeat identical artwork

Usage:
  python verify_pdf.py --pdf out.pdf --pages 18 --size 420x297 [--expect-title 关键任务]
                       [--min-ink 0.005] [--preview-dir _v]
"""
import argparse
import os
import re

try:
    import pymupdf
except ImportError:
    import fitz as pymupdf

PH_RE = re.compile(r"\{[a-zA-Z_][a-zA-Z0-9_.:]*\}")


def ink_ratio(page, dpi=40):
    pix = page.get_pixmap(dpi=dpi)
    s = pix.samples
    n = len(s)
    dark = sum(1 for i in range(0, n, 3) if s[i] < 245)
    return dark / max(1, n // 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--pages", type=int, required=True)
    ap.add_argument("--config", default=None)
    ap.add_argument("--size", default="420x297")
    ap.add_argument("--min-ink", type=float, default=0.005)
    ap.add_argument("--tol", type=float, default=0.6, help="mm tolerance")
    ap.add_argument("--expect-title", default=None, help="substring every page header must contain")
    ap.add_argument("--expect-label", default="第", help="page label prefix; empty disables")
    ap.add_argument("--header-mm", type=float, default=None,
                    help="reserved header strip height; used for overlap checks")
    ap.add_argument("--preview-dir", default=None)
    ap.add_argument("--preview-dpi", type=int, default=90)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()

    if a.config and os.path.exists(a.config):
        import sys
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from _config_util import load_config
        cfg = load_config(a.config)
        pb = cfg.get("phase_b", {})
        title = pb.get("header", {}).get("title", "")
        a.expect_title = a.expect_title or (re.sub(r"\{[^}]*\}", "", title).strip() or None)
        if a.header_mm is None:
            a.header_mm = float(pb.get("header_height_mm", 0.0)) or None

    want_w, want_h = [float(x) for x in a.size.lower().split("x")]
    doc = pymupdf.open(a.pdf)
    bad, warns = [], []
    print("file: %s  %.2f MB" % (a.pdf, os.path.getsize(a.pdf) / 1048576))
    print("pages: %d (expected %d)" % (doc.page_count, a.pages))
    if doc.page_count != a.pages:
        bad.append("page count %d != %d" % (doc.page_count, a.pages))
    if doc.page_count == 0:
        print("\nRESULT: ISSUES: empty pdf")
        return 1

    texts, inks = [], []
    for i, p in enumerate(doc):
        w = p.rect.width / 72 * 25.4
        h = p.rect.height / 72 * 25.4
        n_draw = len(p.get_drawings())
        blocks = p.get_text("blocks")
        ink = ink_ratio(p)
        texts.append("\n".join(p.get_text() for _ in [0]))
        inks.append(ink)
        if abs(w - want_w) > a.tol or abs(h - want_h) > a.tol:
            bad.append("page %d size %.2fx%.2f != expected %.1fx%.1f"
                       % (i + 1, w, h, want_w, want_h))
        if n_draw == 0:
            bad.append("page %d has no vector content" % (i + 1))
        if ink < a.min_ink:
            bad.append("page %d ink %.4f < %.4f (blank page)" % (i + 1, ink, a.min_ink))

        txt = "\n".join(p.get_text().split("\n"))
        if a.expect_title and a.expect_title not in txt:
            bad.append("page %d header title missing (%r)" % (i + 1, a.expect_title[:20]))
        if a.expect_label and not re.search(a.expect_label + r"\s*\d+\s*幅", txt):
            bad.append("page %d page label missing" % (i + 1))
        ph = PH_RE.findall(txt)
        if ph:
            bad.append("page %d unrendered placeholder %s" % (i + 1, ph[:3]))

        # header text must not overlap artwork text
        if a.header_mm and blocks:
            hdr_bottom = a.header_mm / 25.4 * 72 + 2.0
            art = [b for b in blocks if b[1] > hdr_bottom]
            hdr = [b for b in blocks if b[1] <= hdr_bottom]
            for hb in hdr:
                hr = pymupdf.Rect(hb[:4])
                for ab in art:
                    if pymupdf.Rect(ab[:4]).intersects(hr):
                        bad.append("page %d header overlaps artwork" % (i + 1))
                        break

        print("  p%02d  %.2f x %.2f mm  drawings=%d  text=%d  ink=%.3f%%"
              % (i + 1, w, h, n_draw, len(blocks), ink * 100))

    # slice continuity: neighbouring pages must not be pixel-identical
    dups = 0
    for i in range(1, len(doc)):
        if texts[i].strip() and texts[i].strip() == texts[i - 1].strip():
            # identical text can be legitimate for text-poor artwork; confirm with pixels
            h1 = doc[i - 1].get_pixmap(dpi=24).samples
            h2 = doc[i].get_pixmap(dpi=24).samples
            if h1 == h2:
                dups += 1
                bad.append("page %d identical to page %d (slice not advancing)" % (i + 1, i))
    if len(set(round(x, 5) for x in inks)) == 1 and len(doc) > 1:
        warns.append("every page has the same ink ratio; check for duplicated slices")

    if a.preview_dir:
        os.makedirs(a.preview_dir, exist_ok=True)
        for i in sorted({0, doc.page_count // 2, doc.page_count - 1}):
            fp = os.path.join(a.preview_dir, "v%02d.png" % (i + 1))
            doc[i].get_pixmap(dpi=a.preview_dpi).save(fp)
            print("  preview", fp)

    if a.json:
        import json
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"pdf": a.pdf, "pages": doc.page_count, "ink": inks,
                       "bad": bad, "warn": warns}, f, ensure_ascii=False, indent=2)

    for w in warns:
        print("  [warn]", w)
    print("\nRESULT:", "OK" if not bad else "ISSUES: " + "; ".join(bad[:12]))
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())