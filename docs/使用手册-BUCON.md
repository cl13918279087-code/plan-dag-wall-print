# 投产计划关键任务展板规划师 (BUCON) 使用手册

**文档编号**: AGENT-BUCON-PMO-003
**版本号**: V3.0（对应技能包 plan-dag-wall-print V1.2.4）
**编制日期**: 2026-12-26
**适用范围**: A 银行核心系统改造项目 PMO 团队 · BUCON 域投产切换与上线指挥

---

## 目录
1. [Agent 简介](#1-agent-简介)
2. [核心能力概览](#2-核心能力概览)
3. [详细功能说明](#3-详细功能说明)
4. [标准作业流程](#4-标准作业流程)
5. [注意事项](#5-注意事项)
6. [版本演进与升级须知](#6-版本演进与升级须知)
7. [实测基线](#7-实测基线)

---

## 1. Agent 简介

### 1.1 定位
**投产计划关键任务展板规划师 (BUCON)** 是投产切换指挥场景的图形化编排与上墙交付专员。
它把投产计划、任务清单或已有的依赖数据，编排成**按开始时间严格横向错位**的交互式 DAG 依赖图 HTML，再按指定纸张拆分为**可上墙拼接、可贴红旗跟进进度**的多页矢量 PDF 作战展板，并可派生**带出血的整幅单页印刷稿**与《印制交稿说明》。
它不是任务清单的排版工具，而是把「谁在什么时刻做什么、卡在谁身上」直接画成能挂上墙、能开会指着说话的作战图。

### 1.2 核心职责
*   **计划数据标准化**：接入 JSON / CSV / XLSX 三类计划源，统一为 12 项标准任务字段，为编排提供干净输入。
*   **依赖关系编排**：按日期分栏、按精确开始时间（HH:MM）分列横向错位，用正交折线箭头表达前后置依赖，同日实线、跨日虚线。
*   **节点框形态可控**（V1.2.4 起）：任务框的高度、行距、圆角、统一宽度、列带留白均为可配置参数，长任务名在框内自动折行，不再挤压左侧红圈。
*   **双版本产物交付**：交互版 HTML 供投屏检索与高亮追踪，上墙版 HTML 供打印，两者共享同一份节点坐标，绝不重算。
*   **上墙印刷拆页**：探测内容带、按页数与纸张切片、矢量裁剪拼接、页眉页脚与页码衔接、中文字体内嵌，并逐页校验尺寸与墨迹；支持 A3 等纸张的**横向与纵向**分幅。
*   **产物形态闸门**（V1.2.3 起）：除尺寸墨量外，还校验「是不是同一张图的切片」——逐页绘图对象极差、正文字号中位、禁止省略号截断、成品宽反算，命中任一项即判失败。
*   **全链路可追溯**（V1.2.2 起）：每个阶段写入 `manifest.json`，记录输入哈希、配置快照、运行环境与全部产物的字节数与 SHA256，交付前可一键核验「清单、文件、哈希」三者一致。

### 1.3 与上一版手册的差异
V3.0 对应技能包 V1.2.4。相较 V2.0（对应 V1.2.2），本次手册新增：

1.  **节点框形态参数**（`dag_layout.node_scale` / `row_gap` / `node_radius` / `node_fixed_w` / `band_pad_x`）与**任务名称自动换行**，含参数表与「比例调优」操作步骤。
2.  **纵向分幅**：`phase_b.orientation = "portrait"` 生效，`auto_pages` 按纸张短边算页数、`verify_pdf` 期望尺寸按方向交换宽高。
3.  **产物形态闸门**（V1.2.3 引入）：`artifact_guard` 三项断言、`--auto-pages` 页数反算、单页超宽硬失败（`exit 2`，`--allow-shrink` 显式放行）、`verify_pdf` 四项新开关、`edge_coverage.json` 跨页依赖占比、PDF metadata 指纹。
4.  **V1.2.3 / V1.2.4 的修复口径**与三条**行为变更**（超宽不再自动缩小、`--auto-pages` 自动纠正页数、`strict_verify` 默认关闭）。
5.  **实测基线**换为 2026-12-26 的 15 页 A3 纵向版（4140.20 × 371.09 mm，11.16:1）。

---

## 2. 核心能力概览

本 Agent 内置 1 个技能包 `plan-dag-wall-print`（V1.2.4），由 **13 个 Python 模块**（8 个可独立执行入口 + 5 个公共模块）、1 份参数模板与 4 份技术参考文档组成，划分为 5 大职能域。

### 2.1 输入、参数与自检（3 项 + 4 份参考）
| 技能名称 (Skill ID) | 功能描述 |
| :--- | :--- |
| **config.example.json**<br>(参数配置模板) | 覆盖 `project` / `input` / `dag_layout` / `wall_print_html` / `phase_b` / `print` / `verify` / `output` 八段，含列名映射、纸张页数、节点框形态（`node_scale` / `row_gap` / `node_radius` / `node_fixed_w` / `band_pad_x`）、红旗样式、页眉页脚模板、印制交稿参数；`version` 字段为 `1.2.4`。 |
| **_config_util.py**<br>(公共配置模块) | 配置读取与合并（CLI 显式参数优先）、`validate_config` 结构校验、颜色值递归校验 `validate_colors`、跨平台 CJK 字体发现、Python 3.10+ 版本守卫 `require_python()`。 |
| **pipeline.py --stage doctor**<br>(环境自检) | 一次性检测 Python 版本、浏览器、中文字体、`pymupdf`/`reportlab`/`openpyxl` 与配置合法性；输出单一 JSON 报告（含 `version`、`suggestions`、`missing_dependencies`），依赖缺失返回码 1。 |
| **references/**<br>(技术参考 4 份) | `config-schema.md`（字段全表）、`dag-authoring.md`（编排规则）、`print-handoff.md`（交稿口径）、`troubleshooting.md`（故障排查）。 |

### 2.2 阶段 A：依赖图编排（5 项）
| 技能名称 (Skill ID) | 功能描述 |
| :--- | :--- |
| **io_loader.py**<br>(数据装载) | 读取 JSON / CSV / XLSX，按 `columns` 映射为 12 项标准字段，解析 `YYYY-MM-DD HH:MM` 时间，处理 `year_override` 与缺失工时回退。 |
| **layout_engine.py**<br>(排布引擎) | 按日期分栏、按 HH:MM 分桶横向错位计算节点坐标与画布尺寸；支持 `node_scale` / `row_gap` / `node_fixed_w` / `band_pad_x`；环检测为**显式栈迭代**，千级单链不再 `RecursionError`。 |
| **svg_renderer.py**<br>(矢量渲染) | 输出节点框（圆角或胶囊）、正交依赖箭头、日期底纹与红旗标记位；名称超宽时**逐字折行**并整块垂直居中；颜色统一走 `safe_color` 兜底，节点带 `<title>` 悬浮提示。 |
| **html_packager.py**<br>(HTML 打包) | 生成交互版与上墙版 HTML，内联 `const DATA` 的 JSON 将 `<` 转义为 `\u003c`，避免 `</script>` 提前闭合。 |
| **build_dag_html.py**<br>(阶段 A 门面) | 保留单一入口，内部组合上述四模块；参数与 V1.1.x 一致，并接入 Python 版本守卫。 |

### 2.3 阶段 B：上墙 PDF 生产（4 项）
| 技能名称 (Skill ID) | 功能描述 |
| :--- | :--- |
| **render_html_pdf.py**<br>(整页渲染器) | 调用本地 Chrome / Edge 无头打印，把上墙版 HTML 渲染为单页巨型矢量 PDF，输出页宽页高供后续换算；`find_browser` 支持 `PLAN_DAG_BROWSER` / `CHROME_PATH` / `BROWSER_PATH` 环境变量覆盖。 |
| **probe_layout.py**<br>(内容带探测器) | 扫描整页 PDF 墨迹行，定位有效内容带上下边界，支持 `--top-pad` / `--bottom-pad` 微调。 |
| **split_wall_pdf.py**<br>(切片拼接器) | 按页数或页宽清单把整页等分/不等分切片，矢量 `clip` 逐带搬运，叠加页眉页脚页码与接缝提示；`--fit-width-mm` 锁成品宽、`--device-widths` 不等宽分幅；**单页超宽硬失败 `exit 2`** 并建议页数（`--allow-shrink` 显式放行）；单页切片高度必须 ≤ 页面净高。 |
| **verify_pdf.py**<br>(成品校验器) | 校验页数、单页尺寸（按 `orientation` 交换宽高）、墨迹、字符数与越界、字体嵌入、交付目录缺失/多余；V1.2.3 起新增四项开关 `--expect-drawings-stable` / `--min-font-pt` / `--forbid-ellipsis` / `--expect-product-width`（+`--product-tol`，默认 0.6 mm）；以 `RESULT: OK` 作为放行口径。 |

### 2.4 阶段 C：整幅印制交稿（2 项）
| 技能名称 (Skill ID) | 功能描述 |
| :--- | :--- |
| **make_print_master.py**<br>(整幅印刷稿) | 从整页 PDF 派生带四边出血（默认 3 mm）的整幅单页印刷稿，写 PDF metadata，并做语义标记与年份自检；单页超 14400 pt（约 5080 mm）时 `exit 3`；写入失败返回码 2。 |
| **make_print_spec.py**<br>(印制交稿说明) | 生成 A4《印制交稿说明》PDF：成品/出血尺寸、分幅约束、材质工艺、任务/依赖/汇总/沙盘统计、联系人回签栏；可选输出分幅对照表（`--device-widths`）。 |

### 2.5 流水线与交付契约（2 项）
| 技能名称 (Skill ID) | 功能描述 |
| :--- | :--- |
| **pipeline.py**<br>(一键流水线) | `--stage` 支持 `doctor` / `phase-a` / `phase-b` / `phase-c` / `verify-manifest` / `all`；`--pages` / `--paper` / `--auto-pages` / `--browser` 可临时覆盖；`auto_pages` 按纸张可打印宽（纵向取短边）反算页数；`run_cmd` 在子阶段失败时回显末 12 行诊断而非裸 traceback。 |
| **manifest.json + edge_coverage.json**<br>(阶段契约) | `manifest.json` 记录 `generated_at`、`config_sha256`、`inputs`、`config` 快照、`environment`、`task_count`、`edge_count`、`canvas_w`、`output`、`artifacts` 与 `artifacts_sha256`；`edge_coverage.json` 记录 `edges` / `cross_page` / `cross_ratio`，跨页占比超过 `max_cross_page_ratio` 则报错。 |

---

## 3. 详细功能说明

### 3.1 计划接入与数据标准化
**适用场景**：投产方案定稿后首次出图、任务清单格式不统一、字段缺失需回退、跨年模板年份写错。
**操作指令示例**：
*   *“用《投产任务清单》里‘切换方案’这张表生成依赖图，列名按 编号=code、计划开始=start、前置任务=preds 映射。”*
*   *“源表年份还是模板里的旧年份，用 year_override 只改年份，保留月日和时刻，并把重定的日期条数报给我。”*
*   *“检查前置依赖里有没有指向不存在任务的悬空引用，先出告警清单，别默默丢掉。”*

### 3.2 时间轴错位与依赖连线编排
**适用场景**：切换窗口跨多日、同一时刻任务密集、需要看清关键路径卡点、依赖存在环或倒挂。
**操作指令示例**：
*   *“这份三天切换计划按开始时间严格横向错位排，跨日依赖用虚线，不要按拓扑层级分列。”*
*   *“17:30 这一列有十几个任务，按结束时间排开，连线的出入点错开，别糊成一片。”*
*   *“前置依赖成环的任务单独列出来给我确认，不要自行删除，也不要因为链太长报错退出。”*

### 3.3 交互版与上墙版 HTML
**适用场景**：投产指挥室投屏检索、打印前确认版面、版本迭代对比。
**操作指令示例**：
*   *“出一版投屏用的交互图，能按任务编号搜索，鼠标悬停能看到任务名、部门和时间。”*
*   *“上墙版横幅写项目名和 12/24–12/27 的日期跨度，图例说明左侧红圈怎么贴旗打钩。”*
*   *“这一版另存为 v2，不要覆盖昨天那版，我要两版并排比。”*

### 3.4 节点框形态调优与任务名自动换行（V1.2.4 新增）
**适用场景**：整幅过窄过长（如 23:1）需要把宽高比压到 10–12:1；任务名称过长被挤压或压住左侧红圈；希望所有任务框统一宽、统一圆角、留出列间空白。

**参数说明（均在 `dag_layout` 段，缺省即保持旧行为，零回归）**：

| 参数 | 默认值 | 作用 | 调大后的效果 |
| :--- | :--- | :--- | :--- |
| `node_scale` | `1.0` | 字号、内边距、文本宽度估算、角标与红圈等比缩放 | 框内文字更大更清晰，框本身尺寸不变 |
| `row_gap` | `18` | 同列相邻节点的垂直间距 | 列更高 → 整幅更高 |
| `node_radius` | `null` | 固定圆角；`null` 时沿用 `h/2` 胶囊 | 数值越小越方正（如 16） |
| `node_fixed_w` | `null` | 所有节点框统一宽度；`null` 时按文本自适应并夹在 `node_min_w` / `node_max_w` 之间 | 数值越大留白越多 → 整幅更宽 |
| `band_pad_x` | `24` | 日期列带内左右留白 | 列更宽 → 整幅更宽 |

**任务名称自动换行**：名称超过框内可用宽时，渲染器从「红圈右缘 + 间隙」到「框右缘 − 内边距」这一区间逐字折行，行数自适应（示例中 26 字拆 2 行、44 字拆 3 行），整块（编号行 + 名称行 + 时间行）在框内垂直居中；行距为 `13 × node_scale`；单行情形与旧版逐像素一致。

**比例调优经验（实测）**：
1.  **高度只由 `node_h` 与 `row_gap` 决定**，宽度由列宽（`node_fixed_w` / `node_min_w` / `node_max_w` / `col_gap_x`）与 `day_gap_x`、`band_pad_x` 决定；两者互不干扰，所以要改比例就分头调。
2.  **宽度对 `node_scale` / `node_max_w` 极不敏感**（列宽多由文本 need 与 `node_min_w` 决定），收窄整幅要动 `node_fixed_w`、`col_gap_x`、`day_gap_x`、`band_pad_x`。
3.  **页面高度锁死内容带高度**：A3 纵向约 380 mm、A3 横向约 263 mm、A1 横向约 552 mm；成品高超过净高时 `split_wall_pdf.py` 直接 `exit 2`。
4.  **宽高不能等比同放**（比例不变），达标要靠「保高收宽」或「保宽增高」。

**操作指令示例**：
*   *“整幅太长了，把宽高比压到 10–12:1，用 A3 纵向分幅，任务框统一 240 宽、圆角 16、列带左右各留 38。”*
*   *“任务名太长压到红圈了，让它在框里自动换行，最多三行，别加省略号。”*
*   *“框与列线之间、相邻框之间都要留空隙，不要贴边。”*
*   *“所有任务框统一成一个尺寸，别再长一截短一截。”*

### 3.5 多页矢量 PDF 切片与拼接（含纵向分幅）
**适用场景**：A3 横向 / 纵向分幅喷绘上墙、会议室长条展板、需要页码衔接的拼接稿、按设备幅宽不等宽分段。
**操作指令示例**：
*   *“按 A3 横向切 12 页，页脚写清接第几幅，首尾页标起点和终点。”*
*   *“按 A3 纵向切，页数自动算，拼接总宽必须等于 4140 mm。”*
*   *“拼接后总宽必须等于成品宽，用 fit-width-mm 锁住，别让每页累积误差。”*
*   *“印厂只有 1500 和 1050 两种幅宽，按这两档不等宽分段，各段之间留 10 mm 重叠。”*
*   *“中文字体渲染成方框了，用系统黑体重新切片，正文字体和粗体都要指定。”*

**纵向分幅要点（V1.2.4）**：
1.  `phase_b.orientation` 支持 `landscape`（默认）/ `portrait`；纵向时输出页为 297×420 mm（A3）。
2.  `pages: 2, auto_pages: true` 时，脚本按**纸张短边**（A3 纵向 297 − 2×4 = 289 mm）反算页数：`ceil(成品宽 / 289)`，日志会打印 `[info] auto pages N -> M`。
3.  `verify_pdf` 的期望尺寸会按方向交换宽高（纵向 `297x420`），不再逐页报尺寸不符。
4.  单页切片高度不得超过页面净高（A3 纵向约 380 mm），否则 `exit 2`。

### 3.6 成品校验与交付放行
**适用场景**：交付前放行、拼接风险确认、向上汇报印刷指标、交付目录完整性审计、确认「是不是同一张图的切片」。
**操作指令示例**：
*   *“切完跑一遍校验，把页数、单页实际尺寸、字符数、越界页数、字体嵌入情况一起报给我。”*
*   *“校验时显式要求页面上必须有‘新一代信贷系统’这个标题，逐页统计命中数。”*
*   *“顺手审一下交付目录，有没有清单里没登记的多余文件，或者登记了却找不到的。”*
*   *“确认每页绘图对象数量一致、正文不小于 6pt、没有省略号截断任务名。”*
*   *“先出前 3 页预览，我确认页眉没压字、接缝对得上，再全量出。”*

**V1.2.3 起的形态闸门口径**：
1.  `--expect-drawings-stable`：逐页绘图对象数极差 ≤ 5%。
2.  `--min-font-pt`：正文 span 字号中位 ≥ 6.0 pt。
3.  `--forbid-ellipsis`：全页禁止出现 `…` 截断。
4.  `--expect-product-width <mm>`：按成品宽核对（容差 `--product-tol`，默认 0.6 mm）。
5.  跨页依赖守恒：`edge_coverage.json` 记录 `cross_page / cross_ratio`，超过 `max_cross_page_ratio` 报错。

### 3.7 整幅印刷稿与交稿说明（阶段 C）
**适用场景**：交印厂一次成型喷绘、需要出血与对位重叠约束、需要书面交稿口径。
**操作指令示例**：
*   *“出一版含 3 mm 出血的整幅单页稿，成品尺寸不许变，出血只是画布外扩。”*
*   *“交稿说明里写清段间 10 mm 重叠、切割线落在列间空白带，段数由印厂按设备定，不要我方预设。”*
*   *“另外给我一份 Markdown 版的印制说明，我要贴进投产周报。”*

### 3.8 全链路追溯与环境自检
**适用场景**：多轮改版后核对交付件是否同一批次、换机器复现、交付审计。
**操作指令示例**：
*   *“先跑 doctor，把浏览器、字体、依赖库和配置合法性一次性体检，缺什么直接给安装建议。”*
*   *“跑 verify-manifest，逐个核对产物字节数和 SHA256，有问题把差异项列出来。”*
*   *“这批交付件是哪次运行产出的？把生成时间、配置哈希、任务数和边数报给我。”*

### 3.9 异常处置与稳健性表现
**适用场景**：数据脏、路径非法、子阶段中断、颜色配置写错、参数配得离谱。
**行为约定**：
*   悬空前置、时间倒挂、重复 `uid`、结束早于开始一律以 `[warn]` 告警并计入汇报，不静默丢弃任务；悬空依赖不画箭头，避免出现无源头连线。
*   输出路径含 Windows 保留字符或目录不可写时，返回码 2 并给出中文提示，不抛裸 traceback。
*   子阶段失败时回显子进程 `stdout` / `stderr` 末 12 行，便于定位是哪一页、哪一段出错。
*   颜色值非法（如 `#ZZZ`、空串）在配置期告警并回退默认色，渲染期再次兜底，不会输出 `fill=""` 的空属性。
*   单页超宽不再自动缩小：页数不够时 `split_wall_pdf.py` 返回码 2 并提示建议页数；确需缩小须显式传 `--allow-shrink`（会在报告中标 `shrunk`）。
*   参数边界：`node_scale=0` 兜底回 1.0；但 `node_fixed_w` 显式给小（如 80）不做下限兜底、`node_radius` 给负数会原样写进 SVG —— 详见第 5 章第 11–12 条。

---

## 4. 标准作业流程 (SOP)

### 4.1 投产计划上墙全流程（一键）
1.  **配置准备**：复制 `assets/config.example.json` 为项目 `config.json`，改 `project`（名称/前缀/副标题）、`input`（数据源与列名映射）、`phase_b`（页数/纸张/横纵向/`auto_pages`）、`dag_layout`（节点框形态、红旗、沙盘、汇总样式）与 `print`（出血、`spec.task_count` 等交稿参数）。
2.  **环境自检**：`python scripts/pipeline.py --config config.json --stage doctor`，要求返回码 0、`missing_dependencies` 为空、`config_errors` 为空；核对 `version` 为 `1.2.4`；有 `suggestions` 时按其建议安装依赖或指定浏览器路径（`PLAN_DAG_BROWSER` / `CHROME_PATH` / `BROWSER_PATH`）。
3.  **数据预检**：确认数据源可读、列映射与表头一致、时间格式为 `YYYY-MM-DD HH:MM`；缺失时间按 `default_dur_minutes`（默认 30 分钟）回退并记录；悬空前置依赖列入告警清单。
4.  **一键执行**：`python scripts/pipeline.py --config config.json --stage all`，依次产出交互版 HTML、上墙版 HTML、整页 PDF、分幅 PDF、整幅印刷稿、交稿说明 PDF 与《印制说明.md》，并写 `manifest.json` 与 `edge_coverage.json`。
5.  **契约核验**：`python scripts/pipeline.py --config config.json --stage verify-manifest`，要求 `[verify-manifest] N artifacts, 0 problem(s)`。
6.  **成品质检**：`verify_pdf.py` 返回 `RESULT: OK`；核对页数、drawings 极差、字号中位、省略号计数、成品宽、字体嵌入；再看预览首页与相邻接缝页的页眉、页码与接缝。
7.  **交付汇报**：成品命名 `{prefix}-上墙打印稿-{PAPER}-{N}页.pdf`，汇报页数、单页实际内容尺寸、整幅成品尺寸与宽高比、填充率、drawings 极差、字号中位、跨页依赖占比、字体嵌入数、换行节点数、异常依赖与缺失字段清单。

### 4.2 比例调优三步法（V1.2.4 推荐做法）
1.  **定纸型与方向**：先确定要 A3 横向、A3 纵向还是 A1，用「纸张净高」框住成品高（`node_h` + `row_gap` 决定的列高）。
2.  **算目标宽**：按 10–12:1 得到目标宽区间，再反推列宽：优先调 `node_fixed_w`、`col_gap_x`、`day_gap_x`、`band_pad_x`（`node_scale` / `node_max_w` 对总宽影响极小，不要指望它们）。
3.  **跑一键复核**：`pipeline --stage all` → 看 `verify_pdf` 的 `RESULT`、drawings 极差、字号中位、省略号，以及「换行节点数 / 越界行数」；若报「某页文本块超出页面 3 mm」，说明切缝正好穿过长文本块，换一组参数（微调 `day_gap_x` / `col_gap_x` / `band_pad_x`）让切缝错开即可。

### 4.3 分阶段调试与切片调优
1.  **单出阶段 A**：`build_dag_html.py --config config.json`，先确认图面本身正确（节点数、边数、换行节点数）。
2.  **检查 HTML 契约**：`viewBox` 只有一处、`@page` 尺寸与画布 `mm = px*25.4/96` 一致、全文搜不到 `position: fixed`、内联 JSON 中 `<` 已转义为 `\u003c`。
3.  **整页渲染**：`render_html_pdf.py --html <上墙版html> --out <整页.pdf> --json render.json`，确认 `page_count == 1` 且 `page_w_mm` 与画布换算一致。
4.  **探测内容带**：`probe_layout.py --pdf <整页pdf> --unit-h <节点带高> --json band.json`，读 `ink rows` 与 `band`；页眉压字就上移 `--top-pad`，缺底边就加大 `--bottom-pad`。
5.  **切片与校验**：`split_wall_pdf.py --src <整页pdf> --out <成品.pdf> --auto-band-json band.json --fit-width-mm <成品宽>` 后接 `verify_pdf.py`；字体问题用 `--font` 与 `--font-bold` **同时**指定。
6.  **几何核对**：读切片 JSON 的 `content_mm_pages` / `total_width_mm` / `scale_pt_per_unit`，确认 `页数 × content_w = fit_width_mm`，且各页之间比例一致（不应出现逐页递增的宽度）。

### 4.4 常用命令清单
| 目的 | 命令 |
| :--- | :--- |
| 环境与配置体检 | `pipeline.py --config config.json --stage doctor` |
| 只出两份 HTML | `pipeline.py --config config.json --stage phase-a` |
| 自动页数出分幅 PDF | `pipeline.py --config config.json --stage phase-b --auto-pages` |
| 只出分幅 PDF（手写页数） | `pipeline.py --config config.json --stage phase-b --pages 15 --paper A3` |
| 只出整幅稿与交稿说明 | `pipeline.py --config config.json --stage phase-c` |
| 核验产物哈希 | `pipeline.py --config config.json --stage verify-manifest` |
| 校验分幅成品（横向） | `verify_pdf.py out/A3-15页.pdf --pages 15 --size 420x297 --expect-title 新一代信贷系统 --json v.json` |
| 校验分幅成品（纵向） | `verify_pdf.py out/A3-15页.pdf --pages 15 --size 297x420 --expect-drawings-stable --min-font-pt 6 --forbid-ellipsis --json v.json` |
| 审计交付目录 | `verify_pdf.py out/A3-15页.pdf --out-dir out --manifest work/manifest.json` |
| 不等宽分幅 | `split_wall_pdf.py --src big.pdf --out out.pdf --device-widths 1500,1050 --fit-width-mm 4140.2` |
| 显式放行缩小（慎用） | `split_wall_pdf.py ... --allow-shrink` |

---

## 5. 注意事项

1.  **数据安全**：投产计划含行方切换窗口、系统归属与操作人信息，属敏感数据；请勿把原始计划文件与成品展板发往未经批准的外部群组或第三方平台。
2.  **权限边界**：
    *   Agent 负责**编排与出图**（生成依赖图、切片上墙稿、执行校验、列异常告警）。
    *   Agent **不代替**决策（如最终确认切换窗口、批准任务增删、认定关键路径结论）。
    *   图面编排规则调整（如是否按拓扑分层、宽高比目标）须由投产指挥负责人确认后再改，Agent 不擅自更改编排口径。
3.  **环境依赖**：需本地 Python **3.10+**（低版本入口直接退出码 3）、Chrome 或 Edge（无头打印为 PDF）、`pymupdf`（切片与校验）、`reportlab` 与 `openpyxl`（阶段 C 与源表读取）。缺浏览器时只能交付两份 HTML，**不得声称已产出 PDF**；macOS 上字体建议同时给 `--font` 与 `--font-bold`，否则可能因字体对未命中而中断。
4.  **规格不擅改**：不为了提高填充率擅自修改用户指定的纸张与目标页数；宽高比、留白造成的合理现象应如实说明，并提供可选参数交由用户拍板。
5.  **异常只告警不静默**：悬空前置依赖、时间倒挂、重复 `uid`、结束早于开始，一律列入告警清单并在汇报中说明，不静默丢弃任务；悬空依赖不生成箭头，汇报中需说明被丢弃的条数与涉及的标识号数量。
6.  **版本不覆盖**：改版递增 `-v2` / `-v3` 文件名，保留上一版供对比；覆盖历史交付件前须经用户确认。
7.  **标题校验需显式开启**（V1.2.2 能力回退）：`verify_pdf.py` 不再隐式推导标题关键字，需要校验就显式传 `--expect-title`（可重复或逗号分隔），或在配置中写明 `phase_b.header.title`。
8.  **manifest 结构不向后兼容**（V1.2.2 能力回退）：`artifacts` 由 4 条扩为 10 条全链路产物，`version` 随包号（V1.2.4 为 `1.2.4`）；外部脚本若硬编码键数量或键名，升级时须同步调整。
9.  **overlap 语义**（V1.2.2 能力回退）：`--overlap-units` 在 `--fit-width-mm` 模式下叠加在页内容框左右两侧，`total_width_mm` 只统计核心宽度（不含重叠带），拼接总宽仍等于成品宽。
10. **单页超宽不再自动缩小**（V1.2.3 行为变更）：页数偏小会直接 `exit 2`，日志给出建议页数；改 `phase_b.auto_pages=true` 或手工把 `pages` 调够。确需缩小只能显式 `--allow-shrink`，且报告会标 `shrunk`，拼接总宽会小于标注成品宽。
11. **`node_h` 偏小时多行名称会越出框底**（V1.2.4 已知轻微缺陷，验收用例 TC-O-006）：示例默认 `node_h=54` 时，2 行名称的整块（含时间行）会越出框底 5 单位、3 行越出 18 单位；`node_h ≥ 100`（本次实测用 118）时正常。**建议出图把 `node_h` 设在 100 以上**，名称才会安全折行并垂直居中。
12. **两个参数边界**：`node_fixed_w` 显式给小（如 80）不会兜底到 `node_min_w`，名称会被拆成很多行、需要相应加大 `node_h`，建议 `node_fixed_w ≥ 150`；`node_radius` 给负值会原样写进 SVG（浏览器按 0 渲染），请使用 `0` 或正数。
13. **不要用 LibreOffice 做校验辅助**：本技能包的校验基于 `pymupdf` 直读，无需 Office 或 LibreOffice；在本机启动 headless 转换会锁文件导致后续写入 `PermissionError`。

---

## 6. 版本演进与升级须知

| 技能包版本 | 手册版本 | 关键变化 | 升级动作 |
| :--- | :--- | :--- | :--- |
| V1.1.1 | V1.0 | 7 个脚本、4 大职能域；阶段 A 单文件、阶段 B 四脚本 | 基线 |
| V1.1.5 | V1.0 | 新增阶段 C：整幅印刷稿 + 交稿说明；新增 `print` 配置段 | 补 `print` 段 |
| V1.2.1 | — | `manifest.json` 阶段契约、`--stage doctor`、阶段 A 四模块拆分、配置校验与字体解析下沉 | 调用方改读 manifest；阶段 A 入口不变 |
| V1.2.2 | V2.0 | manifest 全链路追溯 + `verify-manifest`；`verify_pdf` 扩容；`--fit-width-mm` / `--device-widths`；设备分段 PDF；《印制说明.md》；doctor 可操作化；3 类稳健性修复；3 条能力回退 | 见 6.1 |
| V1.2.3 | — | 产物形态闸门 `artifact_guard`；`--auto-pages` 页数反算；单页超宽硬失败；`verify_pdf` 四项开关；`edge_coverage.json`；PDF metadata 指纹；5 项修复 | 见 6.2 |
| V1.2.4 | V3.0 | 节点框形态 5 参数（`node_scale` / `row_gap` / `node_radius` / `node_fixed_w` / `band_pad_x`）；名称自动折行；纵向分幅（`orientation=portrait`）与两处方向缺陷修复；示例配置版本与图例文案修订 | 见 6.2 |

### 6.1 从 V1.1.x 升级到 V1.2.2 的检查清单
1.  确认运行环境 Python 3.10+，否则入口直接退出码 3。
2.  先跑 `--stage doctor`，按 `suggestions` 补齐依赖或设置浏览器环境变量。
3.  若外部脚本读取 `manifest.json`，把 `artifacts` 的读取方式改为按 `artifacts_sha256` 逐项取值，不要依赖固定键数。
4.  若此前依赖 `verify_pdf.py` 自动校验标题，改为显式传 `--expect-title`。
5.  若此前拼接总宽存在累积偏差，加 `--fit-width-mm <成品宽>` 锁定；需要不等宽分幅时改用 `--device-widths`。
6.  交付物清单增加《印制说明.md》，归档时一并留存。

### 6.2 从 V1.2.2 升级到 V1.2.4 的检查清单
1.  **页数改自动**：`phase_b.auto_pages` 设为 `true`（或命令行加 `--auto-pages`），让页数按成品宽 / 可打印宽反算；旧配置里手写偏小的 `pages` 现在会直接 `exit 2` 而不是静默缩小。
2.  **必过四项形态校验**：交付前用 `verify_pdf.py` 的 `--expect-drawings-stable` / `--min-font-pt 6` / `--forbid-ellipsis` / `--expect-product-width <mm>` 一并核对；`strict_verify` 默认仍为 `false`，开启前先清掉已知边缘告警。
3.  **纵向分幅改法**：`phase_b.orientation` 设 `"portrait"`，`pages` 交给 `auto_pages`；`verify_pdf` 的期望尺寸会按方向交换（纵向 `297x420`）。
4.  **节点框形态按需配置**：需要统一框宽设 `node_fixed_w`（建议 ≥150），需要更清晰的字设 `node_scale`，需要方正圆角设 `node_radius`，需要放宽行距设 `row_gap`，需要列带留白设 `band_pad_x`；不改这些键时输出与 V1.2.2 完全一致。
5.  **`node_h` 设为 100 以上**，避免多行名称越出框底（第 5 章第 11 条）。
6.  **图例文案变更**：模板图例已改为「同日实线 / 跨日虚线 / 左侧红圈贴红旗标记进度 / 橙色虚线框为沙盘演练 / 蓝色双框为摘要汇总」，不再出现「胶囊」字样；自定义过 `head.legend` 的项目请同步核对。
7.  **新产物 `edge_coverage.json`**：归档时连同 `manifest.json`、`verify.json` 一并留存；`cross_ratio` 偏高说明切片把大量依赖切到跨页，需向使用方说明。

### 6.3 V1.2.3 的三条行为变更（务必传达到使用方）
1.  **单页超宽不再自动缩小**：旧配置因页数偏小被静默缩放的产物，现在会失败（`exit 2`，提示建议页数）。
2.  **`--pages` 小于所需页数时 `--auto-pages` 自动纠正**，日志打印 `[info] auto pages N -> M`。
3.  **`strict_verify` 默认 `false`**：保持向后兼容；开启前先清掉已知边缘告警（如切缝处孤立文字块超框）。

---

## 7. 实测基线

以下数据来自 2026-12-26 用 V1.2.4 对《新一代信贷系统建设项目-投产演练分时计划-演练（下午）-关键任务》的实际运行（Windows 10.26300 + Chrome + Python 3.12.10），可作为验收与回归的参照值。

| 项目 | 实测值 |
| :--- | :--- |
| 源表 | `任务_表1`，91 行（含表头），22 列 |
| 任务数 / 依赖边 | 90 条任务（含 3 汇总项、4 沙盘演练）/ 110 条有效依赖 |
| 时间跨度 | 2026-12-24 09:00 → 2026-12-27 16:30（4 天） |
| 节点框形态 | `node_h=118`、`row_gap=54`、`node_scale=1.0`、`node_radius=16`、`node_fixed_w=240`、`col_gap_x=44`、`day_gap_x=44`、`band_pad_x=38` |
| 画布 | 15,648 × 1,402 units |
| 成品尺寸 | 4140.20 × 371.09 mm（宽高比 11.16:1，落在 10–12:1） |
| 整幅含出血 | 4146.2 × 377.1 mm（3 mm 出血，11,753 × 1,069 pt，在 14,400 pt 上限内） |
| 分幅 | 15 页 A3 纵向（297×420 mm），单页内容 276.01 × 328.85 mm，拼接总宽 4140.20 mm（偏差 0.00 mm），填充率 72.8% |
| 形态闸门 | 逐页 drawings 633（极差 0.0%）；正文字号中位 7.6 pt；省略号 0；名称换行节点 40 个、越界行 0 |
| 跨页依赖 | 跨页 58 条（52.7%） |
| 字体嵌入 | 分幅稿 60/60，整幅稿 2/2 |
| 校验结果 | `RESULT: OK \| fonts embedded 60/60` |
| 契约核验 | `[verify-manifest] 10 artifacts, 0 problem(s)`；manifest `version=1.2.4`，10 项产物 10 项哈希 |
| 悬空前置 | 91 条引用指向表外任务，已告警并按契约不画箭头 |

---

*本手册依据技能包 plan-dag-wall-print V1.2.4 的实际执行验证结果编制（2026-12-26 针对性验收 58 条用例 57 通过 / 1 项轻微缺陷跟踪，全量回归 367 条 363 通过 / 4 待确认 / 0 失败，同日真实投产数据全链路出图 15 页 A3 纵向），后续随技能包版本迭代更新。*