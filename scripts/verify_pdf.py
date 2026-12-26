#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Step 4: verify page count, page size, ink, header stamp, fonts and overflow.

Checks:
  1. page count, page size within tolerance
  2. every page carries vector artwork AND a non-trivial ink ratio
  3. header keywords present (one or more, comma separated or repeated)
  4. page label "第 i 幅" when --expect-label is given
  5. no unrendered "{placeholder}" left in the printed text
  6. text blocks must stay inside the page box (overflow report)
  7. font embedding status (non-embedded fonts are reported)
  8. per-page slice continuity: neighbouring pages must not be identical
  9. --out-dir: expected file list / missing / unexpected files

Usage:
  python verify_pdf.py <out.pdf> [<title>] [--pages 18] [--size 420x297]
  python verify_pdf.py --pdf out.pdf --pages 18 --expect-title 标题,副标题
  python verify_pdf.py --pdf out.pdf --out-dir out --manifest work/manifest.json
"""
import argparse
import json
import os
import re
import statistics
import sys

try:
    import pymupdf
except ImportError:
    import fitz as pymupdf

PH_RE = re.compile(r"\{[a-zA-Z_][a-zA-Z0-9_.:]*\}")
MM_PER_PT = 25.4 / 72.0


def ink_ratio(page, dpi=40):
    pix = page.get_pixmap(dpi=dpi)
    s = pix.samples
    n = len(s)
    dark = sum(1 for i in range(0, n, 3) if s[i] < 245)
    return dark / max(1, n // 3)


def split_keywords(values):
    out = []
    for v in values or []:
        for part in str(v).replace("，", ",").split(","):
            part = part.strip()
            if part and part not in out:
                out.append(part)
    return out


def font_status(page):
    """Return (embedded_count, missing_names) for one page."""
    try:
        fonts = page.get_fonts(full=True)
    except Exception:
        return 0, []
    embedded, missing = 0, []
    for f in fonts:
        ext = (f[1] or "").lower()
        xref = f[0] or 0
        ftype = f[2] or ""
        name = f[3] or f[4] or "?"
        if ftype == "Type3":
            # Type3 的字形轮廓就存在文件里，永远不需要外部字体文件
            embedded += 1
        elif ext in ("n/a", "", "none") or xref == 0:
            missing.append(name)
        else:
            embedded += 1
    return embedded, missing


def check_out_dir(out_dir, expected, manifest_path, bad):
    """Compare the delivery directory against the expected file list."""
    if not os.path.isdir(out_dir):
        bad.append("out dir not found: %s" % out_dir)
        return []
    names = set()
    for root, _dirs, files in os.walk(out_dir):
        rel_root = os.path.relpath(root, out_dir)
        for fn in files:
            names.add(fn if rel_root == "." else os.path.join(rel_root, fn).replace("\\", "/"))
    want = set()
    for e in expected or []:
        want.add(os.path.basename(e.strip()).replace("\\", "/"))
    if manifest_path and os.path.exists(manifest_path):
        try:
            mf = json.load(open(manifest_path, encoding="utf-8-sig"))
            arts = mf.get("artifacts") or {}
            root_abs = os.path.abspath(out_dir)
            for v in arts.values():
                p = v.get("path") if isinstance(v, dict) else v
                if not p:
                    continue
                # 只有落在 out_dir 内的产物才属于交付目录；work 目录的中间件另由
                # --stage verify-manifest 校验，不应在此报「缺失」
                try:
                    if os.path.commonpath([os.path.abspath(p), root_abs]) != root_abs:
                        continue
                except ValueError:
                    continue
                want.add(os.path.basename(p))
        except Exception as exc:  # noqa: BLE001
            bad.append("manifest unreadable: %r" % (exc,))
    if not want:
        return []
    IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".svg")
    names = {n for n in names if not n.lower().endswith(IMG_EXT)}
    have_base = {os.path.basename(n) for n in names}
    missing = sorted(w for w in want if os.path.basename(w) not in have_base)
    extra = sorted(n for n in names if os.path.basename(n) not in want)
    for m in missing:
        bad.append("missing artifact: %s" % m)
    for e in extra:
        bad.append("unexpected file in out dir: %s" % e)
    print("out dir: %s  expect=%d  found=%d  missing=%d  extra=%d"
          % (out_dir, len(want), len(names), len(missing), len(extra)))
    return missing, extra


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf_pos", nargs="?", default=None, metavar="pdf")
    ap.add_argument("title_pos", nargs="?", default=None, metavar="title")
    ap.add_argument("--pdf", dest="pdf_opt", default=None)
    ap.add_argument("--pages", type=int, default=None)
    ap.add_argument("--config", default=None)
    ap.add_argument("--size", default="420x297")
    ap.add_argument("--min-ink", type=float, default=0.005)
    ap.add_argument("--tol", type=float, default=0.6, help="mm tolerance")
    ap.add_argument("--expect-title", action="append", default=None,
                    help="keyword that must appear; repeatable or comma separated")
    ap.add_argument("--expect-label", default="第", help="page label prefix; empty disables")
    ap.add_argument("--header-mm", type=float, default=None,
                    help="reserved header strip height; used for overlap checks")
    ap.add_argument("--overflow-mm", type=float, default=3.0,
                    help="tolerated text spill outside the page box (mm); slice edges clip artwork")
    ap.add_argument("--out-dir", default=None, help="delivery dir to audit")
    ap.add_argument("--expect-files", action="append", default=None,
                    help="expected file name; repeatable or comma separated")
    ap.add_argument("--manifest", default=None, help="manifest used for artifact list/sha")
    ap.add_argument("--preview-dir", default=None)
    ap.add_argument("--preview-dpi", type=int, default=90)
    # ---- V1.2.4 artifact-form guards (P0/P1) ----
    ap.add_argument("--expect-drawings-stable", type=float, default=None, metavar="TOL",
                    help="fail when the per-page drawing count spread exceeds TOL "
                         "(e.g. 0.05). Multiple re-laid-out pages cannot pass this; one "
                         "sliced artwork always does.")
    ap.add_argument("--min-font-pt", type=float, default=None,
                    help="fail when a page's median body font size is below this value (pt)")
    ap.add_argument("--forbid-ellipsis", action="store_true",
                    help="fail when task text is truncated with an ellipsis (…)")
    ap.add_argument("--expect-product-width", type=float, default=None,
                    help="mm; compared with the product width recorded in the PDF "
                         "metadata (product=<n>mm)")
    ap.add_argument("--product-tol", type=float, default=0.6,
                    help="mm tolerance for --expect-product-width (default 0.6)")
    ap.add_argument("--json", default=None)
    a = ap.parse_args()

    pdf = a.pdf_opt or a.pdf_pos
    if not pdf:
        print("[error] pdf path required (positional <out.pdf> or --pdf)", file=sys.stderr)
        print("\nRESULT: ISSUES: pdf path required")
        return 2

    if a.config and os.path.exists(a.config):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from _config_util import load_config
        cfg = load_config(a.config)
        pb = cfg.get("phase_b", {})
        title = pb.get("header", {}).get("title", "")
        auto = re.sub(r"\{[^}]*\}", "", title).strip()
        if auto and not a.expect_title:
            a.expect_title = [auto]
        if a.header_mm is None:
            a.header_mm = float(pb.get("header_height_mm", 0.0)) or None

    keywords = split_keywords((a.expect_title or []) + ([a.title_pos] if a.title_pos else []))

    if not os.path.exists(pdf):
        print("no such file: %r" % pdf, file=sys.stderr)
        print("\nRESULT: ISSUES: no such file: %s" % pdf)
        return 1
    try:
        doc = pymupdf.open(pdf)
    except Exception as exc:  # noqa: BLE001
        print("[error] cannot open pdf: %s" % (exc,), file=sys.stderr)
        print("\nRESULT: ISSUES: not a valid PDF (%s)" % str(exc).splitlines()[0][:120])
        return 1

    want_w, want_h = [float(x) for x in a.size.lower().split("x")]
    expected_pages = a.pages if a.pages is not None else doc.page_count
    bad, warns = [], []
    missing_label_pages = []
    print("file: %s  %.2f MB" % (pdf, os.path.getsize(pdf) / 1048576))
    print("pages: %d (expected %d)" % (doc.page_count, expected_pages))
    if doc.page_count != expected_pages:
        bad.append("page count %d != %d" % (doc.page_count, expected_pages))
    if doc.page_count == 0:
        print("\nRESULT: ISSUES: empty pdf")
        return 1

    texts, inks, chars, overflow, fonts_report = [], [], [], [], []
    draw_counts, size_medians, ellipsis_counts = [], [], []
    hits = {k: 0 for k in keywords}
    for i, p in enumerate(doc):
        w = p.rect.width * MM_PER_PT
        h = p.rect.height * MM_PER_PT
        n_draw = len(p.get_drawings())
        blocks = p.get_text("blocks")
        ink = ink_ratio(p)
        txt = "\n".join(p.get_text().split("\n"))
        texts.append(txt)
        inks.append(ink)
        n_chars = len(txt.replace("\n", ""))
        chars.append(n_chars)
        for k in keywords:
            if k in txt:
                hits[k] += 1
        if abs(w - want_w) > a.tol or abs(h - want_h) > a.tol:
            bad.append("page %d size %.2fx%.2f != expected %.1fx%.1f"
                       % (i + 1, w, h, want_w, want_h))
        if n_draw == 0:
            bad.append("page %d has no vector content" % (i + 1))
        if ink < a.min_ink:
            bad.append("page %d ink %.4f < %.4f (blank page)" % (i + 1, ink, a.min_ink))
        if a.expect_label and not re.search(a.expect_label + r"\s*\d+\s*幅", txt):
            missing_label_pages.append(i + 1)
        ph = PH_RE.findall(txt)
        if ph:
            bad.append("page %d unrendered placeholder %s" % (i + 1, ph[:3]))

        ovf = []
        ovf_hard = []
        slide = a.overflow_mm / MM_PER_PT
        for b in blocks:
            x0, y0, x1, y1 = b[:4]
            if x0 < -slide or y0 < -slide or x1 > p.rect.width + slide or y1 > p.rect.height + slide:
                ovf_hard.append([round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)])
            elif x0 < -1 or y0 < -1 or x1 > p.rect.width + 1 or y1 > p.rect.height + 1:
                ovf.append([round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)])
        overflow.append(ovf + ovf_hard)

        draw_counts.append(n_draw)
        span_sizes = []
        for blk in p.get_text("dict")["blocks"]:
            for ln in blk.get("lines", []):
                for sp in ln.get("spans", []):
                    if sp.get("text", "").strip():
                        span_sizes.append(round(float(sp.get("size", 0.0)), 1))
        size_medians.append(statistics.median(span_sizes) if span_sizes else 0.0)
        ellipsis_counts.append(txt.count("…"))

        if ovf:
            warns.append("page %d text touches the trim edge (%d blocks within %.1fmm)"
                         % (i + 1, len(ovf), a.overflow_mm))
        if ovf_hard:
            bad.append("page %d text block outside page box (%d beyond %.1fmm)"
                       % (i + 1, len(ovf_hard), a.overflow_mm))

        emb, miss = font_status(p)
        fonts_report.append({"embedded": emb, "missing": miss})
        if miss:
            warns.append("page %d font not embedded: %s" % (i + 1, ", ".join(sorted(set(miss))[:3])))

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

        print("  p%02d  %.2f x %.2f mm  drawings=%d  text=%d  ink=%.3f%%  chars=%d  overflow=%d"
              % (i + 1, w, h, n_draw, len(blocks), ink * 100, n_chars, len(ovf + ovf_hard)))

    for k in keywords:
        print("  title[%d] %r: hit %d/%d pages" % (keywords.index(k), k, hits[k], doc.page_count))
        if hits[k] == 0:
            bad.append("title keyword missing on every page: %r" % k)

    dups = 0
    for i in range(1, len(doc)):
        if texts[i].strip() and texts[i].strip() == texts[i - 1].strip():
            h1 = doc[i - 1].get_pixmap(dpi=24).samples
            h2 = doc[i].get_pixmap(dpi=24).samples
            if h1 == h2:
                dups += 1
                bad.append("page %d identical to page %d (slice not advancing)" % (i + 1, i))
    if len(set(round(x, 5) for x in inks)) == 1 and len(doc) > 1:
        warns.append("every page has the same ink ratio; check for duplicated slices")

    out_info = {}
    if a.out_dir:
        expected = []
        for e in a.expect_files or []:
            expected.extend([x.strip() for x in str(e).replace("，", ",").split(",") if x.strip()])
        res = check_out_dir(a.out_dir, expected, a.manifest, bad)
        if res:
            out_info = {"missing": res[0], "extra": res[1]}

    if a.preview_dir:
        os.makedirs(a.preview_dir, exist_ok=True)
        for i in sorted({0, doc.page_count // 2, doc.page_count - 1}):
            fp = os.path.join(a.preview_dir, "v%02d.png" % (i + 1))
            doc[i].get_pixmap(dpi=a.preview_dpi).save(fp)
            print("  preview", fp)

    # ---- V1.2.4: artifact-form guards ----
    if missing_label_pages:
        bad.append("%d/%d pages missing the page label (pages %s)"
                   % (len(missing_label_pages), doc.page_count,
                      ",".join(str(x) for x in missing_label_pages[:8])
                      + ("..." if len(missing_label_pages) > 8 else "")))
    if a.expect_drawings_stable is not None and len(draw_counts) > 1 and max(draw_counts) > 0:
        spread = (max(draw_counts) - min(draw_counts)) / float(max(draw_counts))
        print("  drawings per page: min=%d max=%d spread=%.1f%% (tol %.1f%%)"
              % (min(draw_counts), max(draw_counts), spread * 100, a.expect_drawings_stable * 100))
        if spread > a.expect_drawings_stable:
            bad.append(
                "per-page drawing count unstable (min %d / max %d, spread %.1f%% > %.1f%%) "
                "- pages look re-laid out instead of sliced from one artwork"
                % (min(draw_counts), max(draw_counts), spread * 100, a.expect_drawings_stable * 100))

    if a.min_font_pt:
        low = [(i + 1, round(m, 1)) for i, m in enumerate(size_medians)
               if m and m < a.min_font_pt]
        print("  median body font: min=%.1fpt max=%.1fpt (floor %.1fpt)"
              % (min([m for m in size_medians if m] or [0]),
                 max(size_medians or [0]), a.min_font_pt))
        if low:
            bad.append("font too small on page(s) %s (median < %.1fpt, wall reading needs >=6pt)"
                       % (", ".join("p%d=%.1fpt" % (i, m) for i, m in low[:5]), a.min_font_pt))

    ell_total = sum(ellipsis_counts)
    if a.forbid_ellipsis:
        print("  ellipsis spans: %d" % ell_total)
        if ell_total:
            bad.append("task text truncated with ellipsis on %d span(s) (page(s) %s)"
                       % (ell_total, ", ".join(str(i + 1) for i, n in enumerate(ellipsis_counts) if n)))
    elif ell_total:
        warns.append("task text truncated with ellipsis: %d span(s)" % ell_total)

    if a.expect_product_width:
        subj = (doc.metadata or {}).get("subject") or ""
        m = re.search(r"product=([0-9]+(?:\.[0-9]+)?)mm", subj)
        if not m:
            bad.append("cannot verify product width: PDF metadata has no 'product=<n>mm' "
                       "(subject=%r); regenerate with the current split_wall_pdf.py" % subj[:60])
        else:
            got = float(m.group(1))
            print("  product width: recorded=%.2fmm expected=%.2fmm (tol %.2fmm)"
                  % (got, a.expect_product_width, a.product_tol))
            if abs(got - a.expect_product_width) > a.product_tol:
                bad.append("product width %.2fmm != expected %.2fmm (page scaling drift)"
                           % (got, a.expect_product_width))

    emb_total = sum(f["embedded"] for f in fonts_report)
    miss_total = sum(len(f["missing"]) for f in fonts_report)
    font_note = "fonts embedded %d/%d" % (emb_total, emb_total + miss_total)
    if miss_total:
        font_note += " (non-embedded: %d)" % miss_total

    payload = {
        "pdf": pdf,
        "pages": doc.page_count,
        "expected_pages": expected_pages,
        "size_mm": [want_w, want_h],
        "ink": inks,
        "chars": chars,
        "char_total": sum(chars),
        "overflow": overflow,
        "overflow_pages": [i + 1 for i, v in enumerate(overflow) if v],
        "fonts": fonts_report,
        "fonts_non_embedded": miss_total,
        "draw_counts": draw_counts,
        "size_medians": size_medians,
        "ellipsis_spans": ellipsis_counts,
        "title_hits": hits,
        "out_dir": out_info,
        "bad": bad,
        "warn": warns,
    }
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    for w in warns:
        print("  [warn]", w)
    print("  chars total=%d  overflow pages=%d  %s" % (sum(chars), len([1 for v in overflow if v]), font_note))
    print("\nRESULT:", "OK | %s" % font_note if not bad else
          "ISSUES: " + "; ".join(bad[:12])
          + (" …(+%d more, use --json for the full list)" % (len(bad) - 12) if len(bad) > 12 else "")
          + " | " + font_note)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
