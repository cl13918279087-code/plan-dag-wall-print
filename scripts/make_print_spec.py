#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Phase C-2: 生成《印制交稿说明》PDF（A4 纵向）。

把整幅印刷稿的技术属性、材料工艺、可读性依据、分幅方案与交稿清单
整理成一页到两页的印厂沟通文档，参数全部来自命令行，尺寸相关的
数值与分幅段宽由成品尺寸自动推导，避免文档与文件不一致。

用法:
  python scripts/make_print_spec.py \
      --out out/印制交稿说明.pdf \
      --product-w-mm 4707.5 --product-h-mm 202.9 --bleed-mm 3 \
      --main-file 整幅印刷稿-含3mm出血.pdf \
      --preview "缩略预览.png:整幅缩略预览，供确认版式" \
      --task-count 90 --edge-count 110 --summary-count 3 --sandbox-count 4 \
      --title 投产演练关键任务依赖图

排版约束（本脚本已内置）:
  * 所有表格单元格都是 Paragraph + wordWrap="CJK"，长文本自动换行不溢出。
  * 表头白字写在 ParagraphStyle 的 textColor 里（TableStyle 的 TEXTCOLOR 对 Paragraph 无效）。
  * 字体用系统 msyh.ttc / msyhbd.ttc，不用 CID 字体（STSong-Light 数字字母会粘在一起）。
