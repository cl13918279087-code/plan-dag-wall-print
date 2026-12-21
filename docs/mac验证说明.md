# plan-dag-wall-print 跨平台验证包 v2 · 操作手册

本包用于在 macOS 真机上闭合 2 项「待确认」用例：**TC-CP-03 容器内中文渲染**、**TC-CP-04 Python 3.10 运行**，并复核 **TC-CP-02 字体回退**、**TC-CP-05 全链路**、**TC-CP-08 浏览器一致性**。

v2 相对 v1 的修正：字体判定不再硬编码「必须有 PingFang.ttc」，改为按技能 FONT_PAIRS 回退链命中即通过（v1 的 CP-02 FAIL 由此误判）；缺少 pymupdf、Docker 未启动、无 python3.10 一律记为「环境未就绪（BLOCKED）」，不再计为失败。

## 一、把包拷到 Mac

1. 把整个 `mac验证包_v2` 目录拷到 Mac，例如放到 `~/Desktop/mac验证包_v2`。
2. 打开「终端」，进入该目录：

```bash
cd ~/Desktop/mac验证包_v2
chmod +x run_mac_verify.sh
```

## 二、装依赖（两分钟）

```bash
# 1) 渲染与 PDF 校验依赖（技能已声明，见 requirements.txt）
python3 -m pip install --user --upgrade pymupdf

# 2) 确认结果：应打印版本号，如 1.24.x
python3 -c "import pymupdf; print(pymupdf.__version__)"
```

若提示 `externally-managed-environment`，改用 Homebrew 的 Python：

```bash
brew install python@3.12
/opt/homebrew/bin/python3.12 -m pip install --user pymupdf
```

## 三、跑一遍主验证（约 2 分钟）

```bash
bash run_mac_verify.sh
```

结果会生成 `mac_result.json` 与 `mac_result.md`，屏幕上每个用例打印一行 `[PASS] / [FAIL] / [BLOCKED]`。

## 四、补测 CP-03：容器内中文渲染（需 Docker Desktop）

```bash
# 1) 启动 Docker 并等它就绪（鲸鱼图标变绿，或下面命令能输出 ServerVersion）
open -a Docker
docker info --format '{{.ServerVersion}}'

# 2) 出现版本号后执行
bash run_mac_verify.sh --only CP-03
```

判定标准：容器内 `apt-get install fonts-noto-cjk` 后 `fc-list | grep -ci noto` 返回大于 0，且产物 PDF 嵌入字体命中 Noto/CJK。若本机无 Docker，这步可跳过，报告保持「待确认」不影响上线。

## 五、补测 CP-04：Python 3.10 运行（需 3.10 解释器）

```bash
# 1) 安装 3.10（约 1 分钟）
brew install python@3.10

# 2) 让 3.10 也能渲染 PDF
python3.10 -m pip install --user pymupdf

# 3) 执行
bash run_mac_verify.sh --only CP-04
```

脚本会先用 3.10 编译 7 个脚本，再用 3.10 真跑一遍全流程并校验产物字体。判定标准：`pipeline rc=0` 且产物 PDF 页数为 3。

## 六、补测 CP-08：两个浏览器版本渲染一致（可选）

```bash
# 新版本用系统 Chrome，旧版本传一个 Chromium 可执行路径
bash run_mac_verify.sh --only CP-08 \
  --chrome "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --chrome-old "/Applications/Chromium.app/Contents/MacOS/Chromium"
```

判定标准：两次渲染的页数与页面尺寸完全一致。本项已在 Windows 侧用 Chrome 159.0.8154.58 与 Edge 159.0.4402.55 双内核验证通过（位图差异 0.0%），Mac 侧属补充基线，不阻塞上线。

## 七、把结果发回来

只需回传两个文件：

1. `mac_result.json`（机器可读，主用）
2. `mac_result.md`（人工阅读）

连同 `python3 -V`、`docker -v`、`/Applications/Google Chrome.app/Contents/MacOS/Google Chrome --version` 三条输出一起给我即可。

## 八、每个用例的判定口径

| 用例 | PASS 条件 | BLOCKED 条件 |
| --- | --- | --- |
| TC-CP-02 字体回退 | 产物嵌入字体命中 PingFang / STHeiti / Hiragino / Songti / Noto 任一 | 系统无中文字体，或缺 pymupdf 读不到 |
| TC-CP-03 容器渲染 | 容器内 Noto CJK 字体数 > 0 且产物命中 | 无 docker 或 daemon 未启动 |
| TC-CP-04 Python 3.10 | 3.10 语法检查 7/7 + 全流程 rc=0 | 未装 python3.10 或缺依赖 |
| TC-CP-05 Python 3.12 | 语法检查 7/7 + 全流程 rc=0 + 产物字体可读 | 缺 pymupdf |
| TC-CP-08 浏览器一致 | 两次渲染页数与尺寸一致 | 只提供一个浏览器 |

## 九、常见问题

1. 报 `no Chrome/Edge found`：用 `--chrome` 显式指定浏览器路径，或 `brew install --cask google-chrome`。
2. 报 `Permission denied`：先 `chmod +x run_mac_verify.sh`，脚本本身用 `bash` 调用不需要执行位。
3. 渲染很慢（首次 20~40 秒）：headless Chrome 首启动开销，属正常。
4. Docker 拉镜像慢：可先手动 `docker pull python:3.12-slim`，再跑 CP-03。

## 十、18:29 那轮的实际结论与补测办法

Mac 回传 `mac_result.json` 显示：Python 3.10.22 已装、7 个脚本 3.10 语法检查 7/7 通过，但 3.10 环境缺 pymupdf，全流程没跑起来（`ModuleNotFoundError: No module named 'pymupdf'`），所以判 BLOCKED。

只差这一步，装完立刻重跑即可闭环：

```bash
python3.10 -m pip install --user pymupdf
python3.10 -c "import pymupdf; print(pymupdf.__version__)"
bash run_mac_verify.sh --only CP-04
```

若 pip 报 `externally-managed-environment`，改用这套：

```bash
/opt/homebrew/bin/python3.10 -m pip install --user --break-system-packages pymupdf
```

顺带把 3.12 的依赖也装上，主验证（CP-02 / CP-05）就能一并出证据：

```bash
python3.12 -m pip install --user pymupdf
bash run_mac_verify.sh
```


## 十一、v2.1 变更（20:05）

1. `run_mac_verify.sh` 自检优先使用已激活的 venv 解释器；自检行后面明确标注「CP-04 固定用 python3.10，与自检解释器无关」，避免把 3.12 缺 pymupdf 的提醒误读成 CP-04 的原因。
2. `verify_mac.py` 的 CP-04 在 pipeline 非 0 时，把完整 stdout+stderr 落到 `logs/cp04_pipeline.log`，并自动分阶段重跑 `--stage phase-a`、`--stage phase-b`，把两段 rc 写进证据，日志分别落 `logs/cp04_phase-a.log`、`logs/cp04_phase-b.log`；FAIL 的 detail 带错误尾部。
3. 判定口径不变：出现 `ModuleNotFoundError` 记 BLOCKED（环境未就绪），其它非 0 记 FAIL（需看日志定位）。

失败时的最短排查命令（不动全流程，几秒出结果）：

```bash
cd ~/Desktop/mac验证包_v2
python3.10 scripts/pipeline.py --config config.mac.json --stage phase-a
python3.10 scripts/pipeline.py --config config.mac.json --stage phase-b
```

把最后 20 行贴回来即可定位。

