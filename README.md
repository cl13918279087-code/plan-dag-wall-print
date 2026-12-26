# plan-dag-wall-print

投产计划 → 关键任务依赖图 → 上墙拼接打印稿 → 整幅印制交稿。一条参数化流水线，三个阶段，纯矢量输出。

版本：**V1.2.4**　归属：BUCON　作者：li.chen56@gientech.com

变更记录见 [CHANGELOG.md](CHANGELOG.md)。V1.2.4 开放**节点框形态参数**（`node_scale` / `row_gap` / `node_radius` / `node_fixed_w` / `band_pad_x`），任务名称超宽自动换行并避开红圈与框缘，分幅支持纵向纸张（`orientation: portrait`，`auto_pages` 与校验按短边计算）。V1.2.3 新增**产物形态闸门**：同一技能包在云端与本地曾产出两种不同产品形态（分阶段重排展板 vs 单张超宽图切片），旧校验两者都判通过；现以绘图对象数稳定性、字号下限、禁止省略号、成品宽指纹四条断言拦住形态漂移，页数改为按成品宽反算，单页超宽直接失败。V1.2.2 含 3 条能力回退，升级前仍建议阅读。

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
  pipeline.py                阶段编排入口（--stage phase-a|phase-b|phase-c|all|doctor|verify-manifest）
  build_dag_html.py          Phase A 门面：串联下面四个模块并落 HTML
  io_loader.py               Phase A-1：读 JSON/CSV/XLSX、列映射、年份校正、时间解析
  layout_engine.py           Phase A-2：拓扑排序、严格错位布局、环检测（迭代实现，无递归上限）
  svg_renderer.py            Phase A-3：节点/连线/泳道矢量绘制，颜色兜底
  html_packager.py           Phase A-4：拼装交互版与上墙版 HTML（内联 DATA 转义 <）
  render_html_pdf.py         Phase B-1：headless 浏览器渲染整页 PDF
  probe_layout.py            Phase B-2：标定画布单位与实际 pt 比例
  split_wall_pdf.py          Phase B-3：按纸张规格切片，自动探测内容带，支持不等宽设备分幅
  verify_pdf.py              Phase B-4：页数/尺寸/墨迹/字符/溢出/字体嵌入/目录一致性校验
  make_print_master.py       Phase C-1：加出血、纯矢量置入、零丢字自检
  make_print_spec.py         Phase C-2：生成《印制交稿说明》PDF
  _config_util.py            配置读取、默认值合并、颜色校验、Python 版本守卫
CHANGELOG.md                 版本变更记录（含能力回退声明）
docs/
  使用手册-BUCON.md          面向业务同事的操作手册（V2.1，对应技能包 V1.2.3）
  验收测试报告-V1.2.3.md      V1.2.3 形态闸门验收：9 条用例全通过（含云端/本地形态对照）
  验收测试汇总-V1.2.3.json     V1.2.3 机器可读验收统计（9/9 通过）
  验收测试报告-V1.2.2.md      历史：V1.2.2 复测，A–M 十三个模块 367 条用例
  验收测试汇总-V1.2.2.json    历史：V1.2.2 验收统计（json）
  数字员工模板上线测试报告_投产计划关键任务展板规划师-v1.2.3_BUCON.xlsx
                             按公司模板填制的 V1.2.3 上线测试报告（16 条追补用例全通过、7 条问题跟踪）
  数字员工上线测试报告-BUCON.xlsx 历史：V1.2.2 上线测试报告（367 条用例）
  测试方案-V1.2.1.md          V1.2.1 测试方案与用例组织
  测试用例库-V1.2.1.xlsx      V1.2.1 用例库（可评测与留档）
  测试方案及用例集-V1.2.xlsx  按模块归并的方案与用例集
  升级说明-V1.2.3.md          V1.2.2 → V1.2.3 升级说明（形态闸门、页数反算、超宽硬失败、三项行为变更）
  升级说明-V1.2.1.md          历史：V1.2.0 → V1.2.1 升级说明
  agent.json                 数字员工定义（投产计划关键任务展板规划师，V1.2.3 口径）
  印制交稿说明-4713x209mm.md 实际项目的交稿说明样例（Markdown 版）
  印刷厂交稿说明-4707x203mm.md 上一版交稿说明样例
  mac验证说明.md             macOS 侧验证包说明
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

# 4. 环境自检（缺依赖/字体/浏览器时返回码 1 并给出安装建议）
python scripts/pipeline.py --config config.json --stage doctor

# 5. 产物一致性校验（对账 manifest 中的字节数与 SHA256）
python scripts/pipeline.py --config config.json --stage verify-manifest

# 6. 成品 PDF 校验（页数/尺寸/字符/溢出/字体嵌入/目录）
python scripts/verify_pdf.py "out/xindai_yL-上墙打印稿-A3-12页.pdf" --pages 12 \
  --out-dir out --manifest work/manifest.json --json work/verify.json
```

注意：`print` 段必须在 config 中显式写入，缺失时 `phase-c` 会直接跳过而不报错。

## 版本演进

| 版本 | 变更要点 |
| --- | --- |
| V1.1.2 | 演练/沙盘任务着色；节点宽度按渲染文本估算（CJK 10.4px / ASCII 5.6px），长任务名不再溢出胶囊 |
| V1.1.3 | 新增 `input.year_override`，源表年份写错时只校正年份、保留月日时刻 |
| V1.1.4 | 汇总项不再丢弃，作为真实节点参与布局（深蓝双框 + 右上角"汇总"标签） |
| V1.1.5 | 新增 Phase C 整幅印制交稿：出血整幅稿 + 交稿说明 PDF + 纯矢量/零丢字自检 |
| V1.2.1 | 门面与四模块合并为单一入口；文档与配置模板整理 |
| V1.2.2 | 修复 D1–D8：布局环检测改迭代（无递归上限）、manifest 全链路追溯（config 快照/环境/产物 SHA256/`--stage verify-manifest`）、`verify_pdf` 能力重写（多关键字命中/字符与溢出统计/字体嵌入/目录校验）、`doctor` 可操作化（安装建议 + 缺失依赖返回码 1 + Python 3.10 守卫）、配置颜色校验与回退、内联 DATA 转义 `<`、分幅几何按成品宽反推（`--fit-width-mm`）与不等宽设备分幅（`--device-widths`）、新增设备分段 PDF 与《印制说明.md》 |

## 已验证的实跑数据

新一代信贷系统建设项目投产演练（90 项任务 / 110 条依赖 / 3 项汇总 / 4 项沙盘演练）：

| 指标 | 结果 |
| --- | --- |
| 画布 | 16,982 px 宽，738 px 高 |
| 整页渲染 | 4,493.01 × 195.07 mm（整幅稿 PDF 580,011 B） |
| 整幅含 3 mm 出血 | 4,499.01 × 201.07 mm |
| A3 分幅 | 12 页，每页 374.42 × 161.58 mm，拼接总宽 4,493.01 mm |
| 字体嵌入 | 48/48（分幅稿）、2/2（整幅稿） |
| 交稿说明 | A4《印制交稿说明》PDF + `印制说明.md` |
| manifest | 10 个产物全部登记字节数与 SHA256，`verify-manifest` 返回 OK |
| 性能 | phase-a 约 1 s，phase-b 约 65 s（含 manifest 快照与哈希） |

## 许可与使用范围

内部工具，云端与本地均可运行。引用或改造请保留作者与版本信息。