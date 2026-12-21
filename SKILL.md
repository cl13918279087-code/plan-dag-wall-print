---
name: plan-dag-wall-print
display_name: 投产计划关键任务依赖图上墙打印
description: "从投产计划/任务清单出发，编排为按开始时间严格横向错位的交互式 DAG 依赖图 HTML，再拆分为可上墙拼接打印的多页矢量 PDF，并可派生带出血的整幅单页印刷稿与《印制交稿说明》PDF。支持统一 JSON 参数配置、多格式输入（JSON/CSV/XLSX）、红旗进度标记样式定制、自动内容带探测与拼接搭接。"
author: li.chen56@gientech.com
department: BUCON
Version: V1.1.5
Usage_scope: 云端本地都能使用
---

# plan-dag-wall-print (V1.1.5)

一条参数化流水线，三个阶段：**计划 → DAG 图 → 上墙 PDF → 整幅印制交稿**。

> V1.1.2 变更：新增演练/沙盘任务着色（`input.columns.drill` + `dag_layout.sandbox`）；节点宽度改按渲染文本估算（CJK 10.4px / ASCII 5.6px），长任务名不再溢出胶囊；明确里程碑 7/8/9/10 等表外前置不补入图（详见 references/dag-authoring.md）。
>
> V1.1.3 变更：新增 `input.year_override`，源表时间文本年份写错时只校正年份、保留月日时刻，避免标题、日期分栏、时间轴整体错年。
>
> V1.1.4 变更：**摘要（汇总）项不再丢弃**。新增 `input.columns.summary` 与 `dag_layout.summary`，汇总项作为真实节点参与布局，用深蓝双框胶囊 + 右上角“汇总”标签区分；标题区自动追加“（含 N 汇总项）”，任务总数与源表行数一致。
>
> V1.1.5 变更：**新增 Phase C 整幅印制交稿**。`scripts/make_print_master.py` 把整页渲染结果加四边出血，产出印厂直印的单页矢量 PDF（含尺寸上限、纯矢量、零丢字自检）；`scripts/make_print_spec.py` 按实际尺寸生成《印制交稿说明》PDF（成品/出血、文件属性、材料工艺、字高、分幅方案、交稿清单、核对清单）；新增 `config.print` 段与 [references/print-handoff.md](references/print-handoff.md) 全流程口径。

```text
投产计划 (JSON/CSV/XLSX) + config.json
  │  Phase A (scripts/build_dag_html.py)
  ▼
{prefix}-dag.html          交互版（搜索/缩放/高亮/Tooltip）
{prefix}-wall_print.html   上墙版（单一 <svg> + @page）
  │  Phase B (render_html_pdf -> probe_layout -> split_wall_pdf -> verify_pdf)
  ▼
{prefix}-big.pdf                       整页 1:1 矢量渲染结果（Phase C 的输入）
{prefix}-上墙打印稿-{PAPER}-{N}页.pdf   分幅拼接稿（现场贴或用印厂按段裁切）
  │  Phase C (make_print_master -> make_print_spec)
  ▼
{prefix}-整幅印刷稿-{W}x{H}mm-含{bleed}mm出血.pdf   印厂一次成型的单页稿
印制交稿说明.pdf                                   印厂沟通用技术说明（A4）
```

## 快速用法

1. 复制 [assets/config.example.json](assets/config.example.json) 为项目配置并修改字段映射、纸张、页数与红旗样式（详见 [references/config-schema.md](references/config-schema.md)）。
2. 一键执行全流程或分阶段执行（`--stage phase-a|phase-b|phase-c|all`，phase-c 需配置 `print` 段）：
   ```bash
   python scripts/pipeline.py --config config.json --stage all
   ```
3. 也可单独调用各脚本并传入 `--config` + CLI 覆盖参数：
   - `scripts/build_dag_html.py`
   - `scripts/render_html_pdf.py`
   - `scripts/probe_layout.py`（支持 `--top-pad` / `--bottom-pad`）
   - `scripts/split_wall_pdf.py`（支持 `--orientation`、`--overlap-units`、`--auto-band-json`）
   - `scripts/verify_pdf.py`
   - `scripts/make_print_master.py`（Phase C-1，出血整幅稿）
   - `scripts/make_print_spec.py`（Phase C-2，交稿说明）

## 整幅印制交稿（Phase C）

印厂喷绘要的是**一整幅单页 PDF**，不是 12 张 A3 拼起来。Phase C 从 `{prefix}-big.pdf`（Phase B 的整页渲染结果，单页、1:1 物理尺寸、纯矢量）派生，因此没有接缝、无需重绘。

```bash
# C-1 加出血 → 整幅印刷稿
python scripts/make_print_master.py --src work/xindai_yL-big.pdf \
    --out out/xx-整幅印刷稿-4713x209mm-含3mm出血.pdf \
    --bleed-mm 3 --preview out/xx-整幅预览.png --preview-dpi 24 \
    --check-words 汇总,沙盘演练 --expect-year 2026

# C-2 出交稿说明
python scripts/make_print_spec.py --out out/印制交稿说明.pdf \
    --product-w-mm 4707.5 --product-h-mm 202.9 --bleed-mm 3 \
    --main-file xx-整幅印刷稿-4713x209mm-含3mm出血.pdf \
    --preview "xx-整幅预览.png:整幅缩略预览，供确认版式" \
    --task-count 90 --edge-count 110 --summary-count 3 --sandbox-count 4 --year 2026
```

要点：

1. 出血默认四边 3 mm，成品尺寸不变；PDF 单页边长硬上限 14400 pt（5080 mm），超限脚本报错退出，改分幅。
2. 只做 `show_pdf_page` 矢量置入，不重绘、不栅格化；`images=0`、字符数与源页一致才算通过。
3. 整幅稿与分幅稿必须来自同一个 `{prefix}-big.pdf`，两张图并存交付、互不替代。
4. 交稿说明里的尺寸、文件名、任务数一律由参数生成，改图后必须重出说明，否则印厂按旧尺寸裁切会切到内容。
5. 完整口径、坑点与自检清单见 [references/print-handoff.md](references/print-handoff.md)。

## 详细参考

- [references/config-schema.md](references/config-schema.md)
- [references/dag-authoring.md](references/dag-authoring.md)
- [references/troubleshooting.md](references/troubleshooting.md)
- [references/print-handoff.md](references/print-handoff.md)
