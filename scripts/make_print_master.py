#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Phase C-1: 把整幅上墙 PDF 加出血，生成"印刷厂直印"单页矢量稿。

输入 Phase B 之前的整页渲染结果（render_html_pdf.py 产出的 {prefix}-big.pdf，
单页、1:1 物理尺寸、纯矢量），套一层四边出血，输出可直接送印厂的单页 PDF。

用法:
  python scripts/make_print_master.py \
      --src work/xindai_yL-big.pdf \
      --out out/整幅印刷稿.pdf \
      --bleed-mm 3 --preview out/整幅预览.png --preview-dpi 24 \
      --check-words 汇总,沙盘演练

设计要点:
  1. 只做矢量置入（show_pdf_page），不重绘、不栅格化，字体与线条保持原样。
  2. 出血四边等宽，成品尺寸 = 源页尺寸，1:1 不缩放。
  3. PDF 单页边长硬上限 14400 pt（5080 mm），超限直接报错并提示改分幅。
"""
import argparse
import pathlib
import sys

import pymupdf

MM = 72.0 / 25.4
PDF_MAX_PT = 14400.0  # 200 inch


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="整页源 PDF（render_html_pdf 产出）")
    ap.add_argument("--out", required=True, help="输出整幅印刷稿 PDF")
    ap.add_argument("--bleed-mm", type=float, default=3.0, help="四边出血，默认 3mm")
    ap.add_argument("--title", default=None)
    ap.add_argument("--subject", default=None)
    ap.add_argument("--author", default="plan-dag-wall-print")
    ap.add_argument("--keywords", default="关键任务依赖图,大幅面打印,上墙")
    ap.add_argument("--preview", default=None, help="可选：输出一张全幅缩略 PNG")
    ap.add_argument("--preview-dpi", type=float, default=24.0)
    ap.add_argument("--check-words", default="", help="逗号分隔，统计出现次数用于核对")
    ap.add_argument("--expect-year", default=None, help="如 2026：核对年份是否出现在正文")
    args = ap.parse_args()

    src_path = pathlib.Path(args.src)
    out_path = pathlib.Path(args.out)
    if not src_path.is_file():
        print(f"[err] 源文件不存在: {src_path}", file=sys.stderr)
        return 2
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print("[error] cannot create output directory %r: %s" % (str(out_path.parent), exc),
              file=sys.stderr)
        print("[error] check that the target drive exists and is writable "
              "(network drives must be mapped first)", file=sys.stderr)
        return 2

    src = pymupdf.open(str(src_path))
    if src.page_count != 1:
        print(f"[warn] 源 PDF 有 {src.page_count} 页，只取第 1 页。整幅稿要求单页源。", file=sys.stderr)
    page = src[0]
    w_pt, h_pt = page.rect.width, page.rect.height
    w_mm, h_mm = w_pt / MM, h_pt / MM

    fonts = sorted({f[3] for f in page.get_fonts(full=True)})
    n_img = len(page.get_images(full=True))
    print(f"[src] {w_mm:.2f} x {h_mm:.2f} mm  ({w_pt:.1f} x {h_pt:.1f} pt)")
    print(f"[src] fonts={len(fonts)} images={n_img} chars={len(page.get_text())}")
    if fonts:
        print(f"[src] {', '.join(fonts[:6])}")
    if n_img:
        print("[warn] 源页含位图，喷绘时请确认分辨率 ≥150 dpi。", file=sys.stderr)

    bleed = args.bleed_mm * MM
    tw, th = w_pt + 2 * bleed, h_pt + 2 * bleed
    if max(tw, th) > PDF_MAX_PT:
        print(
            f"[err] 含出血尺寸 {tw:.1f} x {th:.1f} pt 超过 PDF 单页上限 {PDF_MAX_PT:.0f} pt，"
            f"请改用分幅方案（方案 A 3 段 / 方案 B 4 段）。",
            file=sys.stderr,
        )
        return 3

    doc = pymupdf.open()
    tgt = doc.new_page(width=tw, height=th)
    box = pymupdf.Rect(bleed, bleed, bleed + w_pt, bleed + h_pt)
    tgt.show_pdf_page(box, src, 0)
    doc.set_metadata(
        {
            "title": args.title or out_path.stem,
            "author": args.author,
            "subject": args.subject
            or f"成品 {w_mm:.0f} x {h_mm:.0f} mm，含 {args.bleed_mm:.0f} mm 出血，纯矢量",
            "keywords": args.keywords,
        }
    )
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(out_path), garbage=4, deflate=True, clean=True)
    except OSError as exc:
        print("[error] cannot write %s: %s" % (out_path, exc), file=sys.stderr)
        print("[error] check that the target drive exists, is writable, and the file is not open "
              "in another application", file=sys.stderr)
        raise SystemExit(2)
    finally:
        doc.close()

    # ---- 复核 ----
    chk = pymupdf.open(str(out_path))
    p = chk[0]
    txt = p.get_text()
    ok = True
    print(
        f"[out] pages={chk.page_count} "
        f"{p.rect.width / MM:.2f} x {p.rect.height / MM:.2f} mm "
        f"fonts={len(p.get_fonts(full=True))} chars={len(txt)} bytes={out_path.stat().st_size}"
    )
    if chk.page_count != 1:
        ok = False
        print("[fail] 输出不是单页", file=sys.stderr)
    for w in [x.strip() for x in args.check_words.split(",") if x.strip()]:
        c = txt.count(w)
        print(f"  contains {w}: {c}")
        if c == 0:
            ok = False
            print(f"[fail] 关键词缺失: {w}", file=sys.stderr)
    if args.expect_year:
        other = [y for y in ("2025", "2024") if y != args.expect_year and y in txt]
        print(f"  contains {args.expect_year}: {txt.count(args.expect_year)}")
        if other:
            print(f"[warn] 正文出现其他年份: {other}（源表年份可能未修正，建议 input.year_override）", file=sys.stderr)

    if args.preview:
        pv = pathlib.Path(args.preview)
        try:
            pv.parent.mkdir(parents=True, exist_ok=True)
            pix = p.get_pixmap(dpi=int(round(args.preview_dpi)))
            pix.save(str(pv))
            print(f"[preview] {pv} {pix.width}x{pix.height}px {pv.stat().st_size}B")
        except OSError as exc:
            print("[error] cannot write preview %s: %s" % (pv, exc), file=sys.stderr)
            ok = False
    chk.close()
    src.close()
    print("[result]", "OK" if ok else "CHECK")
    return 0 if ok else 4


if __name__ == "__main__":
    raise SystemExit(main())
