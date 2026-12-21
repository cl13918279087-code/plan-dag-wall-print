# plan-dag-wall-print

投产计划 → 关键任务依赖图 → 上墙拼接打印稿 → 整幅印制交稿。一条参数化流水线，三个阶段，纯矢量输出。

版本：**V1.1.5**　归属：BUCON　作者：li.chen56@gientech.com

## 这套东西解决什么问题

投产演练计划通常躺在 Excel 里：几十上百条任务、前后置关系、精确到分钟的开始结束时间。评审会上没人看得懂一张横线密布的甘特图，贴到墙上的图又常常是"截图放大"，字糊、接缝错位、印厂不敢接。

本工具把同一份计划数据一次生成三种形态，且全部来自同一次矢量渲染：

1. **交互版 HTML**：搜索、缩放、悬停高亮、依赖 Tooltip，用于评审与自查。
2. **上墙分幅稿**：按 A3/A2 等规格切片的多页 PDF，页间带拼接搭接与"接第 N 幅"页码指引，用于现场分块张贴。
3. **整幅印刷稿 + 交稿说明**：带 3 mm 出血的单页矢量 PDF，配一份 A4《印制交稿说明》，用于印厂一次成型喷绘。

## 流程图

```text
投产计划 (JSON/CSV/XLSX) + config.json
  │  Phase A  scripts/build_dag_html.py
  ▼
{prefix}-dag.html          交互版（搜索/缩放/高亮/Tooltip）
{prefix}-wall_print.html   上墙版（单一 <svg> + @page）
  │  Phase B  render_html_pdf → probe_layout → split_wall_pdf → verify_pdf
  ▼
{prefix}-big.pdf                       整页 1:1 矢量渲染结果（Phase C 的输入）
{prefix}-上墙打印稿-{PAPER}-{N}页.pdf   分幅拼接稿
  │  Phase C  make_print_master → make_print_spec
  ▼
{prefix}-整幅印刷稿-{W}x{H}mm-含{bleed}mm出血.pdf   印厂一次成型的单页稿
{prefix}-印制交稿说明.pdf                          印厂沟通用技术说明（A4）
```

## 目录结构

```text
SKILL.md                     技能入口：定位、阶段划分、快速用法、要点
requirements.txt             运行依赖（pymupdf / reportlab）
assets/config.example.json   配置模板（字段映射、纸张、页数、样式、print 段）
references/
  config-schema.md           全部配置字段与默认值
  dag-authoring.md           依赖编排口径：严格错位、跨日连线、表外前置处理
  print-handoff.md           Phase C 全流程口径、印厂约束与自检清单
  troubleshooting.md         字体回退、Chrome 路径、常见报错
scripts/
  pipeline.py                三阶段编排入口（--stage phase-a|phase-b|phase-c|all）
  build_dag_html.py          Phase A：布局计算 + 生成交互版/上墙版 HTML
  render_html_pdf.py         Phase B-1：headless 浏览器渲染整页 PDF
  probe_layout.py            Phase B-2：标定画布单位与实际 pt 比例
  split_wall_pdf.py          Phase B-3：按纸张规格切片，自动探测内容带
  verify_pdf.py              Phase B-4：页数/尺寸/墨迹覆盖率校验
  make_print_master.py       Phase C-1：加出血、纯矢量置入、零丢字自检
  make_print_spec.py         Phase C-2：生成《印制交稿说明》PDF
  _config_util.py            配置读取与默认值合并
docs/
  使用手册-BUCON.md          面向业务同事的操作手册
  印制交稿说明-4713x209mm.md 实际项目的交稿说明样例（Markdown 版）
  印刷厂交稿说明-4707x203mm.md 上一版交稿说明样例
  mac验证说明.md             macOS 侧验证包说明
  agent.json                 数字员工配置样例
  修复补丁/                  P-01 依赖声明、P-02 字体回退及补丁脚本
```

## 环境要求

1. Python 3.10 及以上。
2. `pip install -r requirements.txt`（pymupdf、reportlab）。
3. 本机安装 Chrome 或 Edge，渲染阶段以 headless 方式调用，可用 `--browser` 指定绝对路径。
4. 字体：Windows 默认用 `C:\Windows\Fonts\msyh.ttc`（微软雅黑）；macOS/Linux 见 `references/troubleshooting.md` 与 `docs/修复补丁/P-02_字体回退补丁.md`。

## 快速开始

```bash
# 1. 准备配置
cp assets/config.example.json config.json
#    改 input（字段映射）、project（标题前缀）、phase_b（纸张/页数）、print（出血/交稿说明）

# 2. 全流程
python scripts/pipeline.py --config config.json --stage all

# 3. 或分阶段
python scripts/pipeline.py --config config.json --stage phase-a
python scripts/pipeline.py --config config.json --stage phase-b --pages 12
python scripts/pipeline.py --config config.json --stage phase-c
```

注意：`print` 段必须在 config 中显式写入，缺失时 `phase-c` 会直接跳过而不报错。

## 版本演进

| 版本 | 变更要点 |
| --- | --- |
| V1.1.2 | 演练/沙盘任务着色；节点宽度按渲染文本估算（CJK 10.4px / ASCII 5.6px），长任务名不再溢出胶囊 |
| V1.1.3 | 新增 `input.year_override`，源表年份写错时只校正年份、保留月日时刻 |
| V1.1.4 | 汇总项不再丢弃，作为真实节点参与布局（深蓝双框 + 右上角"汇总"标签） |
| V1.1.5 | 新增 Phase C 整幅印制交稿：出血整幅稿 + 交稿说明 PDF + 纯矢量/零丢字自检 |

## 已验证的实跑数据

新一代信贷系统建设项目投产演练（90 项任务 / 110 条依赖 / 3 项汇总 / 4 项沙盘演练）：

| 指标 | 结果 |
| --- | --- |
| 画布 | 17,792 px 宽，766 px 高 |
| 整页渲染 | 13,344 × 575 pt = 4,707.47 × 202.86 mm |
| 整幅含出血 | 4,713.47 × 208.86 mm，585,853 B，位图 0 个，字符 4,169 零丢字 |
| A3 分幅 | 12 页，每页 420 × 297 mm |
| 交稿说明 | 2 页 A4，文本越界块 0 |
| 单页宽度上限 | 14,400 pt（5,080 mm），超限须分幅 |

## 许可与使用范围

内部工具，云端与本地均可运行。引用或改造请保留作者与版本信息。