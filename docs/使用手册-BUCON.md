# 投产计划关键任务展板规划师 (BUCON) 使用手册

**文档编号**: AGENT-BUCON-PMO-003
**版本号**: V2.1（对应技能包 plan-dag-wall-print V1.2.3）
**编制日期**: 2026-12-24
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
*   **双版本产物交付**：交互版 HTML 供投屏检索与高亮追踪，上墙版 HTML 供打印，两者共享同一份节点坐标，绝不重算。
*   **上墙印刷拆页**：探测内容带、按页数与纸张切片、矢量裁剪拼接、页眉页脚与页码衔接、中文字体内嵌，并逐页校验尺寸与墨迹。
*   **全链路可追溯**（V1.2.2 起）：每个阶段写入 `manifest.json`，记录输入哈希、配置快照、运行环境与全部产物的字节数与 SHA256，交付前可一键核验「清单、文件、哈希」三者一致。
*   **产物形态闸门**（V1.2.3 起）：不再只看尺寸与墨量，而是断言「这是同一张图切出来的」——每页绘图对象数极差 ≤5%、正文字号中位 ≥6 pt、任务名不得用省略号截断、单页成品宽累加等于锁定值。形态一旦漂移（逐页重排、浏览器分页、字号压缩），直接判失败。

### 1.3 与上一版手册的差异
V2.1 对应技能包 V1.2.3。相较 V2.0（对应 V1.2.2），本次新增：**产物形态闸门**（四项形态断言 + `artifact_guard` 配置）、页数按成品宽反算 `--auto-pages`、单页超宽硬失败 `exit 2` 与 `--allow-shrink` 显式放行、跨页依赖守恒统计与 `edge_coverage.json`、`phase_b.strict_verify` 严格模式、PDF 元数据成品宽指纹 `product=<n>mm`；并修复了 manifest 把运行期日志当篡改而锁死重跑、`split_pages` 未计入 `device_widths`、Type3 字体误判、版本常量不一致四类缺陷。

---

## 2. 核心能力概览

本 Agent 内置 1 个技能包 `plan-dag-wall-print`（V1.2.3），由 **13 个 Python 模块**（8 个可独立执行入口 + 5 个公共模块）、1 份参数模板与 4 份技术参考文档组成，划分为 5 大职能域。

