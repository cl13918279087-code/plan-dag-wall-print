# 整幅印制交稿（Phase C）

Phase A/B 产出的是**上墙拼接稿**（N 页 A3，现场贴成一条）。印厂喷绘需要的是**一整幅单页 PDF**：一次成型、无拼缝、带出血。Phase C 就补这一段。

## 一、交付形态怎么选

| 形态 | 文件 | 适用 |
| --- | --- | --- |
| 整幅单页印刷稿 | `{prefix}-整幅印刷稿-{W}x{H}mm-含{bleed}mm出血.pdf` | 送印厂喷绘／写真，一次成型 |
| 多页分幅稿 | `{prefix}-上墙打印稿-A3-{N}页.pdf` | A3 打印机分页打印后现场拼接，或交由印厂按段裁切 |

两者内容一致、比例一致，**并存交付，互不替代**。整幅稿不是把 12 页拼起来，而是从 Phase B 之前的**整页渲染结果**（`{prefix}-big.pdf`）派生，所以天然没有接缝。

## 二、执行顺序

```bash
# 1) 整页渲染（Phase B 第一步的产物，单页、1:1 物理尺寸、纯矢量）
python scripts/render_html_pdf.py --config config.json \
    --html work/{prefix}-wall_print.html --out work/{prefix}-big.pdf --json work/{prefix}-big.json

# 2) 加出血 → 整幅印刷稿（Phase C-1）
python scripts/make_print_master.py --src work/{prefix}-big.pdf \
    --out out/{prefix}-整幅印刷稿-4713x209mm-含3mm出血.pdf \
    --bleed-mm 3 --preview out/{prefix}-整幅预览.png --preview-dpi 24 \
    --check-words 汇总,沙盘演练 --expect-year 2026

# 3) 出交稿说明（Phase C-2）
python scripts/make_print_spec.py --out out/印制交稿说明.pdf \
    --product-w-mm 4707.5 --product-h-mm 202.9 --bleed-mm 3 \
    --main-file {prefix}-整幅印刷稿-4713x209mm-含3mm出血.pdf \
    --preview "{prefix}-整幅预览.png:整幅缩略预览，供确认版式" \
    --task-count 90 --edge-count 110 --summary-count 3 --sandbox-count 4 --year 2026

# 4) 分幅稿照旧（与整幅稿同源，参数必须一致）
python scripts/split_wall_pdf.py --config config.json --src work/{prefix}-big.pdf \
    --out out/{prefix}-上墙打印稿-A3-12页.pdf --pages 12 --paper A3 --orientation landscape \
    --unit-w {unit_w} --unit-h {unit_h} --auto-band-json work/{prefix}-probe.json
```

`--unit-w` / `--unit-h` 取 `build_dag_html.py` 输出的 `canvas_w` / `wall_h`，不要手估。

## 三、参数口径

| 参数 | 取值 | 依据 |
| --- | --- | --- |
| `--bleed-mm` | 3 | 喷绘裁切容差常规值。四边等宽，成品尺寸不变 |
| 成品宽 | `big.pdf` 页宽（pt ÷ 72 × 25.4） | 1:1 输出，不做缩放 |
| 成品高 | `big.pdf` 页高 | 长条画幅，高度通常 200–250 mm |
| 出血后页宽 | 成品宽 + 2×bleed | 上限见下 |
| `--preview-dpi` | 24 | 整幅缩略图，长边约 4400 px，够看版式 |
| 分幅 | 不由我方预设 | 交稿为整幅单页，段数由印厂按设备决定；仅在 `--device-widths` 显式传入时才附对照表 |

## 四、硬性约束

1. **PDF 单页边长上限 14400 pt（200 inch ≈ 5080 mm）**。含出血后超限必须改分幅，`make_print_master.py` 会直接报错退出（返回码 3），不会产出坏文件。
2. **只做矢量置入**（`page.show_pdf_page`），不重绘、不栅格化。重绘会换字体、错位、丢连线；栅格化会让小字发虚。
3. **出血不加内容**，只是给裁切留余量，四周用页面底色延展。所以源页必须已是"内容到边"的版式，不能靠加出血补白边。
4. **整幅稿与分幅稿必须来自同一个 `big.pdf`**。两张图并存时若尺寸不一致，印厂一定先问这个。
5. 交稿说明里的每个数字都要能从文件本身复核（页数、尺寸、字体数、位图数、字符数），不要手写估计值。

## 五、自检清单

`make_print_master.py` 会自动打印并判定，以下全部为真才算通过（`[result] OK`）：

- 输出 `pages=1`。
- 输出尺寸 = 成品 + 2×bleed（容差 0.02 mm）。
- `images=0`（纯矢量）；若源页有位图会 warn，喷绘需 ≥150 dpi。
- 字体数与原页一致，字体名带子集前缀（`AAAAAA+MicrosoftYaHei-Bold`）。
- 字符数与源页一致（`show_pdf_page` 保文本，不丢字）。
- `--check-words` 里的关键词全部命中（汇总、沙盘演练这类语义标记最容易在改版时丢）。
- `--expect-year` 命中，且正文不出现旧年份。

## 六、常见坑

1. **成品尺寸算错**：直接用 `big.pdf` 的 pt 值除以 72 当英寸，忘了 `25.4`，尺寸会差 25 倍。统一走 `mm = 72/25.4`。
2. **宽高互换**：长条图在 PDF 阅读器里默认旋转显示，看预览容易把 W/H 写反。以 `page.rect.width/height` 为准，不看截图。
3. **交稿说明与文件不一致**：改完图忘了改说明，印厂按说明裁切就会切到内容。说明里的尺寸、文件名、任务数一律用参数传入，不用手写。
4. **表头白字看不见**：`TableStyle` 的 `TEXTCOLOR` 对 `Paragraph` 单元格无效，必须在 `ParagraphStyle(textColor=colors.white)` 里设。
5. **中文不换行溢出**：单元格必须 `Paragraph(..., wordWrap="CJK")`，且 `VALIGN` 设 `TOP`，不要传裸字符串、不要写死 `rowHeights`。
6. **用 CID 字体**（`STSong-Light`）：数字与字母几乎无字距，`2026`、`m1` 会粘成一团。用系统 `msyh.ttc` + `subfontIndex=0`。
7. **孤行**：说明文档压到 2 页时最后一行容易单独掉页，靠微调 `leading` / padding / 上下边距解决，不要删内容或加页。
8. **整幅稿拿去改字**：内容变更必须回源表重跑，手改 PDF 会与分幅稿、交互 HTML 三处不一致。

## 七、交付包建议

| 文件 | 说明 |
| --- | --- |
| 整幅印刷稿 PDF | 正式印制文件，单页含出血 |
| 整幅缩略预览 PNG | 确认版式与整体比例 |
| 分段叠放预览 PNG | 说明分幅后的接缝位置 |
| 局部清晰度 PNG | 前 900 mm 局部，供核字高 |
| 交稿说明 PDF | 印厂沟通用，A4 两页内 |
| 分幅 A3 PDF | 现场分块张贴用 |

预览图一律从**最终 PDF** 用 `pdftoppm`／`get_pixmap` 生成，不要用 HTML 截图代替，否则预览和成品不是同一个东西。
