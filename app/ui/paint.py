"""画面绘制：整窗画面、木牌、两个选项、庆祝动画的组装与坐标。"""
from __future__ import annotations

import math
import time as _time
from datetime import datetime
from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QPainter
from .. import engine, pixel_font, quotes, theme, weather
from ..i18n import t


def _hmm(minutes: int) -> str:
    """分钟 → `H:MM`。mini 档的悬浮提示只有 11 单位高、还得让开右边两个键，
    写「2 小时 40 分钟」放不下，这里只留最短的可读形式。"""
    m = max(0, int(minutes))
    return f"{m // 60}:{m % 60:02d}"


class PaintMixin:

    def _plank_metrics(self) -> tuple[str, int, int, int]:
        """(文案, 字号, 宽, 高)——绘制和命中区都从这里取，避免两处算不一致。"""
        text = self._plank_text or quotes.plank_text(self._day)
        if self._compact:
            th, pad_x, hu = 9, 12, 14
        else:
            th, pad_x, hu = 13, 20, 18
        tw, _ = pixel_font.measure_cjk(text, self.u(th), self.family, bold=True)
        return text, th, tw + self.u(pad_x), self.u(hu)


    def _plank_rect_px(self) -> QRect:
        """木牌在"顶栏下沿 ~ 进度条上沿"这条带子里**垂直居中**。

        以前是贴着数值行底边摆的，整块偏低，上方空一大片、下方挤着条子。
        """
        _text, _th, w, h = self._plank_metrics()
        L = self._layout()
        top = self.u(L.get("header", 0))
        bot = self.u(L["bar_y"])
        y = top + max(0, (bot - top - h) // 2)
        return QRect((self.u(self.W_UNITS) - w) // 2, y, w, h)


    def _choice_rects_px(self) -> tuple[QRect, QRect]:
        wpx = self.u(self.W_UNITS)
        if self._compact:                     # 小档没有底栏，两个按钮挤在数值行
            pad, gap, y, h = self.u(6), self.u(5), self.u(19), self.u(14)
        else:
            # 凹槽从进度条下沿铺到窗口底，按钮在槽里**居中**——写死 +4/18 的话，
            # 窗口一矮就顶出底边（106→103 那次，按钮正好贴到窗口最下沿）。
            L = self._layout()
            top = L["bar_y"] + L["bar_h"] + 1
            bot = self.H_UNITS - 3
            inset = max(1, min(3, (bot - top - 12) // 2))
            pad, gap = self.u(10), self.u(8)
            y = self.u(top + inset)
            h = self.u(max(12, bot - top - 2 * inset))
        bw = (wpx - 2 * pad - gap) // 2
        return (QRect(pad, y, bw, h),
                QRect(pad + bw + gap, y, bw, h))


    def _draw_plank(self, p: QPainter, S: int, pal: dict) -> None:
        text, th, _w, _h = self._plank_metrics()
        r = self._plank_rect_px()
        gold = self._fx_kind == "home"
        theme.draw_plank(p, r.x(), r.y(), r.width(), r.height(), S, pal, text,
                         self.family, hot=self._plank_hover, gold=gold, text_h=th)
        # 可点的暗示：右端一颗慢慢闪的小箭头（不写字，靠动作提示）
        if not self._evening_choice and not self._offer_open:
            if self._plank_hover or int(_time.perf_counter() * 1.4) % 2 == 0:
                col = QColor(pal["accent"]).lighter(118)
                ax = r.right() + 3 * S
                ay = r.center().y()
                for i in range(3):
                    theme.fill(p, ax + i * S, ay - (2 - i) * S, S, S, col)
                    theme.fill(p, ax + i * S, ay + (2 - i) * S, S, S, col)


    def _draw_choices(self, p: QPainter, S: int, pal: dict, W: int) -> None:
        if not self._compact:
            # 面板整块落在进度条下方：以前它从条子中间开始盖，把泥土那一截切掉了。
            pad = self.u(8)
            top = self.u(self._layout()["bar_y"] + self._layout()["bar_h"] + 1)
            hgt = self.u(self.H_UNITS - 3) - top
            theme.draw_sunken(p, pad, top, W - 2 * pad, hgt, S, pal)
        for i, r in enumerate(self._choice_rects_px()):
            theme.draw_choice(p, r.x(), r.y(), r.width(), r.height(), S, pal,
                              t("回家") if i == 0 else t("再干会儿"), self.family,
                              primary=(i == 0), hover=(self._choice_hover == i))


    def _draw_celebrate(self, p: QPainter, W: int, H: int, S: int) -> None:
        """回家那一刻的 5 秒：三支火箭从草地里窜出来、越过条子炸开，彩纸往下飘。

        起手不铺白闪：整窗提亮一下等于把界面洗掉一帧，看着像闪屏而不是庆祝。
        """
        theme.draw_confetti(p, W, H, S, self._fx_t, self._day.toordinal(), top=0, count=44)
        # 只放两支、避开正中：中间那块让给木牌，三支一起上会把牌面糊掉
        self._draw_rockets(p, W, S, self._fx_t,
                           ((0.16, 0.00, 12, "#ffd75e", 12.0),
                            (0.84, 0.16, 12, "#f4a8c0", 11.0)))

    def _draw_burst(self, p: QPainter, W: int, H: int, S: int) -> None:
        """到点那一发：只放一支，落点跟着日子换，别天天同一处炸。

        到点时数字行本来就是空的（话都在木牌上），烟花可以往上炸得舒展些。
        """
        seed = self._day.toordinal()
        fx = 0.26 + (seed * 37 % 44) / 100.0
        col = ("#ffd75e", "#9ec5ff", "#f4a8c0", "#b6f0a0")[seed % 4]
        self._draw_rockets(p, W, S, self._fx_t, ((fx, 0.0, 16, col, 17.0),), high=True)

    def _draw_rockets(self, p: QPainter, W: int, S: int, t: float, plan,
                      high: bool = False) -> None:
        """火箭上升 → 在条子上方炸开。

        炸点高度取 bar_y 往上 `up_u` 个单位：条子里那点天空炸不开，
        必须让烟花越过条子，否则只有一小团。
        """
        L = self._layout()
        gy = self.u(L["bar_y"] + L["bar_h"]) - 3 * S       # 草地表面
        rise = 0.26
        for fx, delay, up_u, col, rad in plan:
            tt = t - delay
            if tt < 0:
                continue
            x = int(W * fx)
            if self._mini:
                # 只有条子那么高的窗口：炸点越过条子，靠临时净空才装得下
                top = max(2 * S, self.u(L["bar_y"] - up_u))
            elif high:
                # 到点那一发：数字行是空的，炸在条子上方那块留白里
                top = self.u(L["bar_y"]) - 9 * S
            else:
                # 完整布局里条子上面就是字和木牌，炸点贴着条子上沿，别糊一行字
                top = self.u(L["bar_y"]) - 2 * S
                rad *= 0.85
            if tt < rise:
                k = tt / rise
                y = int(gy - (gy - top) * k)
                self._draw_rocket(p, x, y, S, QColor(col))
                if k < 0.5:                      # 离地那一下把土顶出来
                    self._draw_dirt(p, x, gy, S, k / 0.5)
            else:
                bt = (tt - rise) / 0.55
                if bt <= 1.0:
                    theme.draw_firework(p, x, top, S, bt, QColor(col), radius=rad)

    def _draw_rocket(self, p: QPainter, x: int, y: int, S: int, col: QColor) -> None:
        """上升中的火箭：2×2 亮核 + 三格尾焰，越往下越暗，像一段拖着烟的亮点。"""
        theme.fill(p, x - S, y, 2 * S, 2 * S, QColor("#fff6d0"))
        theme.fill(p, x - S, y + 2 * S, 2 * S, S, col)
        theme.fill(p, x - S, y + 3 * S, 2 * S, S, col.darker(140))
        theme.fill(p, x - S, y + 4 * S, S, S, col.darker(175))

    def _draw_dirt(self, p: QPainter, x: int, gy: int, S: int, k: float) -> None:
        """被顶出来的几块泥土，抛物线落回草里——条子像被撞了一下。"""
        if not 0.0 <= k <= 1.0:
            return
        col = QColor(self.pal["dirt"][1])
        dark = QColor(self.pal["dirt"][0])
        for dx, up, lag in ((-4, 6, 0.0), (3, 7, 0.12), (-1, 5, 0.24), (5, 4, 0.36)):
            kk = max(0.0, min(1.0, (k - lag) / 0.64))
            if kk <= 0.0:
                continue
            px = x + int(dx * S * (0.5 + kk))
            py = gy - int(up * S * math.sin(kk * math.pi))
            theme.fill(p, px, py, S, S, col if kk < 0.5 else dark)

    # ---------------------------------------------------------------- 绘制


    def render_canvas(self, p: QPainter, w: int, h: int) -> None:
        S = self.S
        pal = self.pal
        W = w
        H = h
        L = self._layout()
        content = self._content()

        if self._mini:
            self._render_mini(p, W, H, S, content)
            return

        # 像素投影（右下 2 单位的硬阴影，比模糊阴影更像原版）
        off = 2 * S
        p.fillRect(QRect(off, off, W, H), QColor(0, 0, 0, 48))

        theme.draw_panel(p, 0, 0, W, H, S, pal, kind="panel")

        # 顶部草皮：冬天的雪在标题这一带压薄，否则白字压在白雪上读不出来。
        # 标题要先算宽度，草皮才知道该让开哪一段，所以这段量字的逻辑提前到画草皮之前。
        hh = self.u(L["header"])
        btn = self._btn_rect_px()
        tray = self._tray_rect_px()
        # 紧凑档没有标签行，标题位改放状态文案（省一行高度）；长文案自动降档字号
        if self._compact:
            title_text = content.get("label_short") or content["label"]
        else:
            title_text = content.get("title") or "工作计时"
        tx = self.u(L["title_x"])
        avail_t = max(1, tray.x() - tx - self.u(4))
        # 标题不加粗、比正文小一档：草皮是实心绿带，粗体白字压上去像贴纸（2026-11-28 用户要求）
        tsize = L["title"]
        # 真像素字体自带合理的字距和笔画；宋体那套要"挤一点 + 加粗一点"才像点阵
        pixel_font_active = pixel_font.is_bundled_family(self.family)
        track_px = 0 if pixel_font_active else max(1, S // 2)
        tw, _th = pixel_font.measure_cjk(title_text, self.u(tsize), self.family,
                                         tracking=track_px)
        while tsize > 8 and tw > avail_t:
            tsize -= 1
            tw, _th = pixel_font.measure_cjk(title_text, self.u(tsize), self.family,
                                             tracking=track_px)
        # 缩到最小号仍放不下（长地名「天气取自 巴登-符腾堡 斯图加特」、长问候）：
        # 截断补省略号。让 clip 去切会把字切掉半边，比少了后半句更难看。
        if tw > avail_t:
            cut = title_text
            while cut and tw > avail_t:
                cut = cut[:-1]
                tw, _th = pixel_font.measure_cjk(cut + "…", self.u(tsize),
                                                 self.family, tracking=track_px)
            title_text = cut + "…" if cut else ""
        # 雪厚跟着当天的天：大雪最厚、小雪次之、晴阴只留一层残雪。
        # 接了真实天气之后气温说了算：>4℃ 不积雪，0~4℃ 积薄一层，≤0℃ 照常厚。
        # 只在冬天积雪是"随机天气"时代的规矩；真实天气下十一月就能下雪（北方），
        # 那时天上飘着雪、顶栏却没积雪就不对了，所以下雪天也照积。
        today_w = weather.weather_of(self._day)
        snow_cap = None
        if (pal.get("_season") or "") == "winter" or today_w in weather.SNOWY:
            snow_cap = {weather.BLIZZARD: 12, weather.SNOWY: 10,
                        weather.CLOUDY: 6}.get(today_w, 5)
            temp = weather.temperature()
            if temp is not None:
                if temp > 4:
                    snow_cap = 0
                elif temp > 0:
                    snow_cap = min(snow_cap, 5)
        # 左上角那个草方块是斜的，雪从四个角露出来就像被冻在冰里——那一整段不积雪、不挂冰凌。
        # 方块和标题之间本来就没几格，留一点点雪只会变成孤零零的一撮，所以一直清到标题起头。
        head_pal = {**pal, "grass": pal.get("grass_head") or pal["grass"]}
        theme.draw_grass_strip(p, W, hh, S, head_pal, keep_clear=(tx - S, tx + tw + S),
                               snow_cap=snow_cap,
                               skip=(0, tx - S))
        # 草皮与面板之间那道横线：1 单位在 2 倍屏上只有 2px，混在土色里等于没有。
        # 直接压成两单位纯黑——它是这条窗口的"分界"，宁可粗一点也要一眼看见。
        theme.fill(p, 0, hh, W, 2 * S, QColor(pal["outline"]))

        # 图标 + 标题 / 状态文案 + 右上角菜单按钮：三者共用草皮带的一条中线
        icon_u = L["icon"]
        theme.draw_image_outlined(p, self.u(7 if not self._compact else 5),
                                  self.u((L["header"] - icon_u) // 2),
                                  self.u(icon_u), theme.iso_block(pal), S, pal,
                                  outline=False)

        theme.draw_button(p, btn.x(), btn.y(), btn.width(), btn.height(), S, pal,
                          pressed=self._press_btn, hover=self._hover_btn)
        # 按下去的图标跟着凹 1 单位：只让边框反过来（凸→凹）在这么小的钮上不够读
        gear_px = max(9, btn.height() - 4 * S)      # 图标按物理像素画，比 1 单位更细
        theme.draw_gear_icon(p, btn.x() + (btn.width() - gear_px) // 2,
                             btn.y() + (btn.height() - gear_px) // 2
                             + (S if self._press_btn else 0), gear_px,
                             QColor(pal["outline"]))

        # 收起键：挨在菜单键左边，样式一致，只是图标换成"箭头落进托盘"
        tray = self._tray_rect_px()
        theme.draw_button(p, tray.x(), tray.y(), tray.width(), tray.height(), S, pal,
                          pressed=self._press_tray, hover=self._hover_tray)
        theme.draw_tray_icon(p, tray.x() + (tray.width() - 9 * S) // 2,
                             tray.y() + (tray.height() - 9 * S) // 2
                             + (S if self._press_tray else 0), S,
                             QColor(pal["outline"]))

        # 按墨迹居中：不同字号下墨迹上下留白一致，不会像以前那样顶到上边框
        p.save()
        p.setClipRect(QRect(tx, self.u(1), avail_t, max(1, hh - self.u(2))))
        pixel_font.draw_cjk_vcenter(p, tx, 0, hh, title_text, self.u(tsize),
                                    QColor(pal["text_on_grass"]), self.family,
                                    shadow=QColor(pal["text_shadow"]),
                                    dilate=0 if pixel_font_active else 1,
                                    tracking=track_px)
        p.restore()

        # ---- 正文
        pad = self.u(L["pad"])
        center_x = W // 2
        cx_right = W - pad

        # 小标签（居中，仅完整布局）
        if L["label_size"]:
            label_size = L["label_size"]
            _, lh = pixel_font.measure_cjk(content["label"], self.u(label_size),
                                           self.family, bold=True)
            pixel_font.draw_cjk(p, 0, self.u(L["label_bottom"]) - lh,
                                content["label"], self.u(label_size),
                                QColor(content.get("label_color", pal["text_dim"])),
                                self.family, bold=True, align="center", max_w=W)

        # 主数值：浅色面板上用纯黑，深色配色用正文色
        light_panel = QColor(theme.c(pal, "panel")).lightnessF() > 0.55
        vcol = content.get("value_color")
        value_col = QColor(vcol) if vcol else QColor("#000000" if light_panel
                                                     else pal["text"])
        # 不加投影：灰底上那圈浅色影子会把点阵字糊成一坨（用户 2026-11-26 否掉）
        self._draw_items(p, center_x, self.u(L["value_bottom"]),
                         self._fit_value(content["value"], W - 2 * pad), value_col)

        # 进度条（比正文宽 4 单位：左右各缩 4，天空和花海都多一点地方）
        self._paint_bar(p, content)

        # 底部一行（仅完整布局）
        if L["foot_bottom"]:
            foot_bottom = self.u(L["foot_bottom"])
            right = content.get("foot_right", "")
            rk = max(2, int(round(S * 1.6)))         # 右侧点阵跟左边中文差不多高
            rw = pixel_font.text_width(right, rk) if right else 0
            avail = cx_right - pad - (rw + 3 * S if right else 2 * S)
            fsize = L.get("foot_size", 10)
            fh = self.u(fsize)
            while fsize > 8:                         # 放不下就降一档字号，绝不挤到框外
                fw, fh = pixel_font.measure_cjk(content["foot_left"], self.u(fsize),
                                                self.family, bold=True)
                if fw <= avail:
                    break
                fsize -= 1
            fw, fh = pixel_font.measure_cjk(content["foot_left"], self.u(fsize),
                                            self.family, bold=True)
            pixel_font.draw_cjk(p, pad, foot_bottom - fh, content["foot_left"],
                                self.u(fsize), QColor(pal["text_dim"]), self.family,
                                bold=True)
            if right:
                gold = bool(content.get("foot_right_gold"))
                ty = foot_bottom - pixel_font.text_height(rk)
                if gold:      # 里程碑：先描一层深金影，再压亮金，灰底上也跳得出来
                    pixel_font.draw_bits(p, cx_right - rw + S // 2, ty + S // 2,
                                         right, rk, QColor("#8a6b1f"))
                pixel_font.draw_bits(p, cx_right - rw, ty, right, rk,
                                     QColor("#ffd75e") if gold else QColor(pal["text_dim"]))

        # 每日一句：固定占一行（进度条与底栏之间），跨天自动换；小档不显示
        qb = L.get("quote_bottom", 0)
        if qb:
            qtext = self._quote_text()
            if qtext:
                # 引用行左右只留 4 单位（正文是 12）：名句原文普遍偏长，多出的
                # 32px 让 15~16 字的原句仍能用 22px 点阵，长句也能少降一档字号
                avail_q = W - 2 * self.u(4)
                qsize = L.get("quote_size", 11)
                # 每日一句是成句的文字，不用像素字体：12px 格子排整句太费眼。
                rf = self.read_family
                qw, qh = pixel_font.measure_cjk(qtext, self.u(qsize), rf)
                while qsize > 8 and qw > avail_q:      # 自定义长句也不越框
                    qsize -= 1
                    qw, qh = pixel_font.measure_cjk(qtext, self.u(qsize), rf)
                # 宋体的常规笔画比周围的像素字细一档，压 1px 补上重量，仍比合成粗体清楚
                pixel_font.draw_cjk(p, 0, self.u(qb) - qh, qtext, self.u(qsize),
                                    theme.quote_color(pal), rf, dilate=1,
                                    align="center", max_w=W)

        # ---- 收工流程的覆盖层：不参与布局，只在到点之后叠上来
        if self.snap.state == engine.ST_OVERTIME:
            # 到点那 2.6 秒先放烟花，木牌等烟花散完再立——两样一起上会互相挡
            if not self._compact and self._fx_kind != "burst" and (
                    not self._evening_choice or self._fx_kind == "home"):
                self._draw_plank(p, S, pal)
            if self._offer_open:
                self._draw_choices(p, S, pal, W)
            elif self._compact and (not self._evening_choice
                                    or self._fx_kind == "home"):
                self._draw_plank(p, S, pal)
        if self._fx_kind == "home":
            self._draw_celebrate(p, W, H, S)
        elif self._fx_kind == "burst":
            self._draw_burst(p, W, H, S)
        if self._pt_active:
            accent = QColor(pal["accent"])
            theme.fill(p, 0, 0, W, 2 * S, accent)
            theme.fill(p, 0, H - 2 * S, W, 2 * S, accent)
            theme.fill(p, 0, 0, 2 * S, H, accent)
            theme.fill(p, W - 2 * S, 0, 2 * S, H, accent)


    def _paint_bar(self, p: QPainter, content: dict) -> None:
        """草地进度条：完整布局与 mini 档共用，坐标都从当前布局现算。"""
        S = self.S
        pal = self.pal
        L = self._layout()
        W = self.u(self.W_UNITS)
        bar_y = self.u(L["bar_y"])
        bar_h = self.u(L["bar_h"])
        bar_pad = self.u(L.get("bar_pad", L["pad"]))
        bar_w = W - 2 * bar_pad
        progress = content.get("progress", 0.0)
        paused = content.get("paused", False)
        if self.cfg.get("ui.progress_style", "meadow") == "plain":
            theme.draw_bar(p, bar_pad, bar_y, bar_w, bar_h, S, pal, progress, paused=paused)
            return
        # 天色与云按真实时钟走；关掉 daylight_tint 就固定在正午、云不动
        now = self.snap.now or datetime.now()
        if self.cfg.get("ui.daylight_tint", True):
            hour = self._visual_hour(now)
            # 动画的秒必须取"此刻"，不能用 snap.now —— 那是上一次 tick 的时刻，
            # 一秒才更新一次；拿它算 secs 的话，哪怕 30fps 重绘，画面还是每秒动一格。
            # （底片脚本会把模块里的 _time 冻住，所以这里取 0，拍出来仍是静止的。）
            wall = _time.time()
            lt = datetime.fromtimestamp(wall)
            secs = (lt.hour * 3600 + lt.minute * 60 + lt.second
                    + lt.microsecond / 1_000_000.0)
        else:
            hour, secs = 12.0, 0.0
        lunch_ratio = self._lunch_ratio()
        flock_now = ((self._fx_t * self._fx_dur, self._fx_dur)
                     if self._fx_kind == "life" else None)
        # 天气按日期定：同一天里刷新多少次都一样，跨天才换。
        # 云和下落物是两个独立开关——用户想关的往往是"天上飘的东西"，
        # 而不是整个气象系统。两个都关 → None，天空留一大片干净底色。
        clouds_on = bool(self.cfg.get("ui.fx.clouds",
                                      self.cfg.get("ui.fx.weather", True)))
        fall_on = bool(self.cfg.get("ui.fx.fall",
                                    self.cfg.get("ui.fx.weather", True)))
        today_weather = (weather.weather_of(self._day)
                         if (clouds_on or fall_on) else None)
        theme.draw_meadow_bar(p, bar_pad, bar_y, bar_w, bar_h, S, pal,
                              self._anim_ratio if self._animating else progress,
                              paused=paused, seed_day=self._day.toordinal(),
                              hour=hour, secs=secs,
                              roll_phase=self._roll_phase, roll_lift=self._roll_lift,
                              roll_on=bool(self.cfg.get("ui.sod_roll", True)),
                              landmark=lunch_ratio,
                              landmark_passed=(now.hour * 60 + now.minute
                                               >= self.rule.lunch_start.hour * 60
                                               + self.rule.lunch_start.minute),
                              flock=flock_now,
                              moon=bool(self.cfg.get("ui.fx.moon", True)),
                              props=bool(self.cfg.get("ui.fx.props", True)),
                              weather=today_weather,
                              clouds=clouds_on, fall=fall_on,
                              # 雨按"每帧走几个整像素"推进，得知道当前实际帧率。
                              # 取雨丝马达的间隔而不是配置档位：auto 档是现场测出来的。
                              fps=1000.0 / max(8, self._rain_timer.interval()),
                              press=self._poke_power(),
                              press_x=getattr(self, "_poke_x", None))

    def _render_mini(self, p: QPainter, W: int, H: int, S: int, content: dict) -> None:
        """mini 档：整窗只有一条进度条。

        没有标题、大数字、每日一句，也不铺面板——窗口就是那条草地。
        菜单键平时藏起来，鼠标进到窗口里才在右上角浮出来。
        """
        self._paint_bar(p, content)
        if self.snap.state == engine.ST_OVERTIME and not self._evening_choice:
            # 到点：整条镶一圈金边（静态，不闪）。mini 没有字，总得留一个"该走了"的记号。
            L = self._layout()
            pad = self.u(L.get("bar_pad", 2))
            r = QRect(pad, self.u(L["bar_y"]), W - 2 * pad, self.u(L["bar_h"]))
            gold = QColor("#e8b33a")
            theme.fill(p, r.x(), r.y(), r.width(), S, gold)
            theme.fill(p, r.x(), r.y() + r.height() - S, r.width(), S, gold)
            theme.fill(p, r.x(), r.y(), S, r.height(), gold)
            theme.fill(p, r.x() + r.width() - S, r.y(), S, r.height(), gold)
        if self._hover_win or self._press_btn or self._press_tray:
            # 条子上没有草皮顶栏可站，两个键都做成半透明黑底 + 白线：
            # 用普通按钮的话，浅色面板压在蓝天/花上会糊成一片。
            self._paint_mini_hint(p, S)
            for rect, pressed, kind in (
                    (self._btn_rect_px(), self._press_btn, "menu"),
                    (self._tray_rect_px(), self._press_tray, "tray")):
                down = S if pressed else 0
                theme.fill(p, rect.x(), rect.y(), rect.width(), rect.height(),
                           QColor(0, 0, 0, 150))
                theme.fill(p, rect.x(), rect.y() + rect.height() - S, rect.width(), S,
                           QColor(255, 255, 255, 40 if not down else 0))
                if kind == "menu":
                    theme.draw_gear_icon(p, rect.x() + (rect.width() - 9 * S) // 2,
                                         rect.y() + (rect.height() - 9 * S) // 2 + down,
                                         9 * S, QColor("#ffffff") if not down
                                         else QColor("#d8d8d8"))
                else:
                    theme.draw_tray_icon(p, rect.x() + (rect.width() - 9 * S) // 2,
                                         rect.y() + (rect.height() - 9 * S) // 2 + down,
                                         S, QColor("#ffffff") if not down
                                         else QColor("#d8d8d8"))
        if self._fx_kind == "home":
            self._draw_celebrate(p, W, H, S)
        elif self._fx_kind == "burst":
            self._draw_burst(p, W, H, S)
        if self._pt_active:
            accent = QColor(self.pal["accent"])
            theme.fill(p, 0, 0, W, 2 * S, accent)
            theme.fill(p, 0, H - 2 * S, W, 2 * S, accent)
            theme.fill(p, 0, 0, 2 * S, H, accent)
            theme.fill(p, W - 2 * S, 0, 2 * S, H, accent)

    def _paint_mini_hint(self, p: QPainter, S: int) -> None:
        """鼠标进到 mini 档时，左上角浮一行剩余时间。

        mini 整窗只有条子，光看进度说不出还剩多久。这行字跟右边两个键同起同落、
        不占布局；做成半透明黑底 + 白字，跟键同一套，压在蓝天和花上也读得清。

        时间数字走**点阵**、文字走字模：像素字体里数字只有汉字的三分之二高，
        混排会缩在下面一截（英文没事，但中英得同一套画法才不打架）。
        """
        snap = self.snap
        if snap.state in (engine.ST_WORKING, engine.ST_LUNCH):
            tpl, num = t("还有 {x}"), _hmm(snap.remaining_minutes)
        elif snap.state == engine.ST_OVERTIME:
            tpl, num = t("加班 {x}"), _hmm(snap.overtime_minutes)
        elif snap.state == engine.ST_BEFORE:
            tpl, num = t("距上班 {x}"), _hmm(snap.to_work_minutes)
        elif snap.state == engine.ST_WEEKEND:
            tpl, num = t("休息日"), ""
        elif snap.state == engine.ST_UNSET:
            tpl, num = t("未设置"), ""
        else:
            return
        # 模板里 {x} 的位置就是数字的位置：中文在词后、英文在词前，一套代码都排得下
        pre, _, post = tpl.partition("{x}")
        th = self.u(8)                    # 文字目标高度
        k = max(1, S)                     # 点阵倍数：数字高 7k，与 8 单位的字齐平
        num_w = pixel_font.text_width(num, k) if num else 0
        pre_w = pixel_font.measure_cjk(pre, th, self.family)[0] if pre else 0
        post_w = pixel_font.measure_cjk(post, th, self.family)[0] if post else 0
        gap = self.u(3)
        tw = pre_w + post_w + num_w + gap * (bool(pre) + bool(post))

        L = self._layout()
        by = self.u(int(L["bar_y"]) + 2)
        bh = self.u(11)
        bx = self.u(4)
        bw = tw + self.u(8)
        theme.fill(p, bx, by, bw, bh, QColor(0, 0, 0, 150))
        theme.fill(p, bx, by + bh - S, bw, S, QColor(255, 255, 255, 40))

        cx = bx + self.u(4)
        if pre:
            _, ph = pixel_font.measure_cjk(pre, th, self.family)
            pixel_font.draw_cjk(p, cx, by + (bh - ph) // 2, pre, th,
                                QColor("#ffffff"), self.family)
            cx += pre_w + gap
        if num:
            pixel_font.draw_bits(p, cx, by + (bh - 7 * k) // 2, num, k, QColor("#ffffff"))
            cx += num_w
        if post:
            cx += gap
            _, ph = pixel_font.measure_cjk(post, th, self.family)
            pixel_font.draw_cjk(p, cx, by + (bh - ph) // 2, post, th,
                                QColor("#ffffff"), self.family)

    def _fit_value(self, items, avail: int) -> list:
        """数值行放不下就整体收一档（数字与单位同时降），保证不出框也仍然居中。

        带秒之后一行会多出「00 秒」两截，长工时的「11 小时 23 分钟 45 秒」
        在标准宽度下刚好顶到边距，靠这段兜住。
        """
        if not items:
            return items
        k0 = next((it[2] for it in items if it[0] == "b"), 0)
        c0 = next((it[2] for it in items if it[0] == "c"), 0)
        if not k0:
            return items
        while (self._items_width(items, k0, c0) > avail
               and k0 > 2 and c0 > 8):
            k0 -= 1
            c0 -= 1
        return [("b", it[1], k0) if it[0] == "b"
                else ("c", it[1], c0) if it[0] == "c" else it for it in items]

    def _items_width(self, items, k: int, cjk_u: int) -> int:
        total = 0
        for it in items:
            if it[0] == "b":
                total += pixel_font.text_width(it[1], k)
            elif it[0] == "c":
                total += pixel_font.measure_cjk(it[1], self.u(cjk_u), self.family,
                                                bold=True)[0]
            else:
                total += self.u(it[1])
        return total

    def _draw_items(self, p: QPainter, center_x: int, bottom: int, items, color: QColor,
                    shadow: QColor | None = None) -> None:
        px_items = []
        for it in items:
            if it[0] == "c":
                px_items.append(("c", it[1], self.u(it[2])))
            elif it[0] == "g":
                px_items.append(("g", self.u(it[1])))
            else:
                px_items.append(it)
        pixel_font.draw_items(p, center_x, bottom, px_items, color, self.family,
                              shadow=shadow)

    # ---------------------------------------------------------------- 文案