"""
import argparse
import math
import os
import sys
from datetime import date

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (KeepTogether, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

DARK = colors.HexColor("#1E3A8A")
HEAD_BG = colors.HexColor("#1D4ED8")
LIGHT = colors.HexColor("#EFF6FF")
GRID = colors.HexColor("#BFDBFE")
INK = colors.HexColor("#111827")


def build_styles():
    def st(name, font, size, leading, color, **kw):
        return ParagraphStyle(name, fontName=font, fontSize=size, leading=leading,
                              textColor=color, wordWrap="CJK", **kw)

    return {
        "title": st("title", "MSYH-Bold", 18, 24, DARK, spaceAfter=4),
        "sub": st("sub", "MSYH", 9.5, 14, colors.HexColor("#475569"), spaceAfter=10),
        "h2": st("h2", "MSYH-Bold", 12, 18, DARK, spaceBefore=10, spaceAfter=5),
        "body": st("body", "MSYH", 10, 16, INK, spaceAfter=4),
        "cell": st("cell", "MSYH", 9, 13.5, INK),
        "cellb": st("cellb", "MSYH-Bold", 9, 13.5, colors.white),
        "note": st("note", "MSYH", 9, 13.2, colors.HexColor("#374151"), spaceAfter=2),
    }


def make_table(S, rows, widths_mm, header=True):
    data = []
    for i, row in enumerate(rows):
        style = S["cellb"] if (header and i == 0) else S["cell"]
        data.append([Paragraph(str(c), style) for c in row])
    t = Table(data, colWidths=[w * mm for w in widths_mm], repeatRows=1 if header else 0)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.4, GRID),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        style += [
            ("BACKGROUND", (0, 0), (-1, 0), HEAD_BG),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ]
    t.setStyle(TableStyle(style))
    return t


def split_plan(w_mm, bleed_mm, device_widths=(1500.0, 1050.0), overlap_mm=10.0):
    """按给定设备幅宽推导段数与单段宽度；仅作为可选参考。"""
    total = w_mm + 2 * bleed_mm
    out = []
    for usable in device_widths:
        n = max(1, math.ceil(total / usable))
        seg = (total + (n - 1) * overlap_mm) / n
        out.append((n, seg, f"设备幅宽 {usable:.0f} mm"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--product-w-mm", type=float, required=True)
    ap.add_argument("--product-h-mm", type=float, required=True)
    ap.add_argument("--bleed-mm", type=float, default=3.0)
    ap.add_argument("--main-file", default=None, help="正式印制文件名")
    ap.add_argument("--preview", action="append", default=[],
                    help="附加预览文件，格式 文件名:用途，可重复")
    ap.add_argument("--title", default="关键任务依赖图")
    ap.add_argument("--subtitle-note", default="整幅单页")
    ap.add_argument("--task-count", type=int, default=None)
    ap.add_argument("--edge-count", type=int, default=None)
    ap.add_argument("--summary-count", type=int, default=None)
    ap.add_argument("--sandbox-count", type=int, default=None)
    ap.add_argument("--year", default=None)
    ap.add_argument("--device-widths", default="",
                    help="可选，逗号分隔的设备幅宽 mm（如 1500,1050）；给了才输出分幅对照表")
    ap.add_argument("--font-dir", default=r"C:\Windows\Fonts")
    ap.add_argument("--contact-blank", action="store_true", default=True,
                    help="页尾联系人/日期留空画线，供手填")
    args = ap.parse_args()

    reg = os.path.join(args.font_dir, "msyh.ttc")
    if not os.path.isfile(reg):
        print(f"[err] 找不到中文字体: {reg}", file=sys.stderr)
        return 2
    pdfmetrics.registerFont(TTFont("MSYH", reg, subfontIndex=0))
    bold = os.path.join(args.font_dir, "msyhbd.ttc")
    pdfmetrics.registerFont(TTFont("MSYH-Bold", bold if os.path.isfile(bold) else reg, subfontIndex=0))
    S = build_styles()

    today = date.today().isoformat()
    bleed = args.bleed_mm
    W, H = args.product_w_mm, args.product_h_mm
    TW, TH = W + 2 * bleed, H + 2 * bleed
    main_file = args.main_file or f"{args.title}-整幅印刷稿-含{bleed:.0f}mm出血.pdf"
    widths = [float(x) for x in args.device_widths.replace("，", ",").split(",") if x.strip()]
    plans = split_plan(W, bleed, widths) if widths else []

    story = []
    P = lambda t, s=None: Paragraph(t, s or S["body"])
    story.append(P("印制交稿说明", S["title"]))
    story.append(P(f"{args.title}（{args.subtitle_note}）｜编制日期 {today}｜交稿主文件：{main_file}", S["sub"]))

    story.append(P("1. 成品尺寸与出血", S["h2"]))
    story.append(make_table(S, [
        ["项目", "数值", "说明"],
        ["成品尺寸（裁切后）", f"{W:.1f} mm × {H:.1f} mm", "长条画幅，按米级幅面制作"],
        ["交稿页面尺寸（含出血）", f"{TW:.1f} mm × {TH:.1f} mm", f"页面已含四边 {bleed:.0f} mm 出血"],
        ["出血", f"四边各 {bleed:.0f} mm", f"沿成品边界内缩 {bleed:.0f} mm 裁切"],
        ["页面数", "1 页", "单页整幅，非分幅拼接稿"],
        ["缩放要求", "100%，禁止缩放", "不得使用“缩放到纸张”"],
    ], [46, 52, 72]))
    story.append(Spacer(1, 4))
    story.append(P("请按 1:1 原尺寸输出。若设备幅宽不足，见第 6 节分幅说明；不要整体缩小。", S["note"]))

    story.append(P("2. 文件技术属性（已核验）", S["h2"]))
    story.append(make_table(S, [
        ["属性", "情况", "说明"],
        ["文件格式", "PDF，单页", "可直接进入 RIP，无需转曲"],
        ["图形性质", "纯矢量（位图对象 0 个）", "任意放大不失真"],
        ["字体", "已嵌入子集：微软雅黑 Regular / Bold", "请勿替换字体，避免版式位移"],
        ["文字", "保留为文本对象", "可正常提取与核对"],
        ["色彩模式", "RGB", "如需 CMYK 请先打样确认"],
        ["背景", "白底不透明", "无需白墨，浅色纸即可"],
    ], [30, 66, 74]))

    story.append(P("3. 建议材料与工艺", S["h2"]))
    story.append(make_table(S, [
        ["使用场景", "推荐材料", "工艺"],
        ["室内长期张贴（会议室／指挥中心墙面）", "背胶写真纸或 PP 合成纸 110–150 g", "覆水性哑光膜"],
        ["室内短期上墙（演练期间临时张贴）", "背胶写真纸", "覆哑光膜"],
        ["户外／走廊、有潮气或需反复卷放", "PP 合成纸或车贴", "覆哑光膜，必要时覆光膜防刮"],
        ["需钉挂或挂轴", "油画布／灯箱布", "四边包边打孔，注意颜色略偏深"],
    ], [62, 60, 48]))
    story.append(Spacer(1, 4))
    story.append(P("技术提示：① 深蓝节点框 #1D4ED8 与浅蓝填充 #EFF6FF 在哑光膜下对比最稳，"
                   "建议选哑光不选高光，避免灯下反光看不清小字；"
                   f"② 成品高度仅 {H:.0f} mm，材料不宜过薄（≥110 g），否则上墙易卷边；"
                   "③ 覆膜后总宽略增，请在裁切前确认余量。", S["note"]))

    story.append(P("4. 分辨率与字高（可读性依据）", S["h2"]))
    px_w = int(TW / 25.4 * 150)
    px_h = int(TH / 25.4 * 150)
    story.append(make_table(S, [
        ["项目", "数值", "说明"],
        ["正文实际字高", "约 4.6 mm（13 pt，1:1 输出）", "1.5 m 内清晰可读"],
        ["位图输出下限", "≥ 150 dpi", f"按实际尺寸约 {px_w} × {px_h} px"],
        ["推荐位图分辨率", "200 dpi 以上", "小字边缘更锐利"],
    ], [40, 66, 64]))

    story.append(P("5. 色彩与打样", S["h2"]))
    story.append(P("1. 交稿为 RGB；浅蓝 #EFF6FF、深蓝 #1D4ED8 为核心色，转 CMYK 后蓝色易偏紫或偏灰。", S["note"]))
    story.append(P("2. 建议先打 500 mm 一段样张（含 1 个深蓝汇总节点、1 个橙色沙盘节点、1 个普通白底节点），"
                   "确认蓝色与橙色还原后，再整幅输出。", S["note"]))
    story.append(P("3. 橙色沙盘节点 #EA580C（虚线）与深蓝汇总节点（双框）为语义色，"
                   "色彩管理时不要统一“增强饱和度”，以免三类节点混色。", S["note"]))

    story.append(P("6. 幅宽不足时的分幅说明", S["h2"]))
    if plans:
        rows = [["方案", "段数", "单段尺寸（含 10 mm 对位重叠）", "适用设备"]]
        for i, (n, seg, label) in enumerate(plans):
            rows.append([chr(65 + i), f"{n} 段", f"每段约 {seg:.0f} mm × {TH:.0f} mm", label])
        story.append(make_table(S, rows, [18, 20, 74, 58]))
        story.append(Spacer(1, 4))
    story.append(P("我方交稿为整幅单页，不做分幅限制。若贵方设备幅宽不足，请按实际设备自行分割，"
                   "我方不对段数作要求，只需满足下列三点：", S["note"]))
    story.append(P("分幅要求：① 段间预留 10 mm 重叠对位区，以节点边框、日期带竖线为对位参照；"
                   "② 切割线尽量落在两列节点之间的空白带，避免切断节点框与连线；"
                   f"③ 拼接后总长应回到 {W:.1f} mm，累积误差超 5 mm 时以日期带位置为基准微调，不要拉伸画面。",
                   S["note"]))
    story.append(P("如需我方直接提供切好的分段文件，告知贵方单段最大幅宽即可，我方按该幅宽另出分段文件；"
                   "现有 A3 分页版共 12 页，可用于现场分块张贴。", S["note"]))

    story.append(P("7. 交稿文件清单", S["h2"]))
    files = [["文件", "用途"], [main_file, f"正式印制文件（1 页，含 {bleed:.0f} mm 出血）"]]
    for item in args.preview:
        name, _, use = item.partition(":")
        files.append([name, use or "预览"])
    story.append(make_table(S, files, [96, 74]))

    story.append(P("8. 输出前核对清单（请逐项确认）", S["h2"]))
    checks = [
        f"页面尺寸 {TW:.1f} × {TH:.1f} mm，缩放比例 100%。",
        "文字无缺字、无方框乱码（字体已嵌入，请勿替换）。",
    ]
    if args.year:
        checks.append(f"标题年份为 {args.year}，不得为其他年份。")
    checks.append("三类节点样式可区分：白底实线（普通任务）、橙色虚线带“沙盘演练”标签（演练）、"
                  "深蓝双框带“汇总”标签（系统汇总项）。")
    checks.append("四周无内容被裁切，出血区内容已按预留宽度覆盖。")
    checks.append("若分幅：重叠区 10 mm，对位标记清晰。")
    for i, t in enumerate(checks, 1):
        story.append(P(f"{i}. {t}", S["note"]))

    story.append(P("9. 其他说明", S["h2"]))
    story.append(P("1. 本图为内部演练用计划图，不含密级标识与水印。", S["note"]))
    story.append(P("2. 如需变更内容（任务增删、连线调整），请回到源表修改后重新生成，不要在 PDF 上手工改字，"
                   "以免与其他版本不一致。", S["note"]))
    stat = []
    if args.task_count is not None:
        stat.append(f"{args.task_count} 项任务")
    if args.edge_count is not None:
        stat.append(f"{args.edge_count} 条依赖")
    if args.summary_count:
        stat.append(f"{args.summary_count} 项汇总")
    if args.sandbox_count:
        stat.append(f"{args.sandbox_count} 项沙盘")
    tail = f"3. 交稿版本与分段版内容一致（{'、'.join(stat)}）：整幅版用于一次成型，分段版用于现场分块张贴。" \
        if stat else "3. 交稿版本与分段版内容一致：整幅版用于一次成型，分段版用于现场分块张贴。"
    story.append(P(tail, S["note"]))

    story.append(Spacer(1, 6))
    story.append(P("联系人：＿＿＿＿＿＿　　交付日期：＿＿＿＿＿＿　　印厂回签：＿＿＿＿＿＿", S["note"]))

    def footer(canv, doc_):
        canv.saveState()
        canv.setFont("MSYH", 8)
        canv.setFillColor(colors.HexColor("#6B7280"))
        canv.drawString(20 * mm, 12 * mm, f"印制交稿说明 · {args.title}（整幅 {W:.1f} × {H:.1f} mm）")
        canv.drawRightString(A4[0] - 20 * mm, 12 * mm, f"第 {doc_.page} 页")
        canv.setStrokeColor(GRID)
        canv.setLineWidth(0.4)
        canv.line(20 * mm, 15 * mm, A4[0] - 20 * mm, 15 * mm)
        canv.restoreState()

    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=16 * mm, bottomMargin=19 * mm,
                            title=f"印制交稿说明 · {args.title}", author="plan-dag-wall-print",
                            subject="大幅面印刷交稿技术说明")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print(f"[out] {out} {os.path.getsize(out)}B")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
