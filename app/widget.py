"""主悬浮窗：MC 像素风格工时牌。

窗口本体只负责：构造、尺寸档、位置记忆、显示与隐藏。
其余职责按类型拆在 app/ui/ 下：
    clock     计时与状态推进
    content   文字内容
    paint     画面绘制
    interact  鼠标与菜单
"""
from __future__ import annotations

from datetime import datetime
from PySide6.QtCore import QRect, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget
from . import engine, i18n, pixel_font, theme, win32
from .i18n import t
from .base_window import DragMixin, PixelCanvas

from . import __version_label__
from .ui.clock import ClockMixin
from .ui.consts import TIERS
from .ui.content import ContentMixin
from .ui.interact import InteractMixin
from .ui.paint import PaintMixin


class TimerWidget(ClockMixin, ContentMixin, PaintMixin, InteractMixin,
                  PixelCanvas, DragMixin, QWidget):

    request_quit = Signal()

    W_UNITS = TIERS["standard"]["w"]
    H_UNITS = TIERS["standard"]["h"]

    # 完整布局：进度条 22→28 单位（天空与草地各高一大截，花才画得开）：
    # 上面从"两排小字"里挤，下面把窗口加高 6 单位——条子占比变大，字也没被压。
    # 2026-11-25：去掉底部「上班 09:00 - 下班 18:00」那一行，标签与数值各收一档，
    # 省下来的高度给草地进度条（28 → 37）。
    # 进度条 27 格：天空 16（花连茎 7~10 + 补茎 0~3）、草地 6、泥土 3。
    # 标签、大数字、每日一句的间距同时各收 1~2 格，窗口从 127 压到 114，
    # 挂在桌角更不碍事——它本来就是"瞄一眼就走"的东西，不该占半个屏幕。
    FULL_LAYOUT = {
        "header": 20, "label_bottom": 35, "label_size": 10,
        "value_bottom": 53, "bar_y": 54, "bar_h": 27,
        "quote_bottom": 95, "quote_size": 10,
        "foot_bottom": 0, "foot_size": 0, "pad": 12, "bar_pad": 8,
        "icon": 16, "title": 11, "title_x": 28,
    }
    # 紧凑布局（小档）：只留大数字 + 草地条；标题 11→9，顶部那条草皮才不挤。
    COMPACT_LAYOUT = {
        "header": 15, "label_bottom": 0, "label_size": 0,
        "value_bottom": 34, "bar_y": 37, "bar_h": 16,
        "quote_bottom": 0, "quote_size": 0,
        "foot_bottom": 0, "foot_size": 0, "pad": 8, "bar_pad": 6,
        "icon": 10, "title": 8, "title_x": 19,
    }

    # 迷你布局（mini 档）：整窗只有一条进度条，bar_y 由 _layout() 现算
    # （烟花会把窗口临时往上撑高，条子要始终贴在窗口底部）。
    MINI_LAYOUT = {
        "header": 0, "label_bottom": 0, "label_size": 0,
        "value_bottom": 0, "bar_y": 2, "bar_h": 32,
        "quote_bottom": 0, "quote_size": 0,
        "foot_bottom": 0, "foot_size": 0, "pad": 2, "bar_pad": 0,
        "icon": 0, "title": 0, "title_x": 0,
    }



    def __init__(self, cfg, store, rule: engine.Rule, tray=None):
        flags = (Qt.WindowType.FramelessWindowHint
                 | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.Tool)
        super().__init__(None, flags)
        self.cfg = cfg
        self.store = store
        self.rule = rule
        self.tray = tray

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        self.setWindowTitle(t("MC 工时牌 {v}", v=__version_label__))

        self._compact = False
        self._mini = False
        self._fx_headroom = 0          # 烟花临时给窗口加的净空（单位），正常为 0
        self._tier = "standard"
        self.init_canvas(cfg)

        self._pal_base = theme.resolve_palette(cfg)
        self._pal_hour: int | None = None
        self.pal = self._pal_base

        self._apply_tier(str(cfg.get("ui.size_tier", "standard") or "standard"))
        self._refresh_palette(datetime.now(), force=True)
        i18n.set_language(self.cfg.get("ui.language", "zh"))
        self.family = pixel_font.pixel_family()
        self.read_family = pixel_font.readable_family()   # 长句（每日一句）用系统字体

        self._pt_active = False
        self._pt_remaining = 0
        self._pt_timer = QTimer(self)
        self._pt_timer.setSingleShot(True)
        self._pt_timer.timeout.connect(self.exit_passthrough)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self.store.save)

        self._hover_btn = False
        self._hover_win = False         # 鼠标在窗口里（mini 靠它决定要不要显示菜单键）
        self._hover_tray = False        # 收进托盘的键，挨着菜单键
        self._press_btn = False         # 菜单按钮按住了还没松：松手才算点开
        self._press_tray = False
        self._last_persist: datetime | None = None
        self._day = datetime.now().date()

        # 每日一句：按日期取，同一天恒定，跨天自动换
        self._quote_day = None
        self._quote = ""

        # 草皮卷：进度前进时用一小段动画把它"滚"过去，而不是跳一格
        self._roll_phase = 0.0
        self._roll_phase0 = 0.0
        self._roll_lift = 0
        self._anim_ratio = 0.0
        self._anim_from = 0.0
        self._anim_target = 0.0
        self._anim_t0 = 0.0
        self._animating = False
        self._last_progress = 0.0
        # 动效帧率（草皮卷推进、里程碑、收工庆祝都用这条线）。auto 时先按 60 装好，
        # 真正的档位在启动动画那一刻由 _fps_mode 校正（见 clock._start_anim）
        _mode = str(self.cfg.get("ui.fx.fps", "auto") or "auto")
        fps = self._FPS_OF.get(_mode, 60)
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(max(8, int(1000 / max(15, fps))))
        self._anim_timer.timeout.connect(self._anim_step)

        # ---- 情绪化动效（F1/F2/F3）的运行时状态
        self._fx_kind = ""              # "" / "ms" / "home" / "burst"（到点烟花）/ "life"
        self._fireworks_day = None      # 今天放过到点烟花没有（按 日期+上班时间 记）
        self._fx_t0 = 0.0
        self._fx_t = 0.0
        self._fx_dur = 0.0
        self._fx_timer = QTimer(self)
        self._fx_timer.setInterval(self._anim_timer.interval())
        self._fx_timer.timeout.connect(self._fx_step)

        # 雨丝专用的小马达：10fps。只在真的下雨、且窗口可见时跑，其余时候停着。
        self._rain_timer = QTimer(self)
        self._rain_timer.setInterval(125)      # 8fps：雨是像素雨，一帧走一格正好
        self._rain_timer.timeout.connect(self._rain_step)
        self._ms_hit: set[float] = set()
        self._ms_seeded = False
        self._greet_until = 0.0
        self._greet_text = ""
        self._hint_text = ""            # 顶栏临时提示（天气取自哪儿），优先于问候
        self._hint_until = 0.0
        self._quote_salt = 0            # 点一下"每日一句"就 +1，往后翻一句
        self._press_on_quote = False    # 这次按下是不是按在那句上
        self._plank_text = ""
        self._plank_hover = False
        self._plank_hover_armed = False
        self._offer_open = False
        self._offer_t0 = 0.0
        # 路过的小生物：今天的时刻表按（日期 + 上班时间）算，内存里只记"已经来过"
        self._life_fired: set[tuple[int, int]] = set()
        self._life_cache: tuple[object, list[int]] | None = None
        self._choice_hover = -1
        self._evening_choice: str | None = None

        self.snap = engine.snapshot(datetime.now(), self.store.work_start(self._day), self.rule)
        self._evening_choice = self.store.evening_choice(self._day)
        self.store.settle(self.rule, self._day)
        self.store.save()

        self._apply_opacity()
        self._restore_position()

        self._tick_timer = QTimer(self)
        self._tick_timer.timeout.connect(self._tick)
        self._tick_timer.start(1000)

        self._first_prompt_done = False
        self._apply_cached_weather()

    # ---------------------------------------------------------------- 生命周期


    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        hwnd = int(self.winId())
        if self.cfg.get("ui.always_on_top", True):
            win32.set_topmost(hwnd, True)
        if not self._first_prompt_done:
            self._first_prompt_done = True
            QTimer.singleShot(500, self._maybe_prompt_start)
        self._sync_rain_timer()             # 刚显示出来就下雨，不用等到下一个整秒
        QTimer.singleShot(15000, self.check_update_silent)   # 起来 15 秒后再悄悄查版本


    def _apply_opacity(self) -> None:
        if self._pt_active:
            op = float(self.cfg.get("ui.passthrough_opacity", 0.45))
        else:
            op = float(self.cfg.get("ui.opacity", 1.0))
        self.setWindowOpacity(max(0.1, min(1.0, op)))


    def _restore_position(self) -> None:
        geo = self.store.window()
        screen = QGuiApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 2560, 1440)
        w, h = self.width(), self.height()
        if isinstance(geo.get("x"), int) and isinstance(geo.get("y"), int):
            x, y = geo["x"], geo["y"]
            # 夹回可见区域，换显示器也不会跑丢
            x = max(avail.left() - w // 3, min(x, avail.right() - w // 3))
            y = max(avail.top(), min(y, avail.bottom() - h // 3))
            self.move(int(x), int(y))
        else:
            margin = int(self.cfg.get("ui.corner_margin", 32))
            self.move(avail.right() - w - margin, avail.bottom() - h - margin - 40)


    def _persist_position(self) -> None:
        self.store.set_window(self.x(), self.y())
        self._save_timer.start(400)

    def _clamp_to_edges(self, force: bool = False) -> None:
        """拖出可用区域就拉回来，并贴齐那条边。

        `availableGeometry()` 在 Windows 上已经扣掉了任务栏，所以贴下边就是停到
        任务栏上沿。只在"真的出界"时动手——窗口好好摆在桌面中间时一根手指都不碰，
        不会像磁铁那样把窗口从手边抢走。
        """
        if not force and not self.cfg.get("ui.snap_edges", True):
            return
        if self._pt_active:
            return
        if self._drag_offset is not None:
            return
        geo = self.frameGeometry()
        screen = (QGuiApplication.screenAt(geo.center())
                  or QGuiApplication.primaryScreen())
        if screen is None:
            return
        area = screen.availableGeometry()
        w, h = self.width(), self.height()
        x = min(max(self.x(), area.left()), max(area.left(), area.right() - w + 1))
        y = min(max(self.y(), area.top()), max(area.top(), area.bottom() - h + 1))
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    # ---------------------------------------------------------------- 尺寸 / 配色


    def _layout(self) -> dict:
        if self._mini:
            L = dict(self.MINI_LAYOUT)
            # 烟花把窗口往上撑高时，条子跟着往下挪，始终贴住窗口底部
            L["bar_y"] = self._fx_headroom + self.MINI_LAYOUT["bar_y"]
            return L
        return self.COMPACT_LAYOUT if self._compact else self.FULL_LAYOUT


    def _apply_tier(self, tier: str) -> None:
        """切尺寸档：只改布局单位数与整数倍 S，然后重新排版，不做任何位图拉伸。"""
        if tier not in TIERS:
            tier = "standard"
        t = TIERS[tier]
        bottom = self.y() + self.height()       # 切之前窗口底边在哪
        snapped = self._near_bottom_edge()
        self._tier = tier
        self._compact = bool(t["compact"])
        self._mini = bool(t.get("mini"))
        self._fx_headroom = 0
        self.W_UNITS = int(t["w"])
        self.H_UNITS = int(t["h"])
        self.S = max(1, min(8, int(self._base_s) + int(t["s_add"])))
        self._hover_btn = False
        self._hover_tray = False
        self._press_btn = False
        self._press_tray = False
        self._plank_hover = False
        self._choice_hover = -1
        self.apply_units_size()
        # 原来贴着任务栏的，切完还得贴着——尺寸变了但顶边不动的话，
        # 换成迷你档会凭空浮起一截，看着和任务栏之间多了条缝。
        if snapped:
            self.move(self.x(), bottom - self.height())
        self.update()


    def _near_bottom_edge(self) -> bool:
        """窗口底边是不是已经贴在可用区底部（任务栏上沿）。"""
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is None:
            return False
        area = screen.availableGeometry()
        return abs(self.y() + self.height() - (area.bottom() + 1)) <= 2 * max(1, self.S)


    def apply_units_size(self) -> None:
        """窗口尺寸 = 布局高度 + 烟花净空（净空只在特效那几秒存在，平时是 0）。"""
        extra = int(self._fx_headroom)
        self.H_UNITS += extra
        try:
            super().apply_units_size()
        finally:
            self.H_UNITS -= extra

    def set_fx_headroom(self, units: int) -> None:
        """临时把窗口往上撑高，底边不动——mini 档的条子太矮，烟花得有地方飞。"""
        units = max(0, int(units))
        if units == self._fx_headroom:
            return
        delta = units - self._fx_headroom
        self._fx_headroom = units
        self.apply_units_size()
        if delta:
            dy = int(round(delta * self.S / (self._dpr or 1.0)))
            self.move(self.x(), self.y() - dy)     # 往上长，底边留在原地
        self.update()


    def set_tier(self, tier: str) -> None:
        # 菜单点完不关，"单选"得自己维护：先把三档的勾都按新值摆好，
        # 再判断要不要真的切（点当前档时 Qt 会把这一个勾反掉，得兜回来）。
        for k, act in getattr(self, "_tier_actions", {}).items():
            act.setChecked(k == tier)
        if tier not in TIERS or tier == self._tier:
            return
        geo = self.frameGeometry()
        right, bottom = geo.right(), geo.bottom()
        self._apply_tier(tier)
        self._auto_fps = None                  # 尺寸变了，机器能不能扛 60 得重测
        # 锚定右下角，切档时窗口不会跳；换成大档会往外长，长出去就拉回来
        self.move(right - self.width() + 1, bottom - self.height() + 1)
        self._clamp_to_edges(force=True)
        self.cfg.set("ui.size_tier", tier)
        try:
            self.cfg.save()
        except Exception:
            pass
        self._persist_position()
        self.update()

