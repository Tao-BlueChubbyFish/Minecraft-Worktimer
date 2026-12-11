"""文档一致性检查：路径还在不在、数字对不对、有没有早就禁掉的词。

起因（2026-12-01）：底片从 31 张变成 34 张、基准目录从 `对照图-当前版本` 换成
`备份/底片/<季节>`，但文档里散落着好几份副本，其中一份悄悄过期了十天没人发现。
这个脚本把「文档里写的事实」和「磁盘上的事实」对一遍。

    python tools/verify.py 会顺带跑它；也可以单独跑：
    python tools/_check_docs.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]        # 源码根
BASE = ROOT.parent                                # 兄弟目录那一层

DOCS = [
    BASE / "AGENTS.md",                 # 根目录的指路牌
    BASE / "交接说明.md",                # 交接清单（偶尔更新，容易忘了路径）
    ROOT / "AGENTS.md",                 # 唯一权威规则
    ROOT / "README.md",
    ROOT / "README.en.md",              # 英文版：和中文版同步维护，改了要一起改
    *sorted((ROOT / "docs").glob("*.md")),
    *sorted((BASE / "打包工程").glob("*.md")),
]

BANNED = ["贴图", "资源包", "逐像素转写", "原版材质", "台账", "绿色版"]
BANNED_EXEMPT = {ROOT / "docs" / "功能规划-情绪价值.md"}   # 历史规划，原话保留

# `备份/底片/<季节>` 这种占位路径不查；带 X.Y 的是模板
PLACEHOLDER = ("<", "X.Y", "…")

# 这些目录是档案或产物，本来就可能不存在（交接副本会特意去掉），不校验存在性
OPTIONAL_PREFIX = ("备份/历史", "打包工程/dist", "打包工程/发布", "打包工程/build",
                   "exe启动版")


def current_version() -> str:
    ns: dict = {}
    exec(compile((ROOT / "app" / "__init__.py").read_text(encoding="utf-8"),
                "__init__.py", "exec"), ns)
    return str(ns["__version_label__"])


def shots_count() -> int:
    d = BASE / "备份" / "底片" / "autumn"
    return len(list(d.glob("*.png"))) if d.exists() else 0


def main() -> int:
    n = shots_count()
    ver = current_version()
    problems: list[str] = []
    has_backup = (BASE / "备份").exists()      # 只拿到源码时没有这个目录

    for doc in DOCS:
        if not doc.exists():
            continue
        rel = doc.relative_to(BASE)
        text = doc.read_text(encoding="utf-8")

        # 1) 反引号里的相对路径必须真实存在
        for raw in re.findall(r"`([^`\n]+)`", text):
            p = raw.replace("\\", "/").strip()
            if not any(s in p for s in ("备份/", "文档/", "打包工程/")):
                continue
            if p.startswith("备份/") and not has_backup:
                continue                        # 只有源码的副本，不校验底片路径
            if p.startswith(OPTIONAL_PREFIX):
                continue                        # 档案/产物目录，允许不存在
            if any(ph in p for ph in PLACEHOLDER) or p.startswith("http"):
                continue
            if not (BASE / p.rstrip("/")).exists():
                problems.append(f"{rel}: 路径不存在 → {p}")

        # 2) 禁用词
        if doc not in BANNED_EXEMPT:
            for word in BANNED:
                if word in text:
                    line = next(i for i, l in enumerate(text.splitlines(), 1) if word in l)
                    problems.append(f"{rel}:{line}: 出现禁用词「{word}」")

        # 3) 门面文档开头的版本号必须是当前版本
        if doc in (BASE / "AGENTS.md", ROOT / "README.md", ROOT / "README.en.md"):
            head = "\n".join(text.splitlines()[:15])
            for got in set(re.findall(r"v\d+\.\d+(?:\.\d+)?", head)):
                if got != ver:
                    problems.append(f"{rel}: 开头写着 {got}，当前是 {ver}")

        # 4) 说到「底片 / 基准」时，张数得对得上（31、124 是历史值，允许）
        for i, line in enumerate(text.splitlines(), 1):
            if "底片" not in line and "基准" not in line:
                continue
            for num in re.findall(r"(\d+)\s*张", line):
                v = int(num)
                if v not in (n, n * 4, 31, 124, 3):     # 3 = mini 档那一小撮
                    problems.append(f"{rel}:{i}: 写着 {v} 张，实际 {n} 张（四季 {n * 4}）")

    if problems:
        print(f"文档里有 {len(problems)} 处对不上：")
        for p in problems:
            print("  -", p)
        return 1
    if not has_backup:
        print(f"文档一致（{len(DOCS)} 份，版本 {ver}）"
              f"｜注意：没有 备份/ 目录，底片路径未校验")
    else:
        print(f"文档一致（{len(DOCS)} 份，底片 {n} 张，版本 {ver}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
