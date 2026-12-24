# 参数配置说明（config.json）

v1.1.0 引入统一 JSON 配置文件（见 `assets/config.example.json`），支持在 Phase A 与 Phase B 各脚本间复用，并允许命令行参数覆盖配置文件中的对应项。

## 核心配置段

- `project`：项目名称（`name`）、输出文件前缀（`prefix`）、副标题（`subtitle`）、编排说明（`rule_summary`）。
- `input`：数据源路径（支持 `.json` / `.csv` / `.xlsx`）、工作表名（`sheet_name`）、列名映射（`columns`）、默认工时（`default_dur_minutes`）。
  - `columns.drill` 为可选列，指向源表“演练标识”一类字段；缺省不填时全部节点按普通任务渲染。
  - `columns.summary` 为可选列，指向“摘要”一类字段（值为 `是/1/true/Y` 时视为汇总项）。**汇总项默认保留并计入任务总数**，只换样式不删节点；早期版本静默丢弃会导致图上任务数与源表不一致。
  - `dag_layout.summary` 控制汇总项样式：`enabled`、`fill`（默认 `#EFF6FF`）、`stroke`（外框 `#1D4ED8`）、`inner_stroke`（内框 `#BFDBFE`）、`badge`（右上角标签，默认“汇总”）、`badge_fill`、`badge_text`、`text`（节点文字色 `#1E3A8A`）。汇总项优先于沙盘样式渲染。
  - `year_override`：整数或 `null`。源计划时间文本里的年份写错（常见于跨年计划、模板残留年份）时，只改年份、保留月日与时刻，并打印 `[info] year_override=...` 与重定日期条数。为 `null` 时按源表原样使用。
- `dag_layout`：日期分栏间距（`day_gap_x`）、时间列间距（`col_gap_x`）、胶囊高度与宽度上下限、日期底色轮换（`day_palette`）、连线颜色与跨日虚线样式、红旗标记位样式（`red_flag`）、沙盘任务样式（`sandbox`）。
  - `dag_layout.sandbox`：`enabled` 开关，`values` 触发值列表（如 `["沙"]`），`fill` / `stroke` / `dash` 为胶囊底色、描边色与虚线样式，`badge` 为节点右上角标签文案（置空不显示），`badge_fill` / `badge_text` / `text` 为标签底色、标签字色与任务名字色。
  - 节点宽度按渲染文本估算：CJK 字符 10.4px、ASCII 字符 5.6px，加 28px 内边距，再由 `node_min_w` / `node_max_w` 夹取。长任务名不再溢出胶囊。
- `wall_print_html`：打印画布 DPI（默认 96）、顶部横幅与底部图例高度、横幅底色与图例文案。
- `phase_b`：切片页数（`pages`）、纸张规格（`paper` / `paper_size`）、横纵向（`orientation`）、切片带探测模式（`band_mode: "auto" | "manual"`）及上下边距补偿（`band_top_pad` / `band_bottom_pad`）、拼接搭接量（`overlap_units`）、页眉页脚模板与字体路径。
  - `auto_pages`（默认 `false`）：由 `fit_width_mm` 与单页可打印宽反算页数，`pages` 只作为初始参考。手写的 `pages` 偏小会被自动纠正并在 stderr 打印 `auto pages A -> B`。
  - `strict_verify`（默认 `false`）：`verify_pdf.py` 返回非 0 时由告警改为中断。开启前请先确认没有已知、已接受的边缘告警（例如切点处的孤立文字块）。
  - `allow_shrink`（默认 `false`）：允许单页超宽时整幅缩小。**默认禁止**：缩放会让拼接总宽小于标注成品宽，属于印刷事故。开启后切片报告会在 `shrunk` 字段留下记录。
  - `artifact_guard`：产物形态闸门，见下节。
- `phase_b.artifact_guard`：形态断言参数。`enabled`（默认 `true`）、`drawings_spread`（默认 `0.05`，每页绘图对象数极差上限）、`min_font_pt`（默认 `6.0`，正文字号中位下限）、`max_cross_page_ratio`（可选，跨页依赖占比上限；留空只记录不拦截）。
- `verify`：尺寸公差（`size_tol_mm`）、最低墨迹覆盖率（`min_ink_ratio`）、预览 DPI。
- `output`：中间产物目录（`work_dir`）、最终输出目录（`out_dir`）、版本标签（`version_tag`）。

## print（Phase C 整幅印制交稿，V1.1.5 新增）

| 字段 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| `enabled` | bool | `true` | 是否产出整幅印刷稿与交稿说明 |
| `bleed_mm` | float | `3.0` | 四边出血，成品尺寸不变 |
| `preview_dpi` | float | `24.0` | 整幅缩略预览分辨率，长边约 4000–5000 px 够看版式 |
| `title` | str | `{project_name} · 关键任务依赖图 · 整幅印刷稿` | PDF metadata 标题，支持 `{project_name}` / `{prefix}` |
| `author` | str | `plan-dag-wall-print` | PDF metadata 作者 |
| `keywords` | str | — | PDF metadata 关键词，逗号分隔 |
| `check_words` | list | `["汇总","沙盘演练"]` | C-1 自检必须命中的语义标记，防止改版丢标记 |
| `expect_year` | str | `null` | 如 `"2026"`：核对正文年份，出现旧年份给 warn |
| `materials` | list | 见示例 | 交稿说明第 3 节的行数据，字段 `scene` / `material` / `finish` |
| `segments.overlap_mm` | float | `10.0` | 分幅对位重叠区宽度（印厂自行分幅时的唯一硬约束） |
| `segments.device_widths_mm` | list | `[]` | 常见设备幅宽；**留空表示不给分幅方案，由印厂按其设备决定**（推荐）；填了才在交稿说明里输出对照表 |
| `spec.enabled` | bool | `true` | 是否生成《印制交稿说明》PDF |
| `spec.subtitle_note` | str | `整幅单页` | 说明文档副标题里的形态说明 |
| `spec.contact_blank` | bool | `true` | 页尾联系人／日期／回签留空画线 |
| `spec.task_count` | int | `null` | 交稿说明里引用的任务总数（不填则不写该行） |
| `spec.edge_count` | int | `null` | 依赖边数 |
| `spec.summary_count` | int | `null` | 汇总项数量 |
| `spec.sandbox_count` | int | `null` | 沙盘演练节点数量 |

分幅不再由我方预设：交稿说明只给“整幅单页 + 100% 比例 + 段间 10 mm 重叠 + 切割线落在列间空白带”三条约束，段数由印厂按其设备决定。仅在 `segments.device_widths_mm` 非空（或 `make_print_spec.py --device-widths 1500,1050`）时，才附分幅对照表供参考；单段宽 = `(成品宽 + 2×bleed + (n-1)×overlap) / n`，段数 `n = ceil((成品宽 + 2×bleed) / 设备幅宽)`。含出血页面任一边超过 14400 pt（5080 mm）时 `make_print_master.py` 直接报错，必须改分幅。

`pipeline.py --stage phase-c` 会读本段配置：先用 `make_print_master.py` 从 `{prefix}{vtag}-big.pdf` 派生 `{prefix}{vtag}-整幅印刷稿-{W}x{H}mm-含{bleed}mm出血.pdf` 与整幅预览 PNG，再用 `make_print_spec.py` 生成 `{prefix}{vtag}-印制交稿说明.pdf`；`--stage all` 依次跑 A→B→C。
