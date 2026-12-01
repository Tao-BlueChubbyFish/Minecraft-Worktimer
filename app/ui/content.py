"""文字内容：标题、大数字、两排小字、每日一句、问候语，以及「加班了多久」。"""
from __future__ import annotations

import time as _time
from datetime import datetime, time
from .. import engine, i18n, quotes
from ..i18n import t


def _gap_unit() -> int:
    """数字与单位之间的空隙（物理像素）。

    中文「小时」两个字自带内边距，留 5px 才不挤；英文只有 h / m 一个字母，
    同样留 5px 就成了 `02 h`——看着像排版错了，所以贴到 2px。
    """
    return 2 if i18n.language() == "en" else 5


def _gap_seg() -> int:
    """两段时间之间的空隙：英文单位短，段与段要多让一点才分得开。"""
    return 7 if i18n.language() == "en" else 4


class ContentMixin:

    def _content(self) -> dict:
        """在基础文案上补一句顶部问候（F3），其余逻辑不变。"""
        c = self._content_base()
        c["title"] = self._greeting()
        c["foot_right_gold"] = self._fx_kind == "ms"
        return c


    def _content_base(self) -> dict:
        snap = self.snap
        pal = self.pal
        S = self.S
        # 小档窄（168 单位），大数字按标准档那档就会顶到两边，收一格
        k = max(2, S * 2 - 1) if self._compact else max(2, S * 2)
        cjk_u = 12
        st = snap.state

        if st == engine.ST_WEEKEND:
            # 星期名跟着语言走（英文 Mon/Tue…，中文 周一/周二…）
            wd = i18n.week_names()[snap.now.weekday()] if snap.now else ""
            return {
                "label": t("今天不用上班"),
                "value": [("c", t("休息日"), 14)],
                "foot_left": f"{wd} · " + t("周末愉快"),
                "foot_right": "",
                "progress": 0.0,
                "value_color": pal["text"],
            }

        if st == engine.ST_UNSET:
            return {
                "label": t("还没登记今天的上班时间"),
                "label_short": t("还没设置上班时间"),
                "value": [("c", t("未设置"), 14)],
                "foot_left": t("点右上角按钮 或 右键菜单设置"),
                "foot_right": "",
                "progress": 0.0,
                "value_color": pal["warn"],
            }

        if st == engine.ST_LUNCH:
            left = t("午休 {x}-{y}", x=engine.fmt_hhmm(self.rule.lunch_start),
                     y=engine.fmt_hhmm(self.rule.lunch_end))
            return {
                "label": t("先把饭吃了"),
                "value": [("c", t("休息中"), 14)],
                "foot_left": f"{left} · " + t("还有 {x}", x=engine.humanize(snap.lunch_left_minutes)),
                "foot_right": f"{int(round(snap.progress * 100))}%",
                "progress": snap.progress,
                "paused": True,
                "label_color": pal["warn"],
                "value_color": pal["warn"],
            }

        if st == engine.ST_OVERTIME:
            off = engine.fmt_hhmm(self.offwork_time())
            choice = self._evening_choice

            # 庆祝那 5 秒：数字行让位给木牌，别和祝贺语叠在一起
            if choice == "home" and self._fx_kind == "home":
                return {"label": "", "label_short": t("收工"), "value": [],
                        "foot_left": t("下班 {x}", x=off), "foot_right": "",
                        "progress": 1.0}

            # 选了「回家」：不再计加班，改成一句收尾——今天干了多久、几点下的班
            if choice == "home":
                total = int(snap.worked_minutes or snap.target_minutes)
                h, m = divmod(total, 60)
                value = []
                if h:
                    value += [("b", f"{h:02d}", k), ("g", _gap_unit()), ("c", t("小时"), cjk_u), ("g", _gap_seg())]
                value += [("b", f"{m:02d}", k), ("g", _gap_unit()), ("c", t("分钟"), cjk_u)]
                return {
                    "label": t("今天干了"),
                    "value": value,
                    "foot_left": t("下班 {x} · 明天见", x=off),
                    "foot_right": "OK",
                    "progress": 1.0,
                    "label_color": pal["accent"],
                    "value_color": pal["text"],
                }

            # 还没决定：数字行让位给木牌（牌上写字、可点）
            if choice is None:
                return {
                    "label": "",
                    "label_short": t("到点了"),
                    "value": [],
                    "foot_left": t("下班 {x}", x=off),
                    "foot_right": "OT",
                    "progress": 1.0,
                }

            ot = snap.overtime_minutes
            h, m = divmod(ot, 60)
            value = []
            if h:
                value += [("b", f"{h:02d}", k), ("g", _gap_unit()), ("c", t("小时"), cjk_u), ("g", _gap_seg())]
            value += [("b", f"{m:02d}", k), ("g", _gap_unit()), ("c", t("分钟"), cjk_u)]
            return {
                "label": t("加班中"),
                "value": value,
                "foot_left": t("下班 {x} · 早点回家", x=off),
                "foot_right": "OT",
                "progress": 1.0,
                "label_color": pal["warn"],
                "value_color": pal["warn"],
            }

        if st == engine.ST_BEFORE:
            m = snap.to_work_minutes
            h, mm = divmod(m, 60)
            value = []
            if h:
                value += [("b", f"{h:02d}", k), ("g", _gap_unit()), ("c", t("小时"), cjk_u), ("g", _gap_seg())]
            value += [("b", f"{mm:02d}", k), ("g", _gap_unit()), ("c", t("分钟"), cjk_u)]
            return {
                "label": t("距离上班"),
                "value": value,
                "foot_left": t("上班 {x} · 下班 {y}",
                               x=engine.fmt_hhmm(snap.work_start),
                               y=engine.fmt_hhmm(self.offwork_time())),
                "foot_right": f"{int(round(snap.progress * 100))}%",
                "progress": snap.progress,
                "value_color": pal["text_dim"],
            }

        # 正常计时
        with_secs = self._with_seconds()
        if with_secs and snap.offwork is not None and snap.now is not None:
            total = (snap.offwork - snap.now).total_seconds()
        else:
            total = snap.remaining_minutes * 60
        value = self._countdown_value(total, k, cjk_u, with_secs)
        return {
            "label": t("距离下班"),
            "value": value,
            "foot_left": t("上班 {x} · 下班 {y}",
                           x=engine.fmt_hhmm(snap.work_start),
                           y=engine.fmt_hhmm(self.offwork_time())),
            "foot_right": f"{int(round(snap.progress * 100))}%",
            "progress": snap.progress,
            "value_color": pal["text"],
        }


    def _with_seconds(self) -> bool:
        """倒计时是否精确到秒。小档只有 168 单位宽，三段挤不下，只在完整布局生效。"""
        return (not self._compact) and bool(self.cfg.get("ui.countdown_seconds", False))

    def _countdown_value(self, total_seconds: float, k: int, cjk_u: int,
                         with_secs: bool) -> list[tuple]:
        """剩余时间拼成「时 / 分（/ 秒）」：带秒时才画第三段。"""
        total = max(0, int(total_seconds))
        h, rem = divmod(total, 3600)
        m, sec = divmod(rem, 60)
        value: list[tuple] = []
        if h:
            value += [("b", f"{h:02d}", k), ("g", _gap_unit()), ("c", t("小时"), cjk_u), ("g", _gap_seg())]
        value += [("b", f"{m:02d}", k), ("g", _gap_unit()), ("c", t("分钟"), cjk_u)]
        if with_secs:
            value += [("g", _gap_seg()), ("b", f"{sec:02d}", k), ("g", _gap_unit()), ("c", t("秒"), cjk_u)]
        return value

    def _live_overtime(self) -> int:
        """实时加班分钟：已经选过「回家」就不该再往累计里记。"""
        if self.snap.state == engine.ST_OVERTIME and self._evening_choice == "home":
            return 0
        return int(self.snap.overtime_minutes)


    def _greeting(self) -> str:
        # 天气提示排在问候前面：它只在用户刚保存地名后出现 8 秒，
        # 是"我认的是哪个地方"的确认，比问候重要；也不受问候开关管
        # （关掉问候的人更需要知道天气取自哪儿）。
        if self._hint_text and _time.perf_counter() < self._hint_until:
            return self._hint_text
        if not self.cfg.get("ui.fx.greeting", True):
            return t("工作计时")
        if self._greet_text and _time.perf_counter() < self._greet_until:
            return self._greet_text
        return quotes.greeting(self.snap.state, self.snap.now or datetime.now(),
                               self.rule.lunch_start, self._evening_choice)


    def _quote_text(self) -> str:
        """当天那句：同一天恒定，跨天自动换；关掉 ui.quote 就整行不画。"""
        if not self.cfg.get("ui.quote", True):
            return ""
        salt = int(getattr(self, "_quote_salt", 0))
        if self._quote_day == (self._day, salt):
            return self._quote
        shuffle = bool(self.cfg.get("ui.quote_shuffle", True))
        self._quote = quotes.for_day(self._day, self.cfg.get("ui.quotes"), shuffle, salt)
        self._quote_day = (self._day, salt)
        return self._quote


    def offwork_time(self) -> time | None:
        if self.snap and self.snap.offwork:
            return self.snap.offwork.time()
        start = self.store.work_start(self._day)
        if start is None:
            return None
        return engine.offwork_at(self._day, start, self.rule).time()

    # ---------------------------------------------------------------- 命中区
