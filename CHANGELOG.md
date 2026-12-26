# CHANGELOG

本文件记录 `plan-dag-wall-print` 技能包的能力变更、修复与**能力回退**。

## V1.2.4（2026-12-26）节点框形态与纵向分幅

需求来源：整车幅 4499×201mm（约 23:1）过于狭长，需要在不改变「横向时间轴 + 列内垂直堆叠 + 严格错位」布局的前提下，可调关键任务框的长宽比例与留白；分幅需支持 A3 横向 / 纵向。

### 新增能力

1. **节点框形态参数**（`dag_layout`）：
   - `node_scale`（默认 1.0）：字号、内边距、文本宽度估算、角标与红圈等比缩放。
   - `row_gap`（默认 18）：列内相邻节点的垂直间距。
   - `node_radius`（默认 null）：固定圆角；null 时沿用 `h/2` 胶囊。
   - `node_fixed_w`（默认 null）：所有节点框统一宽度；null 时按文本自适应并夹在 `node_min_w` / `node_max_w`。
   - `band_pad_x`（默认 24）：日期列带内左右留白。
   默认值与原行为一致，未配置时输出不变。
2. **任务名称自动换行**：`svg_renderer` 在名称超宽时逐字折行，排版区为「红圈右缘 + 左右边距」到「框右缘」，行数自适应，整块垂直居中；单行情形与旧版逐像素一致。
3. **纵向分幅**：`phase_b.orientation = "portrait"` 生效——`pipeline.auto_pages` 按纸张短边计算可用宽（A3→297mm），`verify_pdf` 的期望页尺寸交换宽高。

### 修复

1. `pipeline.auto_pages` 忽略 `orientation`，纵向时按长边算页数，导致 `split_wall_pdf` 报「切片放不进页面」`exit 2`。
2. `verify_pdf` 期望页面尺寸写死横向（如 A3 固定 420×297），纵向产物逐页报尺寸不符。
3. `assets/config.example.json` 版本字段滞留在 1.2.1，示例 `legend` / `legend_text` 仍写「胶囊」。

### 模板文案调整

- 图例改为：`图例：同日实线 / 跨日虚线 / 左侧红圈贴红旗标记进度 / 橙色虚线框为沙盘演练 / 蓝色双框为摘要汇总`。
- 说明行改为：`实线：同日依赖 ｜ 虚线：跨日依赖 ｜ 左侧红圈：贴红旗/打钩标记进度 ｜ 橙色虚线框：沙盘演练任务 ｜ 蓝色双框：摘要汇总项 ｜ 建议按矢量等比放大喷绘`。

## V1.2.3（2026-12-24）产物形态闸门

修复来源：同一技能包在云端与本地交付出了两种不同产品形态（云端 11 页“分阶段重排展板” vs 本地 12 页“单张超宽图切片”），而旧版校验两者都判通过。根因是旧校验只看尺寸、墨量与占位符，不看“是不是同一张图的切片”。

### 新增能力（P0）

1. **产物形态断言**（`artifact_guard`）：每页绘图对象数极差 ≤5%、正文南号中位 ≥6 pt、禁止省略号截断任务名。
2. **页数反算**（`--auto-pages` / `phase_b.auto_pages`）：用 `ceil(成品宽 / 单页可打印宽)` 取代手写页数，避免“页数不够→整幅缩小”。
3. **超宽硬失败**：`split_wall_pdf.py` 单页切片超过可打印宽时 `exit 2` 并建议页数；新增 `--allow-shrink` 显式放行。
4. **SKILL.md 硬条款**：唯一执行路径 + 产物五项验收 + `creator` / `subject` 指纹。

### 新增能力（P1）

5. **verify_pdf.py 四项新检查**：`--expect-drawings-stable`、`--min-font-pt`、`--forbid-ellipsis`、`--expect-product-width`（+`--product-tol`，默认 0.6 mm）。
6. **跨页依赖守恒**：切片报告写 `cut_units`，pipeline 算跨页依赖占比写 `edge_coverage.json`；超过 `max_cross_page_ratio` 则报错。
7. **PDF metadata 指纹**：`subject` 写 `product=<n>mm; edges=<n>`，`creator` 写 `plan-dag-wall-print/split_wall_pdf.py`。

### 修复