### 2.1 输入、参数与自检（3 项 + 4 份参考）
| 技能名称 (Skill ID) | 功能描述 |
| :--- | :--- |
| **config.example.json**<br>(参数配置模板) | 覆盖 `project` / `input` / `dag_layout` / `wall_print_html` / `phase_b` / `print` / `verify` / `output` 八段，含列名映射、纸张页数、红旗样式、页眉页脚模板、印制交稿参数。 |
| **_config_util.py**<br>(公共配置模块) | 配置读取与合并（CLI 显式参数优先）、`validate_config` 结构校验、颜色值递归校验 `validate_colors`、跨平台 CJK 字体发现、Python 3.10+ 版本守卫 `require_python()`。 |
| **pipeline.py --stage doctor**<br>(环境自检) | 一次性检测 Python 版本、浏览器、中文字体、`pymupdf`/`reportlab`/`openpyxl` 与配置合法性；输出单一 JSON 报告，含 `suggestions` 与 `missing_dependencies`，依赖缺失返回码 1。 |
| **references/**<br>(技术参考 4 份) | `config-schema.md`（字段全表）、`dag-authoring.md`（编排规则）、`print-handoff.md`（交稿口径）、`troubleshooting.md`（故障排查）。 |

### 2.2 阶段 A：依赖图编排（5 项）
| 技能名称 (Skill ID) | 功能描述 |
| :--- | :--- |
| **io_loader.py**<br>(数据装载) | 读取 JSON / CSV / XLSX，按 `columns` 映射为 12 项标准字段，解析 `YYYY-MM-DD HH:MM` 时间，处理 `year_override` 与缺失工时回退。 |
| **layout_engine.py**<br>(排布引擎) | 按日期分栏、按 HH:MM 分桶横向错位计算节点坐标与画布尺寸；环检测改为**显式栈迭代**，千级单链不再 `RecursionError`。 |
| **svg_renderer.py**<br>(矢量渲染) | 输出节点胶囊、正交依赖箭头、日期底纹与红旗标记位；颜色统一走 `safe_color` 兜底，节点带 `<title>` 悬浮提示。 |
| **html_packager.py**<br>(HTML 打包) | 生成交互版与上墙版 HTML，内联 `const DATA` 的 JSON 将 `<` 转义为 `\u003c`，避免 `</script>` 提前闭合。 |
| **build_dag_html.py**<br>(阶段 A 门面) | 保留单一入口，内部组合上述四模块；参数与 V1.1.x 一致，并接入 Python 版本守卫。 |

### 2.3 阶段 B：上墙 PDF 生产（4 项）
| 技能名称 (Skill ID) | 功能描述 |
| :--- | :--- |
| **render_html_pdf.py**<br>(整页渲染器) | 调用本地 Chrome / Edge 无头打印，把上墙版 HTML 渲染为单页巨型矢量 PDF，输出页宽页高供后续换算；`find_browser` 支持 `PLAN_DAG_BROWSER` / `CHROME_PATH` / `BROWSER_PATH` 环境变量覆盖。 |
| **probe_layout.py**<br>(内容带探测器) | 扫描整页 PDF 墨迹行，定位有效内容带上下边界，支持 `--top-pad` / `--bottom-pad` 微调。 |
| **split_wall_pdf.py**<br>(切片拼接器) | 按页数或页宽清单把整页等分/不等分切片，矢量 `clip` 逐带搬运，叠加页眉页脚页码与接缝提示；`--fit-width-mm`（页数×单页内容宽 = 成品宽）与 `--device-widths`（不等宽分幅）；V1.2.3 起单页超宽**直接 exit 2** 并给出建议页数，需缩放须显式加 `--allow-shrink`；切片报告写 `product_width_mm` / `cut_units` / `shrunk`，PDF 元数据写 `product=<n>mm` 与 `creator` 指纹。 |
| **verify_pdf.py**<br>(成品校验器) | 校验页数、单页尺寸公差、墨迹覆盖率、字符数与文本越界、字体嵌入，并可审计交付目录缺失/多余文件；V1.2.3 新增四项形态断言：`--expect-drawings-stable`、`--min-font-pt`、`--forbid-ellipsis`、`--expect-product-width`（+`--product-tol`）。以 `RESULT: OK` 作为放行口径。 |

### 2.4 阶段 C：整幅印制交稿（2 项）
| 技能名称 (Skill ID) | 功能描述 |
| :--- | :--- |
| **make_print_master.py**<br>(整幅印刷稿) | 从整页 PDF 派生带四边出血（默认 3 mm）的整幅单页印刷稿，写 PDF metadata，并做语义标记与年份自检；写入失败统一返回码 2。 |
| **make_print_spec.py**<br>(印制交稿说明) | 生成 A4《印制交稿说明》PDF：成品/出血尺寸、分幅约束、材质工艺、任务/依赖/汇总/沙盘统计、联系人回签栏；可选输出分幅对照表。 |

### 2.5 流水线与交付契约（2 项）
| 技能名称 (Skill ID) | 功能描述 |
| :--- | :--- |
| **pipeline.py**<br>(一键流水线) | `--stage` 支持 `doctor` / `phase-a` / `phase-b` / `phase-c` / `verify-manifest` / `all`；`--pages` / `--paper` / `--browser` 可临时覆盖；V1.2.3 新增 `--auto-pages`（页数按成品宽反算）、`--strict` / `phase_b.strict_verify`（校验不通过即中断）、`--allow-shrink` 透传；`run_cmd` 在子阶段失败时回显末 12 行诊断而非裸 traceback。 |
| **manifest.json**<br>(阶段契约) | 记录 `generated_at`、`config_sha256`、`inputs`、`config` 快照、`environment`、`task_count`、`edge_count`、`canvas_w`、`output`、`artifacts` 与 `artifacts_sha256`（10 条全链路产物）；`version` 与 `SKILL.md` 版本对齐（V1.2.3 起为 `1.2.3`）。 |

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

### 3.4 多页矢量 PDF 切片与拼接
**适用场景**：A3 横向分幅喷绘上墙、会议室长条展板、需要页码衔接的拼接稿、按设备幅宽不等宽分段。
**操作指令示例**：
*   *“按 A3 横向切 12 页，页脚写清接第几幅，首尾页标起点和终点。”*
*   *“拼接后总宽必须等于 4493 mm，用 fit-width-mm 锁住，别让每页累积误差把总宽顶到 4900 多。”*
*   *“印厂只有 1500 和 1050 两种幅宽，按这两档不等宽分段，各段之间留 10 mm 重叠。”*
*   *“中文字体渲染成方框了，用系统黑体重新切片，正文字体和粗体都要指定。”*

### 3.5 成品校验与交付放行
**适用场景**：交付前放行、拼接风险确认、向上汇报印刷指标、交付目录完整性审计。
**操作指令示例**：
*   *“切完跑一遍校验，把页数、单页实际尺寸、字符数、越界页数、字体嵌入情况一起报给我。”*
*   *“校验时显式要求页面上必须有‘新一代信贷系统’这个标题，逐页统计命中数。”*
*   *“顺手审一下交付目录，有没有清单里没登记的多余文件，或者登记了却找不到的。”*
*   *“先出前 3 页预览，我确认页眉没压字、接缝对得上，再全量出。”*

### 3.6 整幅印刷稿与交稿说明（阶段 C）
**适用场景**：交印厂一次成型喷绘、需要出血与对位重叠约束、需要书面交稿口径。
**操作指令示例**：
*   *“出一版含 3 mm 出血的整幅单页稿，成品尺寸不许变，出血只是画布外扩。”*
*   *“交稿说明里写清段间 10 mm 重叠、切割线落在列间空白带，段数由印厂按设备定，不要我方预设。”*
*   *“另外给我一份 Markdown 版的印制说明，我要贴进投产周报。”*

### 3.7 全链路追溯与环境自检
**适用场景**：多轮改版后核对交付件是否同一批次、换机器复现、交付审计。
**操作指令示例**：
*   *“先跑 doctor，把浏览器、字体、依赖库和配置合法性一次性体检，缺什么直接给安装建议。”*
*   *“跑 verify-manifest，逐个核对产物字节数和 SHA256，有问题把差异项列出来。”*
*   *“这批交付件是哪次运行产出的？把生成时间、配置哈希、任务数和边数报给我。”*

### 3.8 异常处置与稳健性表现
**适用场景**：数据脏、路径非法、子阶段中断、颜色配置写错。
**行为约定**：
*   悬空前置、时间倒挂、重复 `uid`、结束早于开始一律以 `[warn]` 告警并计入汇报，不静默丢弃任务；悬空依赖不画箭头，避免出现无源头连线。
*   输出路径含 Windows 保留字符或目录不可写时，返回码 2 并给出中文提示，不抛裸 traceback。
*   子阶段失败时回显子进程 `stdout` / `stderr` 末 12 行，便于定位是哪一页、哪一段出错。
*   颜色值非法（如 `#ZZZ`、空串）在配置期告警并回退默认色，渲染期再次兜底，不会输出 `fill=""` 的空属性。
---

### 3.9 产物形态闸门与跨页依赖检查（V1.2.3）

**适用场景**：交付前确认成品确实是同一张图的切片、排除「看着像但其实是重排版」的假交付、核对跨页依赖是否被切断丢弃。
**为什么需要**：同一技能包在云端与本地曾产出两种产品形态——云端 11 页「分阶段重排展板」、本地 12 页「单张超宽图切片」。旧校验只看页数、尺寸、墨量与占位符，两者都判 `RESULT: OK`。差异只在形态上：页内重新起算时间轴、任务名被省略号截断、正文压到 4 pt。
**判定口径**：
*   每页绘图对象数极差 ≤5%（`drawings_spread`，默认 0.05）。同一张 SVG 切片时每页图形数几乎相同；逐页重排必然大幅波动。
*   每页正文字号中位 ≥6 pt（`min_font_pt`），上墙 1.5 m 阅读约需 2 mm 字高。
*   任务名不得用省略号截断：`…` 计数必须为 0。
*   各页成品宽累加等于锁定值 ±0.6 mm，页面尺寸不超过纸张标称值。
*   跨页依赖占比只记录不拦截，除非配置了 `max_cross_page_ratio`。切片会切断连线（实测 110 条边中 54 条跨页，占 49.1%），这是正常现象；重排版则会把这些边静默丢弃，两者不能混为一谈。

**操作指令示例**：
*   *“校验时把形态断言全打开，绘图对象数不稳定、字号低于 6 pt、有省略号截断，任一项命中就判失败。”*
*   *“这份 PDF 是不是同一张图切的？把每页绘图对象数和字号中位数打出来给我看。”*
*   *“跨页依赖有多少条被切断？把占比和 edge_coverage.json 一起给我。”*

---


## 4. 标准作业流程 (SOP)

### 4.1 投产计划上墙全流程（一键）
1.  **配置准备**：复制 `assets/config.example.json` 为项目 `config.json`，改 `project`（名称/前缀/副标题）、`input`（数据源与列名映射）、`phase_b`（页数/纸张/横纵向）、`dag_layout`（红旗、沙盘、汇总样式）与 `print`（出血、`spec.task_count` 等交稿参数）。
2.  **环境自检**：`python scripts/pipeline.py --config config.json --stage doctor`，要求返回码 0、`missing_dependencies` 为空、`config_errors` 为空；有 `suggestions` 时按其建议安装依赖或指定浏览器路径（`PLAN_DAG_BROWSER` / `CHROME_PATH` / `BROWSER_PATH`）。
3.  **数据预检**：确认数据源可读、列映射与表头一致、时间格式为 `YYYY-MM-DD HH:MM`；缺失时间按 `default_dur_minutes`（默认 30 分钟）回退并记录；悬空前置依赖列入告警清单。
4.  **一键执行**：`python scripts/pipeline.py --config config.json --stage all`，依次产出交互版 HTML、上墙版 HTML、整页 PDF、分幅 PDF、整幅印刷稿、交稿说明 PDF 与《印制说明.md》，并写 `manifest.json`。
5.  **契约核验**：`python scripts/pipeline.py --config config.json --stage verify-manifest`，要求 `[verify-manifest] N artifacts, 0 problem(s)`。
6.  **成品质检**：`verify_pdf.py` 返回 `RESULT: OK`；再看预览首页与相邻接缝页的页眉、页码与接缝。
7.  **交付汇报**：成品命名 `{prefix}-上墙打印稿-{PAPER}-{N}页.pdf`，汇报页数、单页实际内容尺寸、填充率、内容带范围、字符数、字体嵌入数、异常依赖与缺失字段清单。

### 4.2 分阶段调试与切片调优
1.  **单出阶段 A**：`build_dag_html.py --config config.json`，先确认图面本身正确。
2.  **检查 HTML 契约**：`viewBox` 只有一处、`@page` 尺寸与画布 `mm = px*25.4/96` 一致、全文搜不到 `position: fixed`、内联 JSON 中 `<` 已转义为 `\u003c`。
3.  **整页渲染**：`render_html_pdf.py --html <上墙版html> --out <整页.pdf> --json render.json`，确认 `page_count == 1` 且 `page_w_mm` 与画布换算一致。
4.  **探测内容带**：`probe_layout.py --pdf <整页pdf> --unit-h <节点带高> --json band.json`，读 `ink rows` 与 `band`；页眉压字就上移 `--top-pad`，缺底边就加大 `--bottom-pad`。
5.  **切片与校验**：`split_wall_pdf.py --src <整页pdf> --out <成品.pdf> --auto-band-json band.json --fit-width-mm <成品宽>` 后接 `verify_pdf.py`；字体问题用 `--font` 与 `--font-bold` **同时**指定。
6.  **几何核对**：读切片 JSON 的 `content_mm_pages` / `total_width_mm` / `scale_pt_per_unit`，确认 `页数 × content_w = fit_width_mm`，且 12 页之间比例一致（不应出现逐页递增的宽度）。

### 4.3 常用命令清单
| 目的 | 命令 |
| :--- | :--- |
| 环境与配置体检 | `pipeline.py --config config.json --stage doctor` |
| 只出两份 HTML | `pipeline.py --config config.json --stage phase-a` |
| 只出分幅 PDF | `pipeline.py --config config.json --stage phase-b --pages 12 --paper A3` |
| 只出整幅稿与交稿说明 | `pipeline.py --config config.json --stage phase-c` |
| 核验产物哈希 | `pipeline.py --config config.json --stage verify-manifest` |
| 校验分幅成品 | `verify_pdf.py out/A3-12页.pdf --pages 12 --expect-title 新一代信贷系统 --json v.json` |
| 审计交付目录 | `verify_pdf.py out/A3-12页.pdf --out-dir out --manifest work/manifest.json` |
| 不等宽分幅 | `split_wall_pdf.py --src big.pdf --out out.pdf --device-widths 1500,1050 --fit-width-mm 4493.01` |
| 页数自动反算 | `pipeline.py --config config.json --stage phase-b --auto-pages --paper A3` |
| 严格校验（失败即中断） | `pipeline.py --config config.json --stage phase-b --strict` |
| 形态断言校验 | `verify_pdf.py out/A3.pdf --pages 12 --expect-drawings-stable 0.05 --min-font-pt 6 --forbid-ellipsis --expect-product-width 4596.3` |

---

## 5. 注意事项

1.  **数据安全**：投产计划含行方切换窗口、系统归属与操作人信息，属敏感数据；请勿把原始计划文件与成品展板发往未经批准的外部群组或第三方平台。
2.  **权限边界**：
    *   Agent 负责**编排与出图**（生成依赖图、切片上墙稿、执行校验、列异常告警）。
    *   Agent **不代替**决策（如最终确认切换窗口、批准任务增删、认定关键路径结论）。
    *   图面编排规则调整（如是否按拓扑分层）须由投产指挥负责人确认后再改，Agent 不擅自更改编排口径。
3.  **环境依赖**：需本地 Python **3.10+**（低版本入口直接退出码 3）、Chrome 或 Edge（无头打印为 PDF）、`pymupdf`（切片与校验）、`reportlab` 与 `openpyxl`（阶段 C 与源表读取）。缺浏览器时只能交付两份 HTML，**不得声称已产出 PDF**；macOS 上字体建议同时给 `--font` 与 `--font-bold`，否则可能因字体对未命中而中断。
4.  **规格不擅改**：不为了提高填充率擅自修改用户指定的纸张（如 A3 横向）与目标页数；长宽比造成的合理留白应如实说明，并提供可选方案交由用户拍板。A3 横向装 195 mm 内容带时页面填充率约 48%，属纸张长宽比决定的正常现象，不建议为「填满」而放大字号或改变纸张。
5.  **异常只告警不静默**：悬空前置依赖、时间倒挂、重复 `uid`、结束早于开始，一律列入告警清单并在汇报中说明，不静默丢弃任务；悬空依赖不生成箭头，汇报中需说明被丢弃的条数与涉及的标识号数量。
6.  **版本不覆盖**：改版递增 `-v2` / `-v3` 文件名，保留上一版供对比；覆盖历史交付件前须经用户确认。
7.  **标题校验需显式开启**（V1.2.2 能力回退）：`verify_pdf.py` 不再隐式推导标题关键字，需要校验就显式传 `--expect-title`（可重复或逗号分隔），或在配置中写明 `phase_b.header.title`。
8.  **manifest 结构不向后兼容**（V1.2.2 能力回退，V1.2.3 沿用）：`artifacts` 由 4 条扩为 10 条全链路产物；`version` 字段随技能包版本对齐，V1.2.2 时期为 `1.2.2`、V1.2.3 起为 `1.2.3`。外部脚本若硬编码键数量、键名或版本号，升级时须同步调整。
9.  **overlap 语义**（V1.2.2 能力回退）：`--overlap-units` 在 `--fit-width-mm` 模式下叠加在页内容框左右两侧，`total_width_mm` 只统计核心宽度（不含重叠带），拼接总宽仍等于成品宽。
10. **不要用 LibreOffice 做校验辅助**：本技能包的校验基于 `pymupdf` 直读，无需 Office 或 LibreOffice；在本机启动 headless 转换会锁文件导致后续写入 `PermissionError`。

11. **超宽不再静默缩小**（V1.2.3 行为变更）：单页切片宽超过可打印宽时 `split_wall_pdf.py` 直接 `exit 2` 并给出建议页数。缩放会让拼接总宽小于标注成品宽，属印刷事故；确需缩小必须显式加 `--allow-shrink`，切片报告会记录 `shrunk` 字段留痕。
12. **旧 PDF 无法通过成品宽校验**（V1.2.3）：`--expect-product-width` 读的是 PDF 元数据里的 `product=<n>mm`，V1.2.3 之前生成的 PDF 没有该字段，会一律判失败，需用新版 `split_wall_pdf.py` 重新生成。
13. **严格模式默认关闭**（V1.2.3）：`phase_b.strict_verify` 默认 `false`，校验发现问题只告警不中断。开启前请先清掉已知且已接受的边缘告警（例如切点处的孤立文字块），否则正常产物也会被拦。

---

## 6. 版本演进与升级须知

| 技能包版本 | 手册版本 | 关键变化 | 升级动作 |
| :--- | :--- | :--- | :--- |
| V1.1.1 | V1.0 | 7 个脚本、4 大职能域；阶段 A 单文件、阶段 B 四脚本 | 基线 |
| V1.1.5 | V1.0 | 新增阶段 C：整幅印刷稿 + 交稿说明；新增 `print` 配置段 | 补 `print` 段 |
| V1.2.1 | — | `manifest.json` 阶段契约、`--stage doctor`、阶段 A 四模块拆分、配置校验与字体解析下沉 | 调用方改读 manifest；阶段 A 入口不变 |
| V1.2.2 | V2.0 | manifest 全链路追溯 + `verify-manifest`；`verify_pdf` 扩容；`--fit-width-mm` / `--device-widths`；设备分段 PDF；《印制说明.md》；doctor 可操作化；3 类稳健性修复；3 条能力回退 | 见下方清单 |
| V1.2.3 | V2.1 | 产物形态闸门（四项形态断言 + `artifact_guard`）；`--auto-pages` 页数按成品宽反算；单页超宽 `exit 2` + `--allow-shrink`；跨页依赖守恒 `edge_coverage.json`；`strict_verify` 严格模式；PDF 元数据写 `product=<n>mm` 与 `creator` 指纹；修复 manifest 锁死重跑、`split_pages` 未计 `device_widths`、Type3 字体误判、版本常量不一致 | 见 6.3 清单 |

### 6.1 从 V1.1.x 升级到 V1.2.x 的检查清单
1.  确认运行环境 Python 3.10+，否则入口直接退出码 3。
2.  先跑 `--stage doctor`，按 `suggestions` 补齐依赖或设置浏览器环境变量。
3.  若外部脚本读取 `manifest.json`，把 `artifacts` 的读取方式改为按 `artifacts_sha256` 逐项取值，不要依赖固定键数。
4.  若此前依赖 `verify_pdf.py` 自动校验标题，改为显式传 `--expect-title`。
5.  若此前拼接总宽存在累积偏差，加 `--fit-width-mm <成品宽>` 锁定；需要不等宽分幅时改用 `--device-widths`。
6.  交付物清单增加《印制说明.md》，归档时一并留存。
7.  **（V1.2.3）重跑一次既有项目的成品校验**：新校验器默认不开启形态断言，但一旦开启，旧 PDF 会因缺少 `product=<n>mm` 元数据被判失败；需要校验成品宽时，用新版脚本重新切片。
8.  **（V1.2.3）不要依赖「超宽自动缩小」**：此前页数配小会被静默缩放，现在直接失败。若历史配置的 `pages` 偏小，改用 `auto_pages: true` 让页数按成品宽反算。

### 6.2 三条能力回退（务必传达到使用方）
1.  **Phase B 不再自动校验标题关键字**：只有显式传 `--expect-title` 或配置 `phase_b.header.title` 时才校验。
2.  **manifest 结构不向后兼容**：`artifacts` 由 4 条扩为 10 条全链路产物；`version` 随技能包对齐（V1.2.2 时期 `1.2.2`，V1.2.3 起 `1.2.3`）。
3.  **overlap 语义**：`total_width_mm` 统计核心宽度（不含重叠带），拼接总宽仍等于成品宽。

---

### 6.3 从 V1.2.2 升级到 V1.2.3 的变更清单

**新增开关**
*   `phase_b.auto_pages` / `--auto-pages`：页数按 `ceil(成品宽 / 单页可打印宽)` 反算，手写的 `pages` 只作初始参考。
*   `phase_b.strict_verify` / `--strict`：`verify_pdf.py` 返回非 0 时由告警改为中断。
*   `phase_b.allow_shrink` / `--allow-shrink`：显式放行整幅缩小，默认禁止。
*   `phase_b.artifact_guard`：`enabled`、`drawings_spread`（0.05）、`min_font_pt`（6.0）、`max_cross_page_ratio`（可选）。

**行为变更**
1.  单页超宽不再自动缩小，直接 `exit 2` 并打印建议页数。
2.  `--pages` 小于所需页数时，`--auto-pages` 会纠正并打印 `auto pages A -> B`。
3.  `pipeline.py` 的 `doctor` 输出与 `manifest.json` 的 `version` 统一为 `1.2.3`，外部脚本若判断版本号需同步。

**必须留意的修复**
1.  `guard_manifest` 曾把每次重写的 `verify_json` / `probe_json` / `meta_json` 当成被篡改，导致上一阶段失败后重跑被自己的日志锁死；现列入 `VOLATILE_ARTIFACTS` 跳过。
2.  `manifest` 的 `split_pages` 未考虑 `device_widths` 长度，会出现页数不一致。
3.  Type3 字体曾被误判为「未嵌入」，产生上千条误告警；现按字形内嵌处理。

---

---

## 7. 实测基线

以下数据来自 2026-12-24 对《新一代信贷系统建设项目-投产演练分时计划-演练_20261218（下午）》的实际运行（Windows 10.26300 + Chrome 156 + Python 3.12.10），可作为验收与回归的参照值。

| 项目 | 实测值 |
| :--- | :--- |
| 源表 | `任务_表1`，91 行（含表头），22 列 |
| 任务数 / 依赖边 | 90 条任务（含 3 汇总项、4 沙盘演练）/ 110 条有效依赖 |
| 时间跨度 | 2026-12-24 09:00 → 2026-12-27 16:30（4 天） |
| 画布 | 17,372 × 750 units（1 unit = 0.75 pt） |
| 整页尺寸 | 4596.30 × 198.63 mm（13,028.88 × 563.04 pt） |
| 整幅含出血 | 4602.30 × 204.63 mm（3 mm 出血） |
| 分幅 | 12 页 A3 横向，单页内容约 383 mm，拼接总宽 4596.30 mm，填充率约 49.6% |
| 字体嵌入 | 分幅稿 48/48（48 个子集全部内嵌） |
| 校验结果 | 分幅稿 `RESULT: OK`；绘图对象数恒 633（极差 0%）、字号中位 7.6–7.9 pt、省略号 0 处、成品宽 4596.30 mm 匹配 |
| 契约核验 | `[manifest] 6 artifacts hashed`（phase-b 阶段产物） |
| 悬空前置 | 82 条引用指向表外任务（里程碑 7–11、770–776、1439–1461 等），已告警并按契约不画箭头 |
| 跨页依赖 | 110 条边中 54 条被页边界切断（49.1%），切片固有，已写入 `edge_coverage.json` |
| 形态对照 | 云端 11 页「分阶段重排展板」：绘图对象 25–200（极差 87.5%）、字号 4.0–4.8 pt、省略号 178 处 → 新版校验判失败 |

---

*本手册依据技能包 plan-dag-wall-print V1.2.3 的实际执行验证结果编制（2026-12-22 全量回归 367 条用例、363 通过；2026-12-23 与 2026-12-24 两轮真实投产数据全链路出图与形态回归），后续随技能包版本迭代更新。*