# 排查手册

按现象查，不按章节读。

## 1. 渲染出多页，不是一整页

- HTML 里必须有 `@page { size: 4498mm 221mm; margin: 0 }`，单位写 mm，和 SVG 的 `width/height` 一致。
- 打印样式里不能有 `svg { width: 100% }`、`body { margin: 0 }` 之外的布局，否则内容被重排成多页。
- SVG 若有 `width="17300" height="849"`（无单位），Chrome 按 px 处理，1px = 25.4/96 mm，所以 `@page` 尺寸应是 `17300*0.2646mm`。最省事的做法是直接在 HTML 里把 `width/height` 改成 mm。
- 验收：`render_html_pdf.py` 输出的 `page_w_pt` 应该只比 `unit_w` 大一点点（若有缩放），且 `doc.page_count == 1`。

## 2. 每页底部被切掉一截（泳道框缺底边）

根因几乎总是坐标偏移。含 `<g transform="translate(0,Y)">` 时，`get_drawings()` / `get_text()` 返回的 y 已包含该偏移；但如果你是从 HTML 源码里手抄的数值，那是相对坐标，必须自己加 Y。

自查：
```bash
python scripts/probe_layout.py --pdf work/big.pdf --unit-h 849
```
看 `ink rows y: ...` 与 `band = ...`。如果 `ink rows` 的末尾比你设的 `--band-bottom` 还大，说明设小了。

## 3. 每页顶部有一条深色残条

`--band-top` 落在原图的渐变标题带内部。标题带通常是 0..96 user units 的通栏矩形，切片要从它的下沿开始。`probe_layout.py` 会打印 `top header band 0..96 is a filled bar`。

如果标题带下方紧跟副标题文字（baseline 在带内偏下），`band-top` 要取到副标题基线 + 字高之后，否则会留半行字。

## 4. 页眉文字压住内容

- 页眉默认画在 `top + 9.2mm` 与 `top + 16mm`，即内容区顶部 16mm 内。这段必须本来是空白。
- 如果 `band-top` 紧贴第一个图形（例如正好取刻度胶囊的顶边），页眉就没有落脚处。做法：把 `band-top` 上移到刻度上方那段空白，或改用 `--side-mm-y` 增加纵向边距。
- 检查：渲染 `--preview 3`，看首三页页眉区域是否干净。

## 5. 左右白边太宽

`fill_pct` 由长宽比决定，不是参数能改的。三种处置：

1. 减小 `--side-mm`（4mm 是打印安全下限，再小可能被裁）。
2. 减页（`--pages` 调小），每页更宽，但用户若硬性要求页数就不能动。
3. 接受，并把白边转成页眉/页脚信息区（本技能默认做法）。

不要为了填满而让各页缩放不一致——拼起来会错位。

## 6. 拼贴后时间轴跳位 / 内容重复

- 缩放必须完全一致：只由 `sx`、`sy` 和统一 `slice_units` 决定，不要对每页单独 fit。
- 切片边界不能重叠也不能留缝：`u0 = i * (unit_w / pages)`，`u1 = u0 + unit_w / pages`，不要 round。
- 节点被切断是正常的，检查方式是看相邻两页的页边是否接得上（页脚 `接第 N 幅` 要对）。

## 7. 中文字体乱码或方框

- `pymupdf.Font(fontfile=...)` 必须给 ttf/ttc 路径，且 `fontname` 用自定义别名（脚本用 `CJR`/`CJB`），不要写 `"china-s"` 这类预留名。
- Windows 用 `C:\Windows\Fonts\msyh.ttc`；若系统只有 `simhei.ttf`，用 `--font` 指定，粗体也指向同一文件。
- 用 `font.text_length(s, size)` 算宽度做右对齐，比 `get_text_length` 准。

## 8. 文件太大

- 512 页以上或大量位图时会到几十 MB。本技能场景都是矢量，20MB 左右正常。
- 可尝试：`out.save(path, deflate=True, garbage=4, clean=True)`（脚本已默认），必要时再 `doc.subset_fonts()`。
- 不要为了压体积把矢量转成图片。

## 9. exec 环境相关
- Windows PowerShell 5.1：不能用 `&&`、`||`、`mkdir -p`，用 `;` 和 `New-Item -ItemType Directory -Force`。
- 内联长 Python 容易被判为复杂解释器调用而拒绝，一律先写 `.py` 文件再执行。
- 中文路径在终端回显可能乱码，但文件实际写入正常，以 `os.path.exists` 为准。

## 10. 阶段 A 产物问题（还没进 PDF 就错了）

- **浏览器打开一片空白**：XML 没转义。任务名里的 `&`、`<`、`>`、`"` 会截断 SVG 解析。搜一遍 `&`，除实体外全部转义。
- **箭头指向错误位置**：上墙版重算了坐标。必须复用交互版 `DATA` 的节点 `x/y`，只换渲染层。
- **某些任务排到了很早的位置**：横坐标按拓扑层级而不是 `start_str` 分桶。回到第 3 节重排。
- **同一时间列挤成一堆、连线全糊**：列内没有按 `end_ts` 排序，或边的 `y` 没排序错开。
- **打印出来只有第一屏**：上墙版残留了 `position: fixed` 工具栏或 `overflow: auto`，违反阶段衔接契约。

## 11. 配置文件与 CLI 覆盖优先级

- 命令行显式参数优先级高于 `config.json`。
- 使用 `--auto-band-json` 衔接 `probe_layout.py` 时，可通过 `band_top_pad` / `band_bottom_pad` 微调刻度胶囊留白。

## 12. 沙盘（演练）任务没有着色

- 检查 `input.columns.drill` 是否指向源表的标识列；xlsx 用表头原文（如「演练标识」），JSON 用字段名。
- 检查 `dag_layout.sandbox.enabled` 是否为 `true`，`values` 是否与单元格内容逐字一致（`沙` 与 `沙盘` 是两个值）。
- 生成后可在 HTML 里搜 `data-drill=`，确认字段已透传到节点；若没有，说明列映射未命中。
- 标签文案过长会挤压节点，`badge` 置空可只保留橙色虚线胶囊。

## 13. 图上年份与计划年份不一致（标题、日期分栏、时间轴整体错年）

- 先看源单元格：若 `开始时间` 是文本（如 `2025年12月24日 9:00`）且全表没有正确年份，就是源表年份写错，不是解析问题。用 `python -c` 打印单元格 `type()` 与 `repr()` 即可确认。
- 处理方式：在 config 设 `input.year_override: 2026`，脚本只改年份、保留月日与时刻，并打印 `[info] year_override=2026: re-dated N task(s)`。
- 若源表里同时存在多个年份且业务上确实跨年，不要用 `year_override` 一刀切；先把数据整理成标准 JSON，再逐条保留真实年份。
- 交付前用 `pymupdf` 提取全文，检查错误年份出现次数应为 0，并列出实际日期集合核对。

## 14. 图上任务数少于源表行数

- 主因是“摘要=是”的汇总行被过滤。检查数据准备阶段是否有 `continue` 跳过摘要行的逻辑，改为保留并标 `is_summary`。
- 检查 `input.columns.summary` 是否指向正确列；xlsx 用表头原文（如「摘要」），JSON 用布尔字段名。
- 标题区任务数取自实际节点数，若仍不符，用 `pymupdf` 数一下 `data-summary="1"` 或「汇总」标签出现次数，与源表摘要行数比对。
- 汇总行通常没有前置任务、也不被其他行引用，因此补回后依赖边数不变，只有节点数与画布宽度会变，需要重跑渲染与切片。
