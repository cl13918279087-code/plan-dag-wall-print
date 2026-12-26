---
name: plan-dag-wall-print
display_name: 投产计划关键任务依赖图上墙打印
description: "从投产计划/任务清单出发，编排为按开始时间严格横向错位的交互式 DAG 依赖图 HTML，再拆分为可上墙拼接打印的多页矢量 PDF，并可派生带出血的整幅单页印刷稿与《印制交稿说明》PDF/MD。V1.2.4 新增节点框形态参数（node_scale / row_gap / node_radius / node_fixed_w / band_pad_x）、名称自动换行、纵向分幅（orientation=portrait）支持。V1.2.3 在 V1.2.2 基础上新增产物形态守卫：切片形态断言（绘图对象稳定性 / 字号下限 / 禁止省略号）、单页超宽硬失败（需 --allow-shrink 显式放行）、页数按成品宽反算、跨页依赖守恒统计，并在 PDF 元数据写入 product=<n>mm 与 creator 指纹。"
author: li.chen56@gientech.com
department: BUCON
Version: V1.2.4
Usage_scope: 云端本地都能使用
---

# plan-dag-wall-print (V1.2.4)

一条参数化、契约化、可复用的流水线，覆盖 **计划 → DAG 图 → 上墙 PDF → 整幅印制交稿**。

## V1.2.4 新增（详见 CHANGELOG.md）

1. **节点框形态可调**：`dag_layout.node_scale`（字号/内边距/角标等比）、`row_gap`（列内行距）、`node_radius`（固定圆角，默认仍为胶囊 h/2）、`node_fixed_w`（所有框统一宽度，默认 null 走自适应）、`band_pad_x`（列内左右留白，默认 24）。
2. **任务名称自动换行**：名称超出框内可用宽度时逐字折行，排版区避开左侧红圈与框右缘，行数自适应并整体垂直居中；未触发换行时与旧输出等价。
3. **纵向分幅支持**：`phase_b.orientation = "portrait"` 时 `auto_pages` 按纸张短边算可用宽、`verify_pdf` 期望尺寸自动交换宽高。
4. **图例文案**：模板图例去掉「胶囊」表述，改为「橙色虚线框 / 蓝色双框」。

## V1.2.2 修复与新增（详见 CHANGELOG.md）

1. **manifest 全链路追溯**：新增 `generated_at` / `config_sha256` / `inputs` / `config` 快照 / `environment` / `task_count` / `edge_count` / `artifacts_sha256`，并新增 `--stage verify-manifest` 校验产物存在性、字节数与 SHA256。
2. **PDF 校验器补全**：`verify_pdf.py` 支持位置参数、多关键字逐页命中统计、字符数与文本越界统计、字体嵌入检测、`--out-dir` 交付目录缺失/多余校验，非法 PDF 友好报错。
3. **分幅几何一致**：`split_wall_pdf.py` 新增 `--fit-width-mm`（`页数 × 单页宽 = 成品宽`）与 `--device-widths`（不等宽分幅），输出路径非法时退出码 2。
4. **交付文档**：phase-c 额外生成 `*-印制说明.md`，并登记进 manifest。
5. **环境自检可操作化**：`doctor` 输出 `suggestions`（含 `pip install` 与浏览器/字体安装指引），依赖缺失返回码 1；`find_browser` 支持 `PLAN_DAG_BROWSER` / `CHROME_PATH` / `BROWSER_PATH`；新增 Python 3.10+ 守卫（退出码 3）。
6. **稳健性修复**：环检测改迭代式（千级单链不再 `RecursionError`）；内联 `DATA` 转义 `<`；颜色值非法/空串回退默认并告警；节点补 `<title>` 悬浮提示。

### 能力回退（必读）

- **Phase B 不再自动校验标题关键字**：只有显式传 `--expect-title` 或配置 `phase_b.header.title` 时才校验标题。
- **manifest 结构不向后兼容**：`artifacts` 由 4 条扩为全链路 10 条，`version` 为 `1.2.2`。
- **overlap 语义**：`total_width_mm` 统计核心宽度（不含重叠带），拼接总宽仍等于成品宽。

## V1.2.1 架构升级要点

1. **阶段契约收口（`manifest.json`）**：`pipeline.py` 统一记录输入哈希、阶段产物路径与元数据，降低跨阶段调度的参数漂移风险。
2. **环境与配置自检（`--stage doctor`）**：一键检测浏览器、中文字体、核心依赖库与配置合法性，适配云端与本地双栈。
3. **模块化拆分与兼容保留**：Phase A 拆分为 `io_loader.py`、`layout_engine.py`、`svg_renderer.py`、`html_packager.py`，同时保留 `build_dag_html.py` 入口兼容。
4. **配置校验与字体解析下沉**：`_config_util.py` 集中提供 `validate_config` 与跨平台 CJK 字体发现。

## V1.2.3 产物形态守卫（必读，P0/P1）

本节是硬约束，不是建议。云端与本地同名技能的产物一旦形态漂移（分阶段重排、浏览器分页、字号压缩），
在现有检查下都能“通过”，所以新增一道形态闸门。

### 唯一执行路径

```bash
python scripts/pipeline.py --config config.json --stage all
```

禁止用浏览器分页、自建 HTML、截图拼页或第三方切页工具生成同类产物。判定依据写入 PDF metadata：
`creator=plan-dag-wall-print/split_wall_pdf.py`、`subject=... product=<n>mm; edges=<n>`。
读到别的 creator 就不是本技能包的产物。

### 产物必须同时满足

1. 每页绘图对象数极差 ≤5%（同一张 SVG 切片才稳定；逐页重排必然大幅波动）。
2. 每页正文字号中位 ≥6 pt（上墙 1.5 m 阅读要求约 2 mm 字高）。
3. 任务名不得用省略号截断（`…` 计数为 0）。
4. `Σ单页成品宽 == fit_width_mm ±0.6mm`，页面尺寸不超过纸张标称值。
5. 单一连续时间轴：切点只做横向切片，不在页内重新起算时间。

### 新增开关

| 开关 | 位置 | 作用 |
| --- | --- | --- |
| `--auto-pages` / `phase_b.auto_pages` | pipeline | 页数按 `ceil(成品宽 / 单页可用宽)` 反算 |
| `phase_b.strict_verify` / `--strict` | pipeline | verify 发现问题即中断，不再只告警 |
| `phase_b.artifact_guard` | config | `drawings_spread`(0.05)、`min_font_pt`(6)、`max_cross_page_ratio` |
| `--allow-shrink` | split | 允许整幅缩小；默认关闭，超宽直接 exit 2 |

### 超宽不再静默缩小

单页切片宽超过可打印宽时，`split_wall_pdf.py` 直接失败并给出建议页数，不再自动缩放。
缩放会让拼接总宽小于标注的成品宽，属于印刷事故。

## 快速用法

```bash
# 1) 环境与配置预检
python scripts/pipeline.py --config config.json --stage doctor

# 2) 全流程执行（Phase A -> Phase B -> Phase C）
python scripts/pipeline.py --config config.json --stage all

# 3) 校验产物与 manifest 一致性
python scripts/pipeline.py --config config.json --stage verify-manifest
python scripts/verify_pdf.py out/xxx-上墙打印稿-A3-12页.pdf --pages 12 --expect-title 关键任务依赖图
```

## 详细参考

- [references/config-schema.md](references/config-schema.md)
- [references/dag-authoring.md](references/dag-authoring.md)
- [references/print-handoff.md](references/print-handoff.md)
- [references/troubleshooting.md](references/troubleshooting.md)
