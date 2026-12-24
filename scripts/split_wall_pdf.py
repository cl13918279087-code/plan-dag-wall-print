#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Step 3: slice one ultra-wide vector PDF into N equal pages, then stamp headers.

Why slice the PDF instead of emitting N HTML files:
  * every page keeps an identical scale factor, so panels line up when taped together
  * no duplicated SVG ids, no 18x file bloat, cut points are exact
  * header/footer text can be drawn on top of the vector content

Fixes in this build:
  * main() is a single function again (a broken apply_config_to_args body used to
    swallow the whole main() tail -> D-04)
  * placeholders support format specs ("{u0:.0f}"), report unknown ones instead of
    leaving "{project_name}" in the printed sheet -> D-02 / D-02b
  * a dedicated header strip is reserved above the artwork, so the stamped title
    can no longer sit on top of nodes -> D-06

Usage:
  python split_wall_pdf.py --src big.pdf --out out.pdf --pages 18 \
      --band-top 96 --band-bottom 717 --unit-w 17300 --unit-h 849 \
      --title "项目名 关键任务依赖图" --subtitle "副标题" \
      --legend "图例：..." --side-mm 5 --preview 3

Placeholders in text templates: {i} {n} {prev} {next} {pct} {paper} {u0} {u1}
                                 {project_name} {subtitle}