1. `split_wall_pdf.py` 的 PDF `title` 未过 `fmt()`，导致标题字面残留 `{project_name}`。
2. `guard_manifest` / `verify_manifest` 会把每次重写的 `verify_json` / `probe_json` / `meta_json` 当成被篡改而阻塞重跑；现列入 `VOLATILE_ARTIFACTS` 跳过。
3. manifest 的 `split_pages` 未考虑 `device_widths` 长度会导致页数不一致。
4. Type3 字体被误判为“未嵌入”（Type3 字形轮廓就存在文件里），修正后不再产生 1000+ 条误告警。
5. `pipeline.py` 的 `doctor` 输出与 manifest 的 `version` 常量仍为 `1.2.2`，与 `SKILL.md` 的 V1.2.3 不一致，易被当成旧版；现已统一为 `1.2.3`。

### 行为变更（需注意）

1. 单页超宽不再自动缩小。旧配置里因页数偏小而被静默缩放的产物，现在会直接失败。
2. `--pages` 小于所需页数时，`--auto-pages` 会自动纠正而不是报错。
3. `strict_verify` 默认仍为 `false`，保持向后兼容；开启前请先清掉已知边缘告警（如切点处孤立文字块超框）。

## V1.2.2（2026-12-22）稳健性与可追溯性修复

修复来源：V1.2.1 验收测试 367 条用例中 36 条失败所归并的 8 类缺陷（D1–D8）。

### 新增能力

1. **manifest 全链路追溯**（D2）
   - 新增 `generated_at`（带时区）、`config_sha256`、`inputs`（`tasks` / `config` / `config_path`）。
   - 新增 `config` 配置快照、`environment`（Python / 平台 / pymupdf / reportlab / openpyxl / 浏览器）。
   - 新增 `task_count` / `edge_count` / `canvas_w`，以及 `output`（纸型、页数、出血）。
   - `artifacts` 改为登记全链路产物（含 `dag_html`、`wall_pdf`、`print_master_pdf`、`print_spec_pdf`、`print_note_md`、`verify_json`），并新增 `artifacts_sha256`（路径 + 字节数 + SHA256）。
   - 新增 `pipeline.py --stage verify-manifest`：逐项校验产物存在性、字节数与 SHA256，并报告 out 目录多余文件。
2. **PDF 校验器能力补全**（D3，`verify_pdf.py`）
   - 支持位置参数 `verify_pdf.py <out.pdf> [<title>]`。
   - 非法 PDF / 文件不存在改为友好报错 + `RESULT: ISSUES:`，不再抛裸 traceback。
   - `--expect-title` 支持重复传入或逗号分隔多关键字，并输出每关键字逐页命中统计。
   - 新增字符数统计（逐页 + 合计）、文本块越界（overflow）统计与 `--overflow-mm` 容差。
   - 新增字体嵌入检测：未嵌入字体以 `[warn]` 报出，`RESULT` 行附 `fonts embedded x/y`。
   - 新增 `--out-dir` / `--expect-files` / `--manifest`：校验交付目录的缺失与多余文件。
   - `--json` 输出扩展：`chars`/`char_total`/`overflow`/`overflow_pages`/`fonts`/`fonts_non_embedded`/`title_hits`/`out_dir`。
3. **分幅几何一致性**（D7，`split_wall_pdf.py`）
   - 新增 `--fit-width-mm`：以成品宽反推缩放比，保证 `页数 × 单页内容宽 = 整幅成品宽`（12 页由累积 4944.0mm 偏差收敛到 4493.01mm）。
   - 新增 `--device-widths W1,W2,...`：按宽度比例分配 unit 区间，支持不等宽分幅；与 `--pages` 冲突时报错。
   - 输出 JSON 新增 `content_mm_pages` / `total_width_mm` / `fit_width_mm` / `device_widths_mm` / `scale_pt_per_unit`。
   - 输出路径含 Windows 保留字符或不可写时返回退出码 2 并给出中文提示，不再抛裸 traceback。
4. **交付文档补齐**（D8）
   - `pipeline.py --stage phase-c` 新增生成 `*-印制说明.md`（成品/出血尺寸、分幅页数、拼接与打印说明、产物清单），并登记进 manifest。
