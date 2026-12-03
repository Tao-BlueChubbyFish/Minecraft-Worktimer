"""工时规则的边界测试（纯逻辑：不碰 Qt、不读用户配置、不写文件）。

engine.py 是「几点能走、干了多久」的唯一来源，改它风险最高；而 `_selftest`
主要测界面状态（木牌、进度、里程碑）。两者的边界不重叠：跨午休、跨天下班、
弹性上班平移、指定下班时刻、周末、未设上班，这些只在这里钉住。

    python tools/_test_engine.py     # 全部通过打印 ALL OK
"""
from __future__ import annotations

import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import engine                                                # noqa: E402
from app.engine import Rule                                           # noqa: E402

_ok = 0
_bad: list[str] = []


def check(name: str, got, want) -> None:
    global _ok
    if got == want:
        _ok += 1
        print(f"  {name:34s} ok")
    else:
        _bad.append(f"{name}: 得到 {got!r}，期望 {want!r}")
        print(f"  {name:34s} FAIL  得到 {got!r}，期望 {want!r}")


def main() -> int:
    base = Rule()                       # 9 小时在岗，午休 12:00-13:00

    print("时间解析与格式化")
    check("parse 09:30", engine.parse_hhmm("09:30", time(0, 0)), time(9, 30))
    check("parse 25:00 取模", engine.parse_hhmm("25:00", time(0, 0)), time(1, 0))
    check("parse 垃圾串回落", engine.parse_hhmm("abc", time(7, 7)), time(7, 7))
    check("fmt None", engine.fmt_hhmm(None), "--:--")
    check("fmt 09:05", engine.fmt_hhmm(time(9, 5)), "09:05")

    print("区间重叠")
    d = datetime(2026, 12, 1, 9, 0)
    check("完全包含", engine.overlap_minutes(d, d + timedelta(hours=8),
                                            d + timedelta(hours=1), d + timedelta(hours=3)), 120.0)
    check("部分相交", engine.overlap_minutes(d, d + timedelta(hours=2),
                                            d + timedelta(hours=1), d + timedelta(hours=3)), 60.0)
    check("首尾相接为 0", engine.overlap_minutes(d, d + timedelta(hours=1),
                                              d + timedelta(hours=1), d + timedelta(hours=2)), 0.0)

    print("午休")
    check("午休 60 分钟", base.lunch_minutes, 60.0)
    check("全程撞午休", base.lunch_overlap_minutes(time(9, 0), time(18, 0)), 60.0)
    check("午休后上班不重叠", base.lunch_overlap_minutes(time(13, 0), time(18, 0)), 0.0)
    check("只撞后半段", base.lunch_overlap_minutes(time(12, 30), time(12, 45)), 15.0)
    check("两端都超出", base.lunch_overlap_minutes(time(11, 0), time(13, 30)), 60.0)

    print("下班时刻：直接指定 / 弹性平移 / 推算")
    check("没设下班", base.offwork_for(time(9, 0)), None)
    fixed = Rule(offwork=time(17, 30), offwork_anchor=None)
    check("设了但没锚点", fixed.offwork_for(time(9, 0)), time(17, 30))
    flex = Rule(offwork=time(17, 30), offwork_anchor=time(8, 30))
    check("晚半小时上班→晚半小时走", flex.offwork_for(time(9, 0)), time(18, 0))
    check("早半小时上班→早半小时走", flex.offwork_for(time(8, 0)), time(17, 0))

    print("在岗跨度与目标工时")
    check("默认 9 小时=540", base.span_minutes(time(9, 0)), 540.0)
    check("指定下班：9:00→17:30", fixed.span_minutes(time(9, 0)), 510.0)
    check("下班早于上班→退回时长", Rule(offwork=time(17, 30)).span_minutes(time(18, 0)), 540.0)
    check("目标=跨度-午休", base.target_minutes(time(9, 0)), 480.0)
    check("指定下班 450", fixed.target_minutes(time(9, 0)), 450.0)
    check("午休后才上班不扣", base.target_minutes(time(13, 0)), 540.0)
    check("净工时=在岗-午休", base.net_minutes, 480.0)
    check("没午休时净工时=在岗", Rule(lunch_start=time(12, 0), lunch_end=time(12, 0)).net_minutes, 540.0)

    print("时间平移")
    check("23:30 +60 跨天", engine.shift_time(time(23, 30), 60), time(0, 30))
    check("00:30 -60 回退", engine.shift_time(time(0, 30), -60), time(23, 30))

    print("下班时刻（datetime）")
    day = date(2026, 12, 1)             # 周二，工作日
    check("按指定时刻", engine.offwork_at(day, time(9, 0), fixed),
          datetime(2026, 12, 1, 17, 30))
    check("按在岗时长推", engine.offwork_at(day, time(9, 0), base),
          datetime(2026, 12, 1, 18, 0))
    check("指定时刻早于上班→按时长推", engine.offwork_at(day, time(18, 0),
                                                      Rule(offwork=time(17, 30))),
          datetime(2026, 12, 1, 18, 0) + timedelta(minutes=540))

    print("已计有效工时")
    s9 = datetime(2026, 12, 1, 9, 0)
    check("干到 12:00", engine.worked_minutes(s9, datetime(2026, 12, 1, 12, 0), base), 180)
    check("干到 13:00 扣午休", engine.worked_minutes(s9, datetime(2026, 12, 1, 13, 0), base), 180)
    check("干到 14:00", engine.worked_minutes(s9, datetime(2026, 12, 1, 14, 0), base), 240)
    check("午休中间进出", engine.worked_minutes(datetime(2026, 12, 1, 11, 0),
                                              datetime(2026, 12, 1, 13, 30), base), 90)
    check("倒退时间→0", engine.worked_minutes(s9, s9 - timedelta(minutes=5), base), 0)

    print("一天的状态")
    snap = engine.snapshot(datetime(2026, 12, 5, 10, 0), time(9, 0), base)   # 周六
    check("周末", snap.state, engine.ST_WEEKEND)
    snap = engine.snapshot(datetime(2026, 12, 1, 10, 0), None, base)
    check("没设上班", snap.state, engine.ST_UNSET)
    snap = engine.snapshot(datetime(2026, 12, 1, 8, 0), time(9, 0), base)
    check("上班前还剩 60 分", (snap.state, snap.to_work_minutes), (engine.ST_BEFORE, 60))
    snap = engine.snapshot(datetime(2026, 12, 1, 12, 30), time(9, 0), base)
    check("午休中剩 30 分", (snap.state, snap.lunch_left_minutes), (engine.ST_LUNCH, 30))
    snap = engine.snapshot(datetime(2026, 12, 1, 10, 0), time(9, 0), base)
    check("工作中", (snap.state, snap.worked_minutes, snap.target_minutes),
          (engine.ST_WORKING, 60, 480))
    snap = engine.snapshot(datetime(2026, 12, 1, 18, 45), time(9, 0), base)
    check("下班后加 45 分", (snap.state, snap.overtime_minutes, snap.progress),
          (engine.ST_OVERTIME, 45, 1.0))

    print("加班结算")
    check("没到下班", engine.day_overtime(day, time(9, 0), datetime(2026, 12, 1, 17, 0), base), 0)
    check("晚 30 分", engine.day_overtime(day, time(9, 0), datetime(2026, 12, 1, 18, 30), base), 30)
    check("跨天只算到 23:59", engine.day_overtime(day, time(9, 0),
                                              datetime(2026, 12, 2, 2, 0), base), 359)
    check("周末不算", engine.day_overtime(date(2026, 12, 5), time(9, 0),
                                       datetime(2026, 12, 5, 20, 0), base), 0)
    check("没设上班不算", engine.day_overtime(day, None, datetime(2026, 12, 1, 20, 0), base), 0)

    print("人话")
    check("0 分钟", engine.humanize(0), "0 分钟")
    check("60 → 1 小时", engine.humanize(60), "1 小时")
    check("90 → 1 小时 30 分钟", engine.humanize(90), "1 小时 30 分钟")
    check("负数当 0", engine.humanize(-5), "0 分钟")

    print()
    if _bad:
        print(f"失败 {len(_bad)} 条：")
        for b in _bad:
            print("  -", b)
        return 1
    print(f"ALL OK（{_ok} 条）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
