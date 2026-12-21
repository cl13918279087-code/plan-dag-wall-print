# -*- coding: utf-8 -*-
"""
P-02 补丁：为 split_wall_pdf.py 补齐 macOS 中文字体回退。

背景：FONT_PAIRS 在 macOS 上只声明了 /System/Library/Fonts/PingFang.ttc。
Darwin 25.x 上该文件可能不存在，系统只提供 Hiragino Sans GB / STHeiti / Songti，
导致分页阶段抛 SystemExit("no CJK font found; pass --font <ttf/ttc>")。

用法（在 mac验证包_v2 目录下）：
    python3.10 patch_split_fonts.py
    # 或指定路径
    python3.10 patch_split_fonts.py scripts/split_wall_pdf.py
"""
import io
import os
import py_compile
import shutil
import sys

ANCHOR_KEY = "/System/Library/Fonts/PingFang.ttc"
NEW_LINES = [
    '(r"/System/Library/Fonts/Hiragino Sans GB.ttc", r"/System/Library/Fonts/STHeiti Medium.ttc"),',
    '(r"/System/Library/Fonts/STHeiti Medium.ttc", r"/System/Library/Fonts/STHeiti Medium.ttc"),',
    '(r"/System/Library/Fonts/Supplemental/Songti.ttc", r"/System/Library/Fonts/Supplemental/Songti.ttc"),',
    '(r"/System/Library/Fonts/Songti.ttc", r"/System/Library/Fonts/Songti.ttc"),',
]
MARK = "Hiragino Sans GB.ttc"


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join("scripts", "split_wall_pdf.py")
    if not os.path.exists(target):
        print("找不到文件：%s（请在 mac验证包_v2 目录下执行）" % target)
        return 2
    with io.open(target, "r", encoding="utf-8") as f:
        text = f.read()

    if MARK in text:
        print("已包含 Hiragino 回退，无需重复补丁。")
        return 0

    lines = text.splitlines(True)
    out = []
    done = False
    for ln in lines:
        out.append(ln)
        if (not done) and ANCHOR_KEY in ln and "r\"" in ln:
            indent = ln[: len(ln) - len(ln.lstrip())]
            for extra in NEW_LINES:
                out.append(indent + extra + "\n")
            done = True

    if not done:
        print("未找到 PingFang 锚点，文件结构与预期不符，未修改。")
        return 3

    shutil.copyfile(target, target + ".bak_p02")
    with io.open(target, "w", encoding="utf-8") as f:
        f.write("".join(out))

    try:
        py_compile.compile(target, doraise=True)
    except py_compile.PyCompileError as e:
        shutil.copyfile(target + ".bak_p02", target)
        print("语法校验失败，已回滚：%s" % e)
        return 4

    print("补丁完成：%s（备份 %s.bak_p02）" % (target, target))
    print("新增回退：Hiragino Sans GB / STHeiti Medium / Songti")
    return 0


if __name__ == "__main__":
    sys.exit(main())
