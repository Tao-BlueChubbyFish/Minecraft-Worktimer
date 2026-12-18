"""记录保险：每天留一份 data.json / config.json 到系统目录。

备份放 `%LOCALAPPDATA%\\MCWorkTimer\\backup`，跟 exe 放在哪儿无关——
所以把 exe 拖到别的文件夹、或者整个文件夹被删，记录都还能捞回来。
子目录是按记录所在目录分的（取一段短哈希）：源码版和 exe 版各记各的班，
备份不能混在一起，否则恢复时会把另一份记录盖过来。

* 每天最多一份；启动时补，退出时把当天那份更新成最新状态
* 只留最近 30 天，超了删最旧的
* 启动时若记录不见了、或者读不出来（JSON 坏了），自动从最近一份恢复，
  并在顶栏说一声——不弹窗问「要不要恢复」，那种对话框十有八九会被点错

只做文件级的复制与替换，不碰数据结构；解析仍然归 util.read_json。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import date
from pathlib import Path

from . import util

KEEP_DAYS = 30
APP_DIR_NAME = "MCWorkTimer"


def backup_root() -> Path:
    """备份总目录。不用 QStandardPaths：那个跟着应用名走，改名就换了地方。"""
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME")
    root = Path(base) if base else Path.home() / ".local" / "share"
    return root / APP_DIR_NAME / "backup"


def backup_dir() -> Path:
    """本次运行专用的子目录，按记录所在目录区分。

    `启动.bat`（源码版）和 exe 版的 data.json 是两个文件、各记各的班，
    如果共用一套备份，恢复时就会把另一份记录盖过来——那比不备份更糟。
    所以用数据目录的短哈希当子目录名，互不干扰。
    """
    key = str(util.data_path().parent).replace("\\", "/").lower()
    tag = hashlib.md5(key.encode("utf-8")).hexdigest()[:8]
    return backup_root() / tag


def _kinds() -> tuple[tuple[str, Path], ...]:
    return (("data", util.data_path()), ("config", util.config_path()))


def _looks_ok(path: Path) -> bool:
    """文件在、且是个正常的 JSON 对象。坏文件也算 False。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return isinstance(json.load(f), dict)
    except Exception:
        return False


def _prune(kind: str) -> None:
    """按文件名里的日期排序，只留最近 KEEP_DAYS 份。"""
    files = sorted(backup_dir().glob(f"{kind}-*.json"))
    for old in files[:-KEEP_DAYS]:
        try:
            old.unlink()
        except OSError:
            pass


def snapshot(force: bool = False) -> None:
    """把当前两个文件各存一份。当天已有就不重复写，除非 force。"""
    folder = backup_dir()
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    stamp = date.today().isoformat()
    for kind, src in _kinds():
        if not src.exists():
            continue
        dst = folder / f"{kind}-{stamp}.json"
        if dst.exists() and not force:
            continue
        try:
            shutil.copy2(src, dst)
        except OSError:
            continue
        _prune(kind)


def latest(kind: str) -> Path | None:
    """最近一份**能读通**的备份；坏的那份跳过。

    写备份时若正好断电/被杀，可能留下半截 JSON；拿它去恢复等于把好的 data.json
    换成一个坏文件。所以从新到旧找第一份能解析的。
    """
    for f in reversed(sorted(backup_dir().glob(f"{kind}-*.json"))):
        if _looks_ok(f):
            return f
    return None


def restore(kind: str, dst: Path) -> str:
    """把最近一份备份放回 dst，返回那份备份的日期（YYYY-MM-DD）；没有就返回空串。"""
    src = latest(kind)
    if src is None:
        return ""
    try:
        shutil.copy2(src, dst)
    except OSError:
        return ""
    return src.stem.split("-", 1)[-1]      # data-2026-12-01 → 2026-12-01


def prepare() -> str:
    """启动时跑一次：记录没了或坏了就从备份恢复，返回恢复用的备份日期。

    必须在 Config() / Store() 之前调用，否则那两个已经把空数据读进去了。
    """
    stamp = ""
    for kind, path in _kinds():
        if path.exists() and _looks_ok(path):
            continue
        if path.exists():
            # 读不出来：先原样留个底，再拿备份顶上。不直接删，
            # 万一只是临时被别的程序占着、或者用户想自己动手抢救一下。
            try:
                path.replace(path.with_suffix(path.suffix + ".broken"))
            except OSError:
                pass
        got = restore(kind, path)
        if got and kind == "data":
            stamp = got
    return stamp


def human_day(stamp: str) -> str:
    """2026-12-01 → 12-01，顶栏放不下年份。"""
    parts = stamp.split("-")
    return "-".join(parts[1:]) if len(parts) == 3 else stamp