5. **环境自检可操作化**（D4）
   - `doctor` 报告新增 `suggestions` / `missing_dependencies` / `python_ok` / `browser_error`；任一依赖缺失或缺少字体/浏览器时返回码改为 1，并在 stderr 输出中英文 `[doctor] action:` 建议（含 `pip install ...`）。
   - `render_html_pdf.find_browser` 支持 `PLAN_DAG_BROWSER` / `CHROME_PATH` / `BROWSER_PATH` 环境变量覆盖，失败时列出全部候选路径与安装指引。
   - 新增 Python 3.10+ 版本守卫 `require_python()`（`_config_util`），`pipeline.py` 与 `build_dag_html.py` 入口均已接线，低版本返回退出码 3。
6. **配置颜色校验**（D5）
   - `_config_util.validate_colors` 递归扫描颜色键，非法值（如 `#ZZZ`、空串）在配置期告警并回退默认色。
   - `svg_renderer` 渲染期统一走 `safe_color` 兜底，空串不再透传为 `fill=""`。

### 修复

- **D1** `layout_engine` 环检测由递归三色 DFS 改为显式栈迭代实现，单链千级任务不再触发 `RecursionError`。
- **D6** `html_packager` 内联 `const DATA` 的 JSON 将 `<` 转义为 `\u003c`，避免 `</script>` 提前闭合（结构性 XSS 隐患）。
- 任务节点 `<g class="node">` 内新增 `<title>` 悬浮提示（编号 / 名称 / 部门 / 时间）。

7. **设备分段 PDF**（`pipeline.py`）
   - `print.device_widths_mm`（或 `segments.device_widths`）非空时，自动按每个设备幅宽把整幅稿水平切成 N 段单页 PDF，命名 `{prefix}{vtag}-分段-{宽度}mm-{段数}段.pdf`，供外协分段输出。
   - 同一幅宽清单同时透传给 `make_print_spec.py --device-widths`，说明书中的分幅对照表与实际切段保持一致。
8. **阶段错误可观测**（`pipeline.py`）
   - `run_cmd` 统一捕获子阶段失败，回显子进程 `stdout`/`stderr` 末 12 行后以子进程退出码结束进程，不再抛裸 `CalledProcessError` traceback。
   - capture 模式下成功时也回显子进程 `stderr`，`[warn]` 消息不再被吞掉。
9. **写入失败友好报错**
   - `make_print_master.py`：输出目录不可创建 / 文件不可写 / 预览图写入失败时输出 `[error] cannot write ...` 与排查提示，返回码 2；预览失败不再中断主稿产出。
   - `pipeline.py`：`out_dir` / `work_dir` 创建失败时输出 `[error] cannot create ...`，返回码 2。

### 能力回退（重要）

1. **Phase B 不再自动校验标题关键字**：`verify_pdf.py` 仅在显式传入 `--expect-title`（或配置 `phase_b.header.title`）时校验标题；未传则跳过，不再隐式推导后逐页强制断言。需要标题校验的调用方请显式传参或在配置中写明 `phase_b.header.title`。
2. **overlap 语义为「贴边重叠带」**：`--overlap-units` 在 `--fit-width-mm` 模式下叠加在页内容框左右两侧，`total_width_mm` 统计核心宽度（不含重叠带），拼接总宽仍等于成品宽。
3. **manifest 结构升级不向后兼容**：`artifacts` 键集合由 4 条扩为全链路 10 条，读取方若硬编码键数量或键名需同步调整；`version` 字段由 `1.2.1` 变为 `1.2.2`。

### 兼容性说明

- 命令行参数全部向后兼容（`--pdf` / `--pages` 仍可用，位置参数为新增用法）。
- 未传 `--fit-width-mm` 时保留旧几何（`content_w = min(avail_w, avail_h*aspect)`），行为与 V1.2.1 一致。
- `split_wall_pdf.py` 未传 `--fit-width-mm` 且能从整幅稿读取页面宽时，默认以成品宽为拼接总宽；`unit_w` / `unit_h` 缺失时按源页尺寸推导并 `[warn]` 提示，不再静默错算。

## V1.2.1

- 引入 `manifest.json` 阶段契约、`--stage doctor`、`validate_config` 下沉、Phase A 四模块拆分、配置样例补齐。详见 `V1.2.1-升级说明`。