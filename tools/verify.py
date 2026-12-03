"""一条命令跑完验收，省得文档里抄三条命令、抄错或抄漏（2026-12-01）。

    python tools/verify.py                  # 静态检查：自检 + 中英文案 + 未用导入
    python tools/verify.py --shots          # 再加底片重拍与比对（默认 autumn）
    python tools/verify.py --shots --season=winter

底片重拍写到系统临时目录里的一个新目录，不会碰 `备份/底片/`。
退出码 0 = 全过；1 = 有一步没过（会指出是哪一步）。
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # 源码根（含 app/ main.py）
BKV = ROOT.parent / "备份" / "底片"                 # 唯一验收基准


def run(name: str, args: list[str], drop: str = "") -> tuple[bool, str]:
    """跑一个子命令，返回 (是否通过, 输出)。

    drop 用来滤掉已知的噪声行（theme.py 那种转发模块会刷一片假警报）。
    给了 drop 就以「过滤后还有没有输出」为准，不看返回码——否则噪声会让
    整步永远判失败。
    """
    t0 = time.perf_counter()
    res = subprocess.run([sys.executable, *args], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8",
                         errors="replace")
    out = (res.stdout or "") + (res.stderr or "")
    if drop:
        out = "\n".join(l for l in out.splitlines() if drop not in l)
        ok = not out.strip()
    else:
        ok = res.returncode == 0
    print(f"  {'OK  ' if ok else 'FAIL'}  {name}（{time.perf_counter() - t0:.1f}s）")
    if not ok:
        for line in out.strip().splitlines()[-8:]:
            print(f"        {line}")
    return ok, out


def main() -> int:
    season = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--season=")),
                  "autumn")
    shots = "--shots" in sys.argv
    results: list[tuple[str, bool]] = []
    skipped: list[str] = []         # 没做成、但不算失败的检查（必须在汇总里说出来）

    print("静态检查")
    results.append(("自检 / 状态机", run("自检 tools/_selftest.py",
                                        ["tools/_selftest.py"])[0]))
    results.append(("工时规则边界", run("工时规则 tools/_test_engine.py",
                                       ["tools/_test_engine.py"])[0]))
    results.append(("界面文案（中英）", run("界面文案 tools/_check_ui.py",
                                          ["tools/_check_ui.py"])[0]))
    # theme.py 是转发模块，名字只出现一次，会刷一片假警报，整行丢掉
    results.append(("未用导入 / pyflakes",
                    run("未用导入", ["-m", "pyflakes", "app", "tools", "main.py"],
                        drop="theme.py")[0]))
    results.append(("文档一致性 tools/_check_docs.py",
                    run("文档一致性", ["tools/_check_docs.py"])[0]))

    if shots:
        ref = BKV / season
        out = Path(tempfile.gettempdir()) / f"shots-{int(time.time())}"
        print(f"\n底片比对（{season}）→ {out}")
        ok = run("拍摄 34 张", ["tools/baseline_shots.py", str(out),
                                f"--season={season}"])[0]
        if ok:
            if ref.exists():
                results.append((f"底片比对 {season}",
                                run("逐像素比对",
                                    ["tools/compare_shots.py", str(ref), str(out)])[0]))
            else:
                skipped.append(f"底片比对（基准不存在：{ref}）")

    print("\n" + "-" * 52)
    bad = [n for n, ok in results if not ok]
    if bad:
        print(f"没过：{'、'.join(bad)}")
        if shots:
            print(f"底片留在 {out}，可以打开看差异图")
        return 1
    if shots:
        shutil.rmtree(out, ignore_errors=True)      # 通过了就不留临时图
    print(f"全部通过（{len(results)} 项）")
    for item in skipped:
        print(f"⚠ 没做：{item}")
    if skipped:
        print("   这一项不算失败，但上面的「全部通过」不含它——视觉改动等于没验。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