"""
import argparse
import json
import math
import os
import re
import string
import sys

try:
    import pymupdf
except ImportError:
    import fitz as pymupdf

# D-01: sibling imports must work no matter which cwd launched this script.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

MM = 72.0 / 25.4
PAPERS = {"A4": (297, 210), "A3": (420, 297), "A2": (594, 420), "A1": (841, 594)}
FONT_PAIRS = [
    (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc"),
    (r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\simhei.ttf"),
    (r"C:\Windows\Fonts\msyh.ttf", r"C:\Windows\Fonts\msyhbd.ttf"),
    (r"/System/Library/Fonts/PingFang.ttc", r"/System/Library/Fonts/PingFang.ttc"),
    (r"/System/Library/Fonts/STHeiti Medium.ttc", r"/System/Library/Fonts/STHeiti Medium.ttc"),
    (r"/System/Library/Fonts/Hiragino Sans GB.ttc", r"/System/Library/Fonts/Hiragino Sans GB.ttc"),
    (r"/Library/Fonts/Arial Unicode.ttf", r"/Library/Fonts/Arial Unicode.ttf"),
    (r"/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
     r"/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
    (r"/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
     r"/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc"),
]


def pick_fonts(a):
    reg = a.font if a.font and os.path.exists(a.font) else None
    bold = a.font_bold if a.font_bold and os.path.exists(a.font_bold) else None
    if reg and bold:
        print("[font] regular=%s bold=%s" % (reg, bold))
        return reg, bold
    for r, b in FONT_PAIRS:
        if os.path.exists(r):
            use_b = b if os.path.exists(b) else r
            print("[font] regular=%s bold=%s" % (reg or r, bold or use_b))
            return reg or r, bold or use_b
    raise SystemExit("no CJK font found; pass --font <ttf/ttc>")


def hex_rgb(s):
    s = s.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    return tuple(int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def template_fields(tpl):
    out = []
    for _, field, _spec, _conv in string.Formatter().parse(tpl or ""):
        if not field:
            continue
        root = re.split(r"[.\[]", field)[0]
        out.append((field, root))
    return out


def fmt(tpl, **kw):
    """Format a header/footer template.

    Known fields support format specs; unknown fields are reported once per call and
    rendered away instead of silently staying in the sheet as "{project_name}".
    """
    if not tpl:
        return ""
    text = tpl
    unknown = []
    for field, root in template_fields(tpl):
        if root not in kw:
            unknown.append(field)
    for field in dict.fromkeys(unknown):
        print("[warn] unknown placeholder {%s} in template %r -> dropped"
              % (field, tpl[:60]), file=sys.stderr)
        text = re.sub(r"\{" + re.escape(field) + r"(:[^}]*)?\}", "", text)
    try:
        return text.format_map(kw)
    except (ValueError, IndexError, KeyError) as exc:
        print("[warn] template format failed (%s) for %r -> raw text used" % (exc, tpl[:60]),
              file=sys.stderr)
        return re.sub(r"\{[^}]*\}", "", text)


def build_parser():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=None)
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pages", type=int, default=None)
    ap.add_argument("--paper", default=None)
    ap.add_argument("--orientation", default=None, choices=["landscape", "portrait"])
    ap.add_argument("--paper-size", default=None, help="WxH in mm, overrides --paper")
    ap.add_argument("--band-top", type=float, default=None)
    ap.add_argument("--auto-band-json", default=None)
    ap.add_argument("--band-bottom", type=float, default=None)
    ap.add_argument("--unit-w", type=float, default=None)
    ap.add_argument("--unit-h", type=float, default=None)
    ap.add_argument("--fit-width-mm", type=float, default=None,
                    help="lock the stitched product width (mm); pages*content_w == this value")
    ap.add_argument("--allow-shrink", action="store_true",
                    help="permit scaling the artwork down when it cannot fit the page band "
                         "(off by default: a scaled wall print no longer matches its quoted "
                         "product size, so it must be an explicit decision)")
    ap.add_argument("--edge-count", type=int, default=None,
                    help="dependency edge count, recorded in the PDF metadata for audit")
    ap.add_argument("--report-json", default=None,
                    help="write the slice report (page widths, cut_units) to this JSON file")
    ap.add_argument("--device-widths", default=None,
                    help="comma separated per-page widths in mm; overrides --pages")
    ap.add_argument("--overlap-units", type=float, default=None)
    ap.add_argument("--side-mm", type=float, default=None)
    ap.add_argument("--side-mm-y", type=float, default=None, help="0 = auto fill")
    ap.add_argument("--header-h-mm", type=float, default=None,
                    help="reserved header strip height, 0 disables it")
    ap.add_argument("--title", default=None)
    ap.add_argument("--subtitle", default=None)
    ap.add_argument("--legend", default=None)
    ap.add_argument("--label", default=None)
    ap.add_argument("--note", default=None, help="second header line, right aligned")
    ap.add_argument("--footer-left", default=None)
    ap.add_argument("--footer-center", default=None)
    ap.add_argument("--footer-right", default=None)
    ap.add_argument("--first-left", default=None)
    ap.add_argument("--last-right", default=None)
    ap.add_argument("--title-pt", type=float, default=14.5)
    ap.add_argument("--sub-pt", type=float, default=8.2)
    ap.add_argument("--label-pt", type=float, default=15.0)
    ap.add_argument("--note-pt", type=float, default=8.6)
    ap.add_argument("--foot-pt", type=float, default=7.6)
    ap.add_argument("--accent", default=None)
    ap.add_argument("--font", default=None)
    ap.add_argument("--font-bold", default=None)
    ap.add_argument("--preview", type=int, default=None, help="render first N pages to png")
    ap.add_argument("--preview-dir", default=None)
    ap.add_argument("--preview-dpi", type=int, default=None)
    return ap


def apply_config_to_args(a):
    """Fill unset CLI options from the JSON config (BOM tolerant)."""
    from _config_util import load_config
    cfg = load_config(a.config) if a.config else {}
    pb = cfg.get("phase_b", {})
    proj = cfg.get("project", {})
    a._project_name = proj.get("name", "")
    a._project_subtitle = proj.get("subtitle", "")
    if a.pages is None:
        a.pages = pb.get("pages", 18)
    if not a.paper:
        a.paper = pb.get("paper", "A3")
    if not a.paper_size:
        a.paper_size = pb.get("paper_size")
    if not a.orientation:
        a.orientation = pb.get("orientation", "landscape")
    if a.band_top is None:
        a.band_top = pb.get("band_top")
    if a.band_bottom is None:
        a.band_bottom = pb.get("band_bottom")
    if a.unit_w is None:
        a.unit_w = pb.get("unit_w")
    if a.unit_h is None:
        a.unit_h = pb.get("unit_h")
    if a.overlap_units is None:
        a.overlap_units = float(pb.get("overlap_units", 0.0))
    if a.side_mm is None:
        a.side_mm = float(pb.get("side_mm", 4.0))
    if a.side_mm_y is None:
        a.side_mm_y = float(pb.get("side_mm_y", 0.0))
    if a.header_h_mm is None:
        a.header_h_mm = float(pb.get("header_height_mm", 0.0))
    if not a.accent:
        a.accent = pb.get("accent", "#1C4FDB")
    hdr = pb.get("header", {})
    ftr = pb.get("footer", {})
    if not a.title:
        a.title = hdr.get("title", proj.get("name", ""))
    if not a.subtitle:
        a.subtitle = hdr.get("subtitle", proj.get("subtitle", ""))
    if not a.label:
        a.label = hdr.get("label", "第 {i} 幅 / 共 {n} 幅")
    if not a.note:
        a.note = hdr.get("note", "")
    if not a.legend:
        a.legend = hdr.get("legend", "")
    if not a.footer_left:
        a.footer_left = ftr.get("left", "← 接第 {prev} 幅")
    if not a.footer_center:
        a.footer_center = ftr.get("center", "沿时间轴自左向右拼接 · {paper} · 比例一致、无重叠")
    if not a.footer_right:
        a.footer_right = ftr.get("right", "接第 {next} 幅 →")
    if not a.first_left:
        a.first_left = ftr.get("first_left", "← 起点")
    if not a.last_right:
        a.last_right = ftr.get("last_right", "终点 →")
    if not a.font:
        a.font = pb.get("font")
    if not a.font_bold:
        a.font_bold = pb.get("font_bold")
    if a.preview is None:
        a.preview = int(pb.get("preview_count", 0))
    if a.preview_dpi is None:
        a.preview_dpi = int(pb.get("preview_dpi", 100))
    return a


def apply_auto_band(a):
    """Read probe_layout suggestions when explicit band values are absent."""
    if a.auto_band_json and os.path.exists(a.auto_band_json):
        try:
            with open(a.auto_band_json, "r", encoding="utf-8-sig") as f:
                bj = json.load(f)
        except Exception as exc:
            print("[warn] cannot read --auto-band-json %s: %s; falling back to the full band"
                  % (a.auto_band_json, exc), file=sys.stderr)
            bj = {}
        sug = bj.get("suggest") or {}
        if a.band_top is None:
            a.band_top = sug.get("band_top_padded", sug.get("band_top"))
        if a.band_bottom is None:
            a.band_bottom = sug.get("band_bottom_padded", sug.get("band_bottom"))
        if a.band_top is None or a.band_bottom is None:
            print("[warn] auto band json has no usable suggestion; using the full unit height",
                  file=sys.stderr)
    if (a.band_top is None or a.band_bottom is None) and a.unit_h:
        a.band_top = 0.0 if a.band_top is None else a.band_top
        a.band_bottom = float(a.unit_h) if a.band_bottom is None else a.band_bottom
        print("[warn] band not resolved; defaulted to 0..%.0f units" % a.band_bottom,
              file=sys.stderr)
    return a


def main():
    a = build_parser().parse_args()
    apply_config_to_args(a)
    apply_auto_band(a)
    a._edge_count = a.edge_count

    if a.pages is None:
        a.pages = 18
    if a.pages < 1:
        raise SystemExit("--pages must be >= 1")
    if not a.paper:
        a.paper = "A3"
    if a.side_mm is None:
        a.side_mm = 4.0
    if a.side_mm_y is None:
        a.side_mm_y = 0.0
    if a.overlap_units is None:
        a.overlap_units = 0.0
    if not a.accent:
        a.accent = "#1C4FDB"
    if a.preview is None:
        a.preview = 0
    if a.preview_dpi is None:
        a.preview_dpi = 100
    if a.unit_w is not None and a.unit_w <= 0 or a.unit_h is not None and a.unit_h <= 0:
        raise SystemExit("--unit-w/--unit-h must be positive (SVG user unit size)")

    if a.paper_size:
        pw, ph = [float(x) for x in re.split(r"[xX*]", a.paper_size)]
    else:
        if a.paper.upper() not in PAPERS:
            raise SystemExit("unknown paper %r; use A4/A3/A2/A1 or --paper-size WxH" % a.paper)
        pw, ph = PAPERS[a.paper.upper()]
    if (a.orientation or "landscape").lower() == "portrait" and pw > ph:
        pw, ph = ph, pw
    A3W, A3H = pw * MM, ph * MM

    src = pymupdf.open(a.src)
    if src.page_count < 1:
        raise SystemExit("source pdf has no page: %s" % a.src)
    sp = src[0]
    if not a.unit_w or not a.unit_h:
        a.unit_w = a.unit_w or sp.rect.width
        a.unit_h = a.unit_h or sp.rect.height
        print("[warn] unit size not provided; derived from the source page (%.1f x %.1f)"
              % (a.unit_w, a.unit_h), file=sys.stderr)
    if a.band_top is None or a.band_bottom is None:
        a.band_top = 0.0 if a.band_top is None else a.band_top
        a.band_bottom = float(a.unit_h) if a.band_bottom is None else a.band_bottom
        print("[warn] band not resolved from input; defaulted to %.0f..%.0f units"
              % (a.band_top, a.band_bottom), file=sys.stderr)
    sx = sp.rect.width / a.unit_w
    sy = sp.rect.height / a.unit_h
    if abs(sx - sy) > 0.002 * max(sx, sy):
        print("[warn] source scale is not uniform: sx=%.6f sy=%.6f (aspect mismatch)"
              % (sx, sy), file=sys.stderr)
    band_h = a.band_bottom - a.band_top
    if band_h <= 0:
        raise SystemExit("band-bottom must be greater than band-top")
    if band_h < 0.15 * a.unit_h:
        print("[warn] band height %.1f is only %.1f%% of unit height %.1f; check band detection"
              % (band_h, 100.0 * band_h / a.unit_h, a.unit_h), file=sys.stderr)

    slice_units = a.unit_w / a.pages
    device_widths = []
    if getattr(a, "device_widths", None):
        device_widths = [float(x) for x in re.split(r"[,\s]+", str(a.device_widths).strip()) if x]
        if any(w <= 0 for w in device_widths):
            raise SystemExit("--device-widths must be positive millimetres")
        if a.pages is not None and int(a.pages) != len(device_widths):
            raise SystemExit("--device-widths count %d != --pages %d"
                             % (len(device_widths), a.pages))
        a.pages = len(device_widths)

    if device_widths:
        total_dev = sum(device_widths)
        acc, bounds_u = 0.0, []
        for dw in device_widths:
            u0d = a.unit_w * acc / total_dev
            acc += dw
            bounds_u.append((u0d, a.unit_w * acc / total_dev))
    else:
        slice_units = a.unit_w / a.pages
        bounds_u = [(i * slice_units, (i + 1) * slice_units) for i in range(a.pages)]
    core_units = [b[1] - b[0] for b in bounds_u]
    aspect = (core_units[0] * sx) / (band_h * sy)

    side = a.side_mm * MM
    side_y = a.side_mm_y * MM
    # Reserve a real header/footer strip: the stamped text must never land on artwork.
    header_h = 0.0
    if a.header_h_mm and a.header_h_mm > 0:
        header_h = a.header_h_mm * MM
    elif a.title or a.label or a.note:
        header_h = 20.0 * MM
    footer_h = max(10.0 * MM, (a.legend or "") and 12.0 * MM or 10.0 * MM)

    avail_w = A3W - 2 * side
    avail_h = A3H - header_h - footer_h - 2 * side_y
    if avail_h <= 0 or avail_w <= 0:
        raise SystemExit("page too small for the reserved header/footer strip")
    # The stitched width must equal the source artwork width, otherwise N pages drift
    # away from the product size quoted in the hand-off note. --fit-width-mm only
    # overrides that product width (it is a total, not a per-page value).
    fit_w_mm = a.fit_width_mm or (sp.rect.width / MM)
    scale = (fit_w_mm * MM) / (a.unit_w * sx)
    core_w_list = [cu * sx * scale for cu in core_units]
    content_h = band_h * sy * scale
    shrink_reasons = []
    if content_h > avail_h:
        shrink = avail_h / content_h
        if not a.allow_shrink:
            raise SystemExit(
                "artwork is taller than the printable band: need %.1fmm, available %.1fmm "
                "(band %.1f units, %d pages). Reduce the band via --band-top/--band-bottom, "
                "cut the header height, or pass --allow-shrink to accept a scaled print."
                % (content_h / MM, avail_h / MM, band_h, a.pages))
        scale *= shrink
        core_w_list = [w * shrink for w in core_w_list]
        content_h = avail_h
        shrink_reasons.append("height %.0f%%" % (100 * shrink))
        print("[warn] artwork is taller than the printable band; scaled to %.1f%% "
              "(stitched width shrinks to %.2f mm)" % (100 * shrink, sum(core_w_list) / MM),
              file=sys.stderr)
    content_w = core_w_list[0]
    if content_w > avail_w:
        shrink_w = avail_w / content_w
        if not a.allow_shrink:
            need_pages = int(math.ceil((a.unit_w * sx * scale) / avail_w)) if avail_w > 0 else a.pages
            print(
                "[error] %d pages cannot hold a %.1fmm slice: only %.1fmm is printable on %s "
                "landscape. Use --pages %d (or larger), widen --side-mm, or pass "
                "--allow-shrink to accept a scaled print (the stitched width would fall "
                "below the quoted product size)."
                % (a.pages, content_w / MM, avail_w / MM, (a.paper or "A3").upper(),
                   max(a.pages + 1, need_pages)),
                file=sys.stderr)
            raise SystemExit(2)
        scale *= shrink_w
        core_w_list = [w * shrink_w for w in core_w_list]
        content_w = core_w_list[0]
        content_h = band_h * sy * scale
        shrink_reasons.append("width %.0f%%" % (100 * shrink_w))
        print("[warn] %d pages cannot fit the product width on %s; each page scaled to %.1f%% "
              "(stitched width %.1f mm < product width)"
              % (a.pages, (a.paper or "A3").upper(), 100 * shrink_w, sum(core_w_list) / MM),
              file=sys.stderr)
    left = (A3W - content_w) / 2
    top = header_h + side_y + (avail_h - content_h) / 2
    if content_h < 0.35 * A3H:
        print("[warn] artwork occupies only %.1f%% of page height; band/aspect may be wrong"
              % (100.0 * content_h / A3H), file=sys.stderr)

    f_reg_path, f_bold_path = pick_fonts(a)
    f_reg = pymupdf.Font(fontfile=f_reg_path)
    f_bold = pymupdf.Font(fontfile=f_bold_path)
    col_accent = hex_rgb(a.accent)
    NAVY, GREY, LIGHT = (0.07, 0.10, 0.17), (0.42, 0.46, 0.53), (0.62, 0.66, 0.72)

    out = pymupdf.open()
    for i in range(a.pages):
        u0, u1 = bounds_u[i]
        core_w = core_w_list[i]
        ov = a.overlap_units / 2.0
        cu0 = u0 - (ov if i > 0 else 0.0)
        cu1 = u1 + (ov if i < a.pages - 1 else 0.0)
        clip = pymupdf.Rect(cu0 * sx, a.band_top * sy, cu1 * sx, a.band_bottom * sy)
        page = out.new_page(width=A3W, height=A3H)
        pad_l = (u0 - cu0) * sx * scale
        box_l = left + (content_w - core_w) / 2.0 - pad_l
        box_w = (cu1 - cu0) * sx * scale
        page.show_pdf_page(pymupdf.Rect(box_l, top, box_l + box_w, top + content_h),
                           src, 0, clip=clip)

        kw = dict(i=i + 1, n=a.pages, pages=a.pages, prev=i, next=i + 2,
                  pct=round(100.0 * (i + 1) / a.pages), paper=(a.paper or "A3").upper(),
                  u0=u0, u1=u1,
                  project_name=getattr(a, "_project_name", "") or (a.title or ""),
                  subtitle=getattr(a, "_project_subtitle", "") or (a.subtitle or ""))

        x0 = side
        x1 = A3W - side
        # D-02b: title/subtitle/legend are templates too, not raw strings
        t_title = fmt(a.title, **kw)
        t_sub = fmt(a.subtitle, **kw)
        t_legend = fmt(a.legend, **kw)
        if header_h > 0:
            # header strip sits above the artwork, inside its own reserved band
            hy1 = 0.62 * header_h
            hy2 = 0.88 * header_h
            if t_title:
                page.insert_text(pymupdf.Point(x0 + 1.5 * MM, hy1), t_title, fontfile=f_bold_path,
                                 fontname="CJB", fontsize=a.title_pt, color=NAVY)
                if t_sub:
                    tw = f_bold.text_length(t_title, a.title_pt)
                    page.insert_text(pymupdf.Point(x0 + 1.5 * MM + tw + 5 * MM, hy1), t_sub,
                                     fontfile=f_reg_path, fontname="CJR",
                                     fontsize=a.sub_pt, color=GREY)
            label = fmt(a.label, **kw)
            if label:
                tw2 = f_bold.text_length(label, a.label_pt)
                page.insert_text(pymupdf.Point(x1 - 1.5 * MM - tw2, hy1), label,
                                 fontfile=f_bold_path, fontname="CJB",
                                 fontsize=a.label_pt, color=col_accent)
            note = fmt(a.note, **kw)
            if note:
                tw3 = f_reg.text_length(note, a.note_pt)
                page.insert_text(pymupdf.Point(x1 - 1.5 * MM - tw3, hy2), note,
                                 fontfile=f_reg_path, fontname="CJR",
                                 fontsize=a.note_pt, color=NAVY)
            page.draw_line(pymupdf.Point(x0 + 1.5 * MM, header_h - 1.4 * MM),
                           pymupdf.Point(x1 - 1.5 * MM, header_h - 1.4 * MM),
                           color=col_accent, width=1.1)

        if i == 0 and t_legend:
            page.insert_text(pymupdf.Point(x0 + 1.5 * MM, top + content_h + 4.2 * MM), t_legend,
                             fontfile=f_reg_path, fontname="CJR", fontsize=7.0, color=GREY)

        fy = A3H - 5.6 * MM
        fl = "" if (i == 0 and t_legend) else (a.first_left if i == 0 else fmt(a.footer_left, **kw))
        if fl:
            page.insert_text(pymupdf.Point(x0 + 1.5 * MM, fy), fl, fontfile=f_reg_path,
                             fontname="CJR", fontsize=a.foot_pt, color=GREY)
        fr = a.last_right if i == a.pages - 1 else fmt(a.footer_right, **kw)
        if fr:
            twr = f_reg.text_length(fr, a.foot_pt)
            page.insert_text(pymupdf.Point(x1 - 1.5 * MM - twr, fy), fr, fontfile=f_reg_path,
                             fontname="CJR", fontsize=a.foot_pt, color=GREY)
        fc = fmt(a.footer_center, **kw)
        if fc:
            twc = f_reg.text_length(fc, a.foot_pt)
            page.insert_text(pymupdf.Point((A3W - twc) / 2, fy), fc, fontfile=f_reg_path,
                             fontname="CJR", fontsize=a.foot_pt, color=LIGHT)

    out.set_metadata({"title": fmt(a.title, project_name=getattr(a, "_project_name", ""),
                                    subtitle=getattr(a, "_project_subtitle", "")) or "wall print",
                      "subject": "%d pages %s; product=%.2fmm; edges=%s"
                                 % (a.pages, (a.paper or "A3").upper(),
                                    sum(core_w_list) / MM,
                                    getattr(a, "_edge_count", "") or "-"),
                      "keywords": "wall-print,A3,plan-dag-wall-print",
                      "creator": "plan-dag-wall-print/split_wall_pdf.py"})
    odir = os.path.dirname(os.path.abspath(a.out))
    bad_chars = [c for c in '<>:"|?*' if c in os.path.basename(a.out)]
    if os.name == "nt" and bad_chars:
        print("[error] invalid character(s) %s in output file name: %r"
              % ("".join(bad_chars), os.path.basename(a.out)), file=sys.stderr)
        print("[error] Windows file names cannot contain < > : \" | ? *", file=sys.stderr)
        raise SystemExit(2)
    try:
        if odir:
            os.makedirs(odir, exist_ok=True)
        out.save(a.out, deflate=True, garbage=4, clean=True)
    except (OSError, RuntimeError, ValueError) as exc:
        print("[error] cannot write %r: %s" % (a.out, exc), file=sys.stderr)
        print("[error] check that the directory exists, is writable, and the file is not open "
              "in another application", file=sys.stderr)
        raise SystemExit(2)
    except Exception as exc:  # pymupdf raises FzErrorSystem, which is not an OSError
        print("[error] cannot write %r: %s: %s" % (a.out, type(exc).__name__, exc),
              file=sys.stderr)
        raise SystemExit(2)

    rep = {
        "out": os.path.abspath(a.out),
        "bytes": os.path.getsize(a.out),
        "pages": out.page_count,
        "page_mm": [round(pw, 1), round(ph, 1)],
        "content_mm": [round(content_w / MM, 2), round(content_h / MM, 2)],
        "content_mm_pages": [round(w / MM, 2) for w in core_w_list],
        "total_width_mm": round(sum(core_w_list) / MM, 2),
        "product_width_mm": round(sum(core_w_list) / MM, 2),
        "allow_shrink": bool(a.allow_shrink),
        "shrunk": ",".join(shrink_reasons) or None,
        "fit_width_mm": a.fit_width_mm,
        "device_widths_mm": device_widths or None,
        "scale_pt_per_unit": round(scale, 6),
        "gap_mm": {"left": round(left / MM, 2), "top": round(top / MM, 2),
                   "header": round(header_h / MM, 2)},
        "fill_pct": round(100.0 * content_w * content_h / (A3W * A3H), 1),
        "slice_units": round(slice_units, 3),
        "band": [a.band_top, a.band_bottom],
        "cut_units": [round(b[0], 2) for b in bounds_u] + [round(a.unit_w, 2)],
        "unit_w": round(a.unit_w, 2),
    }
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    if a.report_json:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(a.report_json)), exist_ok=True)
            json.dump(rep, open(a.report_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        except OSError as exc:
            print("[warn] cannot write report json %r: %s" % (a.report_json, exc), file=sys.stderr)

    if a.preview:
        pdir = a.preview_dir or os.path.join(odir, "_preview")
        os.makedirs(pdir, exist_ok=True)
        d2 = pymupdf.open(a.out)
        for i in list(range(min(a.preview, a.pages))) + ([a.pages - 1] if a.pages > a.preview else []):
            p = d2[i].get_pixmap(dpi=a.preview_dpi)
            fp = os.path.join(pdir, "p%02d.png" % (i + 1))
            p.save(fp)
            print("preview", fp)


if __name__ == "__main__":
    main()
