"""工时计算核心（纯逻辑，不依赖 Qt，方便单元测试）。

规则
----
* 下班时刻由用户**直接指定**（rule.offwork，例如 18:00）。这是最贴近现实的一条：
  公司几点下班是定死的，不是"上班时间加八小时"算出来的。
* 没指定下班时刻时，下班 = 上班 + onsite_hours。这里的 onsite_hours 是**在岗总时长**
  （含午休）：在岗 8 小时、午休 1 小时 = 从上班到下班一共 8 小时，其中真正干活 7 小时。
  首次启动就是这条路径——按 9 小时在岗算出一个默认下班时间。
* 有效工时目标 = 上班→下班 的整段 − 落在午休里的那一段。所以午休改长了，
  有效工时自动变短，进度条不会因为改了设置就跳。
* 下班时刻早于上班时刻（跨天或笔误）时，自动退回按在岗时长推算，不会算出负数。
* 周六周日直接休息，不计时；不做节假日识别。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

# 状态
ST_WEEKEND = "weekend"      # 休息日
ST_UNSET = "unset"          # 今天还没设置上班时间
ST_BEFORE = "before"        # 还没到上班时间
ST_WORKING = "working"      # 正常计时
ST_LUNCH = "lunch"          # 午休中（暂停）
ST_OVERTIME = "overtime"    # 已过下班时间，加班中


def parse_hhmm(text: str, fallback: time) -> time:
    try:
        h, m = str(text).strip().split(":")
        return time(int(h) % 24, int(m) % 60)
    except Exception:
        return fallback


def fmt_hhmm(t: time | None) -> str:
    return "--:--" if t is None else f"{t.hour:02d}:{t.minute:02d}"


def overlap_minutes(a1: datetime, a2: datetime, b1: datetime, b2: datetime) -> float:
    lo = max(a1, b1)
    hi = min(a2, b2)
    return max(0.0, (hi - lo).total_seconds() / 60.0)


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


@dataclass
class Rule:
    onsite_hours: float = 9.0
    offwork: time | None = None     # 直接指定的下班时刻；None = 按在岗时长推算
    # 这个下班时刻是对着"几点上班"设的。弹性上班时当天上班时间一挪，
    # 下班就按同样的偏移量跟着挪——在岗时长不变，人不用每次再改一遍下班。
    offwork_anchor: time | None = None
    lunch_start: time = time(12, 0)
    lunch_end: time = time(13, 0)
    workdays: tuple = (1, 2, 3, 4, 5)

    @property
    def lunch_minutes(self) -> float:
        d = datetime.combine(date(2000, 1, 1), self.lunch_end) - datetime.combine(date(2000, 1, 1), self.lunch_start)
        return max(0.0, d.total_seconds() / 60.0)

    def lunch_overlap_minutes(self, begin: time, end: time) -> float:
        """[begin, end) 里撞上午休的那一段。只处理同一天，跨天由调用方兜底。"""
        lo = max(_minutes(begin), _minutes(self.lunch_start))
        hi = min(_minutes(end), _minutes(self.lunch_end))
        return max(0.0, float(hi - lo))

    def offwork_for(self, start: time) -> time | None:
        """当天这个上班时间对应的下班时刻。

        设过下班时刻就按"相对锚点的偏移"平移：锚点 8:30 → 17:30，今天 9:00 上班
        就是 18:00 下班，在岗时长一分钟不少。
        """
        if self.offwork is None:
            return None
        anchor = self.offwork_anchor
        if anchor is None or anchor == start:
            return self.offwork
        return shift_time(self.offwork, _minutes(start) - _minutes(anchor))

    def span_minutes(self, start: time) -> float:
        """在岗总时长（含午休）：上班到下班这一整段有多少分钟。

        指定了下班时刻就用那个跨度；没指定就用 onsite_hours。
        这是"几点能走"的唯一依据——午休也算在岗，所以不往里跳。
        """
        off = self.offwork_for(start)
        if off is not None:
            span = _minutes(off) - _minutes(start)
            if span >= 60:
                return float(span)
        return max(60.0, self.onsite_hours * 60.0)

    @property
    def net_minutes(self) -> float:
        """标准日有效工时（在岗总时长扣掉午休），累计与周视图拿它当基准。"""
        return max(30.0, self.onsite_hours * 60.0 - self.lunch_minutes)

    def target_minutes(self, start: time) -> float:
        """有效工时目标（已扣午休）。

        总跨度先由 span_minutes 定（指定了下班时刻就用它，否则按在岗总时长），
        再把落在里面的那段午休减掉——这才是要"干满"的数。
        """
        span = self.span_minutes(start)
        end = shift_time(start, span)
        return max(30.0, span - self.lunch_overlap_minutes(start, end))

    def is_workday(self, d: date) -> bool:
        return d.isoweekday() in self.workdays


def shift_time(t: time, minutes: float) -> time:
    total = (t.hour * 60 + t.minute + int(round(minutes))) % (24 * 60)
    return time(total // 60, total % 60)


def build_rule(cfg) -> Rule:
    sc = cfg.get("schedule", {})
    lunch_start = parse_hhmm(sc.get("lunch_start", "12:00"), time(12, 0))
    # 午休 = 开始 + 时长。lunch_minutes 是主键，老配置里只有 lunch_end 的，
    # 已经在 Config._migrate 里换算成时长，这里不必再判断。
    lunch_end = shift_time(lunch_start, float(sc.get("lunch_minutes", 60) or 0))
    # 下班时刻：设置里选过就用它；空字符串表示"还没选过"，交给在岗时长推算
    offwork = None
    text = str(sc.get("offwork_time") or "").strip()
    if ":" in text:
        hh, _, mm = text.partition(":")
        try:
            offwork = time(int(hh) % 24, int(mm) % 60)
        except ValueError:
            offwork = None
    # 下班时刻是"对着哪个上班时间"设的：老的配置里没这个键，就按默认上班时间算，
    # 这样弹性上班改了今天的上班时间，下班才会跟着平移。
    anchor_text = str(sc.get("offwork_anchor") or sc.get("default_work_start") or "")
    anchor = parse_hhmm(anchor_text, time(9, 0)) if ":" in anchor_text else None
    return Rule(
        onsite_hours=float(sc.get("onsite_hours", 9.0)),
        offwork=offwork,
        offwork_anchor=anchor,
        lunch_start=lunch_start,
        lunch_end=lunch_end,
        workdays=tuple(sc.get("workdays", [1, 2, 3, 4, 5])),
    )


def _lunch_window(day: date, rule: Rule) -> tuple[datetime, datetime]:
    return (
        datetime.combine(day, rule.lunch_start),
        datetime.combine(day, rule.lunch_end),
    )


def offwork_at(day: date, start: time, rule: Rule) -> datetime:
    """下班时刻。直接指定的优先，否则按在岗总时长（含午休）往后推。

    按在岗时长推算的那条不跳午休：在岗 8 小时就是 8 小时后打卡，
    午休本来就是这 8 小时里的一段。
    """
    begin = datetime.combine(day, start)
    off = rule.offwork_for(start)
    if off is not None:
        end = datetime.combine(day, off)
        if end > begin:          # 下班早于上班 = 跨天或填错了，退回按在岗时长推
            return end
    return begin + timedelta(minutes=rule.span_minutes(start))


def suggested_offwork(start: time, rule: Rule) -> time:
    """按在岗总时长（含午休）推一个下班时刻。

    只用来给设置界面垫一个初始值：用户还没选过下班时间时，按 9 小时在岗
    先算一个出来，他直接改那个数字就行。
    """
    naive = Rule(onsite_hours=rule.onsite_hours, offwork=None,
                 lunch_start=rule.lunch_start, lunch_end=rule.lunch_end,
                 workdays=rule.workdays)
    return offwork_at(date.today(), start, naive).time()


def worked_minutes(start_dt: datetime, until: datetime, rule: Rule) -> int:
    """已计有效工时（不含午休）。"""
    if until <= start_dt:
        return 0
    total = (until - start_dt).total_seconds() / 60.0
    l1, l2 = _lunch_window(start_dt.date(), rule)
    total -= overlap_minutes(start_dt, until, l1, l2)
    return max(0, int(total))


@dataclass
class Snapshot:
    state: str = ST_UNSET
    now: datetime | None = None
    work_start: time | None = None
    offwork: datetime | None = None
    remaining_minutes: int = 0      # 距离下班
    overtime_minutes: int = 0       # 今日已加班
    worked_minutes: int = 0         # 已计有效工时
    target_minutes: int = 480
    progress: float = 0.0
    to_work_minutes: int = 0        # 距离上班（before 状态用）
    lunch_left_minutes: int = 0     # 午休还剩多久

def snapshot(now: datetime, day_start: time | None, rule: Rule) -> Snapshot:
    day = now.date()
    s = Snapshot(now=now, work_start=day_start)

    if not rule.is_workday(day):
        s.state = ST_WEEKEND
        return s

    if day_start is None:
        s.state = ST_UNSET
        return s

    target = rule.target_minutes(day_start)
    s.target_minutes = int(target)
    start_dt = datetime.combine(day, day_start)
    off = offwork_at(day, day_start, rule)
    s.offwork = off

    if now >= off:
        s.state = ST_OVERTIME
        s.worked_minutes = int(target)
        s.progress = 1.0
        s.overtime_minutes = max(0, int((now - off).total_seconds() // 60))
        s.remaining_minutes = 0
        return s

    s.worked_minutes = worked_minutes(start_dt, now, rule)
    s.progress = min(1.0, s.worked_minutes / target) if target else 0.0
    s.remaining_minutes = max(0, int((off - now).total_seconds() // 60))

    l1, l2 = _lunch_window(day, rule)
    in_lunch = l1 <= now < l2
    if now < start_dt:
        s.state = ST_BEFORE
        s.to_work_minutes = max(0, int((start_dt - now).total_seconds() // 60))
        s.worked_minutes = 0
        s.progress = 0.0
    elif in_lunch:
        s.state = ST_LUNCH
        s.lunch_left_minutes = max(0, int((l2 - now).total_seconds() // 60))
        # 午休开始时已工作的时间（进度条冻结在这里）
        s.worked_minutes = worked_minutes(start_dt, l1, rule) if start_dt < l1 else 0
        s.progress = min(1.0, s.worked_minutes / target)
    else:
        s.state = ST_WORKING
    return s


def day_overtime(day: date, start: time | None, until: datetime, rule: Rule) -> int:
    """某一天的加班分钟数（用于跨天结算与历史记录）。"""
    if start is None or not rule.is_workday(day):
        return 0
    off = offwork_at(day, start, rule)
    if until <= off:
        return 0
    day_end = datetime.combine(day, time(23, 59, 59))
    return max(0, int((min(until, day_end) - off).total_seconds() // 60))


def humanize(minutes: int) -> str:
    """把分钟数说成人话。词随语言走，中文是"3 小时 20 分钟"，英文是"3h 20m"。"""
    from .i18n import t

    minutes = max(0, int(minutes))
    h, m = divmod(minutes, 60)
    if h and m:
        return t("{h} 小时 {m} 分钟", h=h, m=m)
    if h:
        return t("{h} 小时", h=h)
    return t("{m} 分钟", m=m)
