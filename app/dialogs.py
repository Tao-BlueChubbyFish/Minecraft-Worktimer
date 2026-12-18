"""MC 风格的对话框：设置上班时间 / 累计加班 / 二次确认。"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, time as dt_time

from PySide6.QtCore import QEvent, QRect, Qt, QTimer
from PySide6.QtCore import QUrl
from PySide6.QtGui import (QColor, QCursor, QDesktopServices, QFont, QGuiApplication,
                           QPainter, QTextCursor)
from PySide6.QtWidgets import (QDialog, QLineEdit, QPlainTextEdit, QPushButton,
                               QWidget)

from . import __version__, __version_label__, engine, i18n, pixel_font, style, theme
from .i18n import t
from .store import NOTE_LIMIT
from .base_window import DragMixin, PixelCanvas

# 休息日那七个小格子里的字：中文一二三…英文 Mo Tu We…，都从 i18n.day_chars() 取


# 折行时优先在这些字后面断，不要切在句子中间
_BREAK_CH = "，。！？；：、…"


def _cut_note(text: str, limit: int) -> tuple[str, str]:
    """取一行（不超过 limit 字），能断在标点后就断在标点后。返回 (这行, 剩下的)。"""
    head = text[:limit]
    floor = max(2, limit * 2 // 3)          # 最后一处标点太靠前就不用它，否则这行太空
    for i in range(len(head) - 1, floor - 1, -1):
        if head[i] in _BREAK_CH:
            return head[:i + 1], text[i + 1:]
    return head, text[limit:]


def _note_lines(text: str, first: int = 21, rest: int = 24,
                max_lines: int = 2) -> list[str]:
    """把一条吐槽折成「今日结算」里能放下的几行。

    写的时候可以换行，结算里只有一条窄行，所以先把空白压成一个空格再折。
    折行尽量落在标点后面——切在句子中间会让人读着别扭；实在没有标点才硬切，
    末尾装不下就收省略号，免得画到框外。首行比后面短三个字，它前面要挂"吐槽："。
    """
    flat = " ".join((text or "").split())
    if not flat:
        return []
    line, remain = _cut_note(flat, first)
    lines = [line]
    while remain and len(lines) < max_lines:
        line, remain = _cut_note(remain, rest)
        lines.append(line)
    # 只剩一个句号/逗号的时候别单独占一行（"。" 自己一行很扎眼），并回上一行
    for i in range(1, len(lines)):
        if lines[i] and all(ch in _BREAK_CH for ch in lines[i]):
            lines[i - 1] += lines[i]
            del lines[i:]
            break
    if remain:
        lines[-1] = lines[-1][:-1] + "…"
    return lines


class MCDialog(PixelCanvas, DragMixin, QDialog):
    W_UNITS = 200
    H_UNITS = 104
    TITLE = ""
    SHOW_ICON = True

    def __init__(self, parent, cfg, pal, S: int, dpr: float):
        super().__init__(parent)
        self.cfg = cfg
        self.pal = pal
        self.S = max(1, int(S))
        self._dpr = float(dpr or 1.0)
        self._buf = None
        self.family = pixel_font.pixel_family()
        self.read_family = pixel_font.readable_family()   # 成句的文字走这个

        self.setWindowFlags(Qt.WindowType.Dialog
                            | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFont(self._qfont(9))
        self.setStyleSheet(style.dialog_qss(pal, self._font_px(9), self.family))
        self.setFixedSize(self.lx(self.W_UNITS), self.lx(self.H_UNITS))
        self._center_on_parent(parent)

    # ------------------------------------------------------------------
    def _font_px(self, units: float) -> int:
        return max(9, int(round(units * self.S / self._dpr)))

    def _qfont(self, units: float, bold: bool = False) -> QFont:
        f = QFont(self.family)
        f.setPixelSize(self._font_px(units))
        f.setBold(bold)
        return f

    def _place(self, widget, x, y, w, h) -> None:
        widget.setGeometry(self.lx(x), self.lx(y), self.lx(w), self.lx(h))

    def _center_on_parent(self, parent) -> None:
        screen = QGuiApplication.primaryScreen()
        area = screen.availableGeometry() if screen else QRect(0, 0, 2560, 1440)
        if parent is not None and parent.isVisible():
            pg = parent.frameGeometry()
            x = pg.center().x() - self.width() // 2
            y = pg.center().y() - self.height() // 2 + self.lx(20)
        else:
            x = area.center().x() - self.width() // 2
            y = area.center().y() - self.height() // 2
        x = max(area.left() + 8, min(x, area.right() - self.width() - 8))
        y = max(area.top() + 8, min(y, area.bottom() - self.height() - 8))
        self.move(x, y)

    # ------------------------------------------------------------------
    def render_canvas(self, p: QPainter, w: int, h: int) -> None:
        S = self.S
        pal = self.pal
        p.fillRect(QRect(2 * S, 2 * S, w, h), QColor(0, 0, 0, 60))
        theme.draw_panel(p, 0, 0, w, h, S, pal)
        hh = self.u(18)
        # 对话框的标题顶在上边，雪只能压 2 单位，不然白字会陷进雪里
        theme.draw_grass_strip(p, w, hh, S, pal, keep_clear=(0, w), clear_max=2)
        theme.fill(p, 0, hh, w, S, QColor(pal["outline"]))

        x = self.u(7)
        if self.SHOW_ICON:
            icon_px = self.u(12)
            theme.draw_image_outlined(p, x, self.u(3), icon_px,
                                      theme.iso_block(pal), S, pal, outline=False)
            x += icon_px + self.u(6)
        title_h = 12 * S
        pixel_font.draw_cjk(p, x, self.u(14) - title_h, self.title_text(),
                            title_h, QColor(pal["text_on_grass"]), self.family,
                            shadow=QColor(pal["text_shadow"]), bold=True)
        self.render_body(p, w, h)

    def title_text(self) -> str:
        return t(self.TITLE)

    def render_body(self, p: QPainter, w: int, h: int) -> None:
        pass

    # ------------------------------------------------------------------
    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.begin_drag(event.globalPosition().toPoint())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.update_drag(event.globalPosition().toPoint())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        self.end_drag(event.globalPosition().toPoint())
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self.raise_()
        self.activateWindow()


class TimeInput(PixelCanvas, QWidget):
    """自绘的 HH:MM 输入框：MC 黑色文本框观感，支持键盘 / 滚轮 / 点击分段编辑。"""

    W_UNITS = 76
    H_UNITS = 19

    def __init__(self, parent, pal, S, dpr, family, value):
        super().__init__(parent)
        self.pal = pal
        self.S = max(1, int(S))
        self._dpr = float(dpr or 1.0)
        self.family = family
        self._buf = None
        self._h = value.hour
        self._m = value.minute
        self._part = 0          # 0 = 时, 1 = 分
        self._buf_digits = ""
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(self.lx(self.W_UNITS), self.lx(self.H_UNITS))
        self.setCursor(QCursor(Qt.CursorShape.IBeamCursor))

    # ------------------------------------------------------------------
    @property
    def value(self):
        return datetime.now().replace(hour=self._h, minute=self._m,
                                      second=0, microsecond=0).time()

    def set_value(self, t) -> None:
        self._h, self._m, self._buf_digits = t.hour, t.minute, ""
        self.update()

    # ------------------------------------------------------------------
    def render_canvas(self, p: QPainter, w: int, h: int) -> None:
        S = self.S
        pal = self.pal
        theme.fill(p, 0, 0, w, h, QColor("#141414"))
        # 凹陷的 1px 双色边：左上压暗、右下提亮（和面板、按钮的凸起正好反过来）
        theme.fill(p, 0, 0, w, S, QColor(pal["bevel_dark"]))
        theme.fill(p, 0, 0, S, h, QColor(pal["bevel_dark"]))
        theme.fill(p, 0, h - S, w, S, QColor(pal["bevel_light"]))
        theme.fill(p, w - S, 0, S, h, QColor(pal["bevel_light"]))

        text = f"{self._h:02d}:{self._m:02d}"
        k = max(2, int(round((h * 0.52) / pixel_font.GLYPH_H)))
        tw = pixel_font.text_width(text, k)
        th = pixel_font.text_height(k)
        tx = (w - tw) // 2
        ty = (h - th) // 2
        pixel_font.draw_bits(p, tx, ty, text, k, QColor("#f2f2f2"))

        # 当前编辑段下划线
        hw = pixel_font.text_width("00", k)
        colon = (pixel_font.GLYPH_W + pixel_font.GLYPH_GAP) * k
        ux = tx if self._part == 0 else tx + hw + colon
        theme.fill(p, ux, ty + th + S, hw, S, QColor(pal["accent"]))

        if self.hasFocus():
            theme.fill(p, 0, 0, w, S, QColor(pal["accent"]).darker(120))

    # ------------------------------------------------------------------
    def _apply_digit(self, d: str) -> None:
        self._buf_digits += d
        target = self._buf_digits[-2:]
        n = int(target)
        if self._part == 0:
            self._h = min(23, n)
            if len(self._buf_digits) >= 2 or self._h * 10 > 23:
                self._part, self._buf_digits = 1, ""
        else:
            self._m = min(59, n)
            if len(self._buf_digits) >= 2 or self._m * 10 > 59:
                self._buf_digits = ""
        self.update()

    def _nudge(self, delta: int) -> None:
        self._buf_digits = ""
        if self._part == 0:
            self._h = (self._h + delta) % 24
        else:
            self._m = (self._m + delta) % 60
        self.update()

    def keyPressEvent(self, event):  # noqa: N802
        key = event.key()
        if Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
            self._apply_digit(str(key - Qt.Key.Key_0))
            return
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self._part = 1 - self._part
            self._buf_digits = ""
            self.update()
            return
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            step = 1
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                step = 5
            self._nudge(step if key == Qt.Key.Key_Up else -step)
            return
        if key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            self._buf_digits = ""
            return
        super().keyPressEvent(event)

    def wheelEvent(self, event):  # noqa: N802
        self._nudge(1 if event.angleDelta().y() > 0 else -1)

    def mousePressEvent(self, event):  # noqa: N802
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self._part = 0 if event.position().x() < self.width() / 2 else 1
        self._buf_digits = ""
        self.update()

    def focusInEvent(self, event):  # noqa: N802
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event):  # noqa: N802
        super().focusOutEvent(event)
        self.update()


class PlaceCheckMixin:
    """地点输入框的"边填边验"，两处共用：首次设置窗与完整设置窗。

    只验地名那一跳（`geo_only`），700ms 防抖，**故意不拦「确定」**：
    断网时用户还得能设上班时间，把保存按钮变灰是本末倒置。查不到就把话
    说明白——这套接口对中文译名很不友好（「大阪」「纽约」查不到，
    「东京」落到江苏的村子），得告诉用户换英文名或加「市」。
    """

    def _init_place_check(self) -> None:
        self._wx_state = "idle"          # idle / checking / ok / nope / net
        self._wx_name = ""
        self._wx_seq = 0
        self._wx_alive = None
        self._wx_timer = QTimer(self)
        self._wx_timer.setSingleShot(True)
        self._wx_timer.setInterval(700)
        self._wx_timer.timeout.connect(self._check_place)
        self._place_edit.textChanged.connect(self._on_place_typed)
        # 打开时框里已经有名字（完整设置窗）就先验一遍，别等用户改字才说话
        if self._chk_w.isChecked() and self._place_edit.text().strip():
            self._wx_state = "checking"
            self._wx_timer.start()

    def _on_place_typed(self, _text: str = "") -> None:
        self._wx_name = ""
        if not self._place_edit.text().strip():
            self._wx_timer.stop()
            self._wx_state = "idle"
        else:
            self._wx_state = "checking"      # 先把"要查了"亮出来，别像没反应
            self._wx_timer.start()
        self.update()

    def _check_place(self) -> None:
        place = self._place_edit.text().strip()
        if not place or not self._chk_w.isChecked():
            self._wx_state = "idle"
            self.update()
            return
        from .realtime_weather import WeatherFetcher

        self._wx_seq += 1
        seq = self._wx_seq
        f = WeatherFetcher(self)
        f.located.connect(lambda shown: self._on_place_located(seq, shown))
        f.failed.connect(lambda code, _p: self._on_place_failed(seq, code))
        # 只验地名，不问天气：预报那一跳慢一倍，还可能因预报接口抽风被误判成网络错误
        f.start(place, geo_only=True)
        self._wx_alive = f               # 留住引用，别让它在回调前被回收

    def _on_place_located(self, seq: int, shown: str) -> None:
        if seq != self._wx_seq:
            return                       # 用户已经又改了字，这是旧结果
        self._wx_state = "ok"
        self._wx_name = shown
        self.update()

    def _on_place_failed(self, seq: int, code: str) -> None:
        if seq != self._wx_seq:
            return
        self._wx_state = "net" if code == "network" else "nope"
        self.update()

    def _place_hint_text(self) -> str:
        state = getattr(self, "_wx_state", "idle")
        if state == "ok":
            return t("已识别：{x}", x=self._wx_name)
        if state == "nope":
            return t("查不到这个地名，换成英文或加「市」")
        if state == "net":
            return t("连不上天气服务，先保存也行")
        if state == "checking":
            return t("查询中…")
        return t("填城市名。中文查不到就换英文，如 Tokyo")

    def _place_hint_color(self, pal):
        state = getattr(self, "_wx_state", "idle")
        if state == "ok":
            return QColor(pal["accent"])
        if state == "nope":
            return QColor(pal["warn"])
        return QColor(pal["text_dim"])

    def _draw_place_hint(self, p: QPainter, x: float, y: float,
                         size: float, max_w: float) -> None:
        pixel_font.draw_cjk(p, self.u(x), self.u(y), self._place_hint_text(),
                            self.u(size), self._place_hint_color(self.pal),
                            self.read_family, dilate=1, max_w=self.u(max_w))


class TimeDialog(PlaceCheckMixin, MCDialog):
    W_UNITS = 202
    H_UNITS = 146
    TITLE = "设置上班时间"
    REMEMBER_TEXT = "以后每天用这个时间，不再问我"

    def __init__(self, parent, cfg, pal, S, dpr, current):
        self.result_time = None
        # 还没设过天气才问。这个窗每个工作日都会弹，天天问一遍「要不要真实天气」
        # 比不问还烦，所以问过一次（选什么都算）就彻底不再出现。
        self.ask_weather = (not bool(str(cfg.get("weather.place", "") or "").strip())
                            and not bool(cfg.get("weather.asked", False)))
        self.use_real = False
        self.place = ""
        if self.ask_weather:
            self.H_UNITS = 200
        super().__init__(parent, cfg, pal, S, dpr)

        default = engine.parse_hhmm(self.cfg.get("schedule.default_work_start", "09:00"),
                                    dt_time(9, 0))
        start = current or default
        self._input = TimeInput(self, pal, self.S, self._dpr, self.family, start)
        self._place(self._input, 14, 42, TimeInput.W_UNITS, TimeInput.H_UNITS)
        self._input.setFocus()

        presets = [("08:00", dt_time(8, 0)), ("08:30", dt_time(8, 30)),
                   ("09:00", dt_time(9, 0)), (t("现在"), None)]
        for i, (text, preset) in enumerate(presets):     # preset 不能叫 t：会和 i18n.t 撞
            b = QPushButton(text, self)
            b.setFont(self._qfont(7))
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            self._place(b, 14 + i * 44, 68, 40, 13)
            b.clicked.connect(lambda _=False, tt=preset: self._apply_preset(tt))

        # 记住这个时间：一块透明的可选中按钮盖在自绘的方框上，
        # 外观还是 MC 的方块，行为是标准复选（点字也能切）
        self._chk = QPushButton("", self)
        self._chk.setCheckable(True)
        self._chk.setChecked(bool(self.cfg.get("schedule.remember_start", False)))
        self._chk.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._chk.setStyleSheet("QPushButton{background:transparent;border:none;}"
                                "QPushButton:hover{background:rgba(255,255,255,26);}")
        self._place(self._chk, 12, 82, 178, 16)
        self._chk.toggled.connect(lambda _=False: self.update())

        # 「扣 60 分钟午休」原来是死字：改午休得去右键「设置」里翻，没人找得到。
        # 这里摆一个明写着的按钮，点它直接进完整设置。
        self._host = parent
        self._btn_more = QPushButton(t("改下班时间 / 午休 / 休息日…"), self)
        self._btn_more.setFont(self._qfont(7))
        self._btn_more.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._place(self._btn_more, 14, 102, 174, 15)
        self._btn_more.clicked.connect(self._goto_settings)

        btn_y = 124
        if self.ask_weather:
            # 同样一块透明按钮盖在自绘方块上。勾上才展开地点输入——
            # 不想要真实天气的人，这一行勾选框都不必碰。
            self._chk_w = QPushButton("", self)
            self._chk_w.setCheckable(True)
            self._chk_w.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            self._chk_w.setStyleSheet("QPushButton{background:transparent;border:none;}"
                                      "QPushButton:hover{background:rgba(255,255,255,26);}")
            self._place(self._chk_w, 12, 120, 178, 16)
            self._chk_w.toggled.connect(self._on_weather_toggle)

            self._place_edit = QLineEdit(self)
            self._place_edit.setFont(self._qfont(8))
            self._place_edit.setMaxLength(24)
            self._place_edit.setPlaceholderText(t("比如 杭州"))
            self._place_edit.setStyleSheet(
                f"QLineEdit{{background:{pal['panel_shade'][0]};color:{pal['text']};"
                f"border:2px solid {pal['bevel_dark']};padding:2px 4px;}}")
            self._place(self._place_edit, 40, 140, 148, 18)
            self._place_edit.hide()
            btn_y = 178
            self._init_place_check()

        self._cancel = QPushButton(t("取消"), self)
        self._cancel.setFont(self._qfont(7))
        self._place(self._cancel, 74, btn_y, 50, 15)
        self._cancel.clicked.connect(self.reject)

        self._ok = QPushButton(t("确定"), self)
        self._ok.setObjectName("primary")
        self._ok.setFont(self._qfont(7, bold=True))
        self._ok.setDefault(True)
        self._place(self._ok, 130, btn_y, 56, 15)
        self._ok.clicked.connect(self._accept)

    def _on_weather_toggle(self, on: bool) -> None:
        self._place_edit.setVisible(bool(on))
        if on:
            self._place_edit.setFocus()
            self._on_place_typed(self._place_edit.text())
        else:
            self._wx_timer.stop()
            self._wx_state = "idle"
            self._wx_name = ""
        self.update()

    def weather_choice(self):
        """(要不要真实天气, 地点)；这个窗没问过天气就返回 None。

        不能返回 (False, "")——调用方会把它当成"用户明确关掉了真实天气"，
        于是每次重设上班时间都把已经开着的天气清掉。
        """
        if not self.ask_weather:
            return None
        return bool(self.use_real), self.place

    @property
    def remember(self) -> bool:
        return bool(self._chk.isChecked())

    def _apply_preset(self, t) -> None:
        self._input.set_value(datetime.now().time().replace(second=0, microsecond=0)
                              if t is None else t)

    def _goto_settings(self) -> None:
        host = self._host
        self.reject()
        if host is not None and hasattr(host, "open_settings_dialog"):
            host.open_settings_dialog()

    def _accept(self) -> None:
        self.result_time = self._input.value
        if self.ask_weather:
            self.place = self._place_edit.text().strip()
            # 勾了却没填地点，等于没勾——不拦人，直接当没选
            self.use_real = bool(self._chk_w.isChecked()) and bool(self.place)
        self.accept()

    def render_body(self, p: QPainter, w: int, h: int) -> None:
        pal = self.pal
        S = self.S
        pixel_font.draw_cjk(p, self.u(14), self.u(34) - self.u(12), t("今天几点开始上班？"),
                            self.u(12), QColor(pal["text"]), self.read_family, dilate=1)
        hint = sub = ""
        try:
            rule = engine.build_rule(self.cfg)
            off = engine.offwork_at(datetime.now().date(), self._input.value, rule)
            hint = t("下班 {x}", x=off.strftime('%H:%M'))
            lunch = int(rule.lunch_minutes)
            sub = t("扣 {x} 分钟午休", x=lunch) if lunch else t("不扣午休")
        except Exception:
            pass
        if hint:
            pixel_font.draw_cjk(p, self.u(98), self.u(50) - self.u(8), hint, self.u(8),
                                QColor(pal["text_dim"]), self.family)
            pixel_font.draw_cjk(p, self.u(98), self.u(62) - self.u(8), sub,
                                self.u(8), QColor(pal["text_dim"]), self.family)

        # 复选方框（自绘）：勾上之后每天自动登记，不再弹这个窗
        bx, by, bs = self.u(14), self.u(86), self.u(10)
        # 没勾的时候不能是一块纯黑——那看着像色斑，不像能点的格子。
        # 做成"浅底 + 一圈深边"，勾上再整块变绿。
        theme.fill(p, bx, by, bs, bs, QColor("#3a3a3a"))
        theme.fill(p, bx + S, by + S, bs - 2 * S, bs - 2 * S, QColor("#e2e2e2"))
        if self.remember:
            # 整块填草绿再压一道深色勾：只画一个小绿勾的话，1:1 屏幕上看不出来勾没勾
            theme.fill(p, bx + S, by + S, bs - 2 * S, bs - 2 * S, QColor(pal["accent"]))
            ink = QColor("#1b2f10")
            for i in range(3):
                theme.fill(p, bx + (2 + i) * S, by + (5 + i) * S, S, S, ink)
            for i in range(5):
                theme.fill(p, bx + (4 + i) * S, by + (7 - i) * S, S, S, ink)
        pixel_font.draw_cjk(p, self.u(28), self.u(86), t(self.REMEMBER_TEXT), self.u(8),
                            QColor(pal["text"]), self.read_family, dilate=1)

        if not self.ask_weather:
            return
        # 真实天气：和上面「记住」同一套方块画法，只是位置下一行
        wx, wy, ws = self.u(14), self.u(124), self.u(10)
        theme.fill(p, wx, wy, ws, ws, QColor("#3a3a3a"))
        theme.fill(p, wx + S, wy + S, ws - 2 * S, ws - 2 * S, QColor("#e2e2e2"))
        if self._chk_w.isChecked():
            theme.fill(p, wx + S, wy + S, ws - 2 * S, ws - 2 * S, QColor(pal["accent"]))
            ink = QColor("#1b2f10")
            for i in range(3):
                theme.fill(p, wx + (2 + i) * S, wy + (5 + i) * S, S, S, ink)
            for i in range(5):
                theme.fill(p, wx + (4 + i) * S, wy + (7 - i) * S, S, S, ink)
        pixel_font.draw_cjk(p, self.u(28), self.u(124), t("真实天气"), self.u(8),
                            QColor(pal["text"]), self.family)
        if not self._chk_w.isChecked():
            return
        pixel_font.draw_cjk(p, self.u(14), self.u(148), t("地点"), self.u(8),
                            QColor(pal["text"]), self.family)
        self._draw_place_hint(p, 40, 166, 7, 154)

class ConfirmDialog(MCDialog):
    W_UNITS = 212
    H_UNITS = 94
    TITLE = "确认操作"
    SHOW_ICON = False

    def __init__(self, parent, cfg, pal, S, dpr, title, message):
        self.message = message
        self._title = title
        super().__init__(parent, cfg, pal, S, dpr)
        b1 = QPushButton(t("取消"), self)
        b1.setFont(self._qfont(7))
        self._place(b1, 90, 66, 52, 15)
        b1.clicked.connect(self.reject)
        b2 = QPushButton(t("确定"), self)
        b2.setObjectName("primary")
        b2.setFont(self._qfont(7, bold=True))
        self._place(b2, 148, 66, 52, 15)
        b2.clicked.connect(self.accept)

    def title_text(self) -> str:
        return self._title

    def render_body(self, p: QPainter, w: int, h: int) -> None:
        pixel_font.draw_cjk(p, 0, self.u(42), self.message, self.u(12),
                            QColor(self.pal["text"]), self.read_family, dilate=1,
                            align="center", max_w=w)


class AboutDialog(MCDialog):
    """关于：告诉对方自己在用哪一版、跑了多久。

    挂件没有标题栏，发给别人之后对方认不出自己拿的是哪一版，
    所以这一项是给"会传给别人"准备的。检查更新以后也长在这里。
    """

    W_UNITS = 216
    H_UNITS = 146
    TITLE = "关于"

    def __init__(self, parent, cfg, pal, S, dpr, cumulative, known=None):
        self.cumulative = int(cumulative)
        self._copied = False
        self._status = ""
        self._status_hit = False        # 状态行用强调色（有新版本 / 已下好）
        self._remote_url = ""
        self._checker = None
        self._cn = ("", "")
        # 后台查到的更新信息：{version, url, cn_url, cn_pwd, asset, size}
        info = dict(known) if isinstance(known, dict) else (
            {"version": known[0], "url": known[1]} if known else {})
        self._info = info
        self._remote_url = str(info.get("url") or "")
        self._asset = str(info.get("asset") or "")
        self._size = int(info.get("size") or 0)
        self._v_remote = str(info.get("version") or "")
        self._cn = (str(info.get("cn_url") or ""), str(info.get("cn_pwd") or ""))
        self._fetcher = None
        self._mode = "idle"              # idle / downloading / cancelled / saved / failed
        self._hint = ""
        self._folder = ""
        self._pct = -1
        self._slow_timer = None
        super().__init__(parent, cfg, pal, S, dpr)
        if info:
            from .update import short_label

            self._status = t("有新版本 {x}", x=short_label(self._v_remote))
            self._status_hit = True

        if self._info:
            # 有新版本时给三个出口：程序内下载、GitHub 页、蓝奏云。
            # 「复制版本号」在这一行让出来——它只有发给别人时偶尔用得上，
            # 真要用，点版本号那一行也能复制（见 mousePressEvent）。
            self._b_check = QPushButton(t("更新"), self)
            self._b_check.setFont(self._qfont(7))
            self._place(self._b_check, 12, 124, 46, 15)
            self._b_check.clicked.connect(self._on_check_clicked)

            b_gh = QPushButton("GitHub", self)
            b_gh.setFont(self._qfont(7))
            self._place(b_gh, 62, 124, 50, 15)
            b_gh.clicked.connect(self._open_github)

            b_cn = QPushButton(t("蓝奏云"), self)
            b_cn.setFont(self._qfont(7))
            self._place(b_cn, 116, 124, 50, 15)
            b_cn.clicked.connect(self._open_lanzou)

            b = QPushButton(t("关闭"), self)
            b.setFont(self._qfont(7))
            b.setDefault(True)
            self._place(b, 170, 124, 42, 15)
            b.clicked.connect(self.accept)
            return

        b_copy = QPushButton(t("复制版本号"), self)
        b_copy.setFont(self._qfont(7))
        self._place(b_copy, 12, 124, 62, 15)
        b_copy.clicked.connect(self._copy)

        self._b_check = QPushButton(t("检查更新"), self)
        self._b_check.setFont(self._qfont(7))
        self._place(self._b_check, 78, 124, 62, 15)
        self._b_check.clicked.connect(self._on_check_clicked)

        b = QPushButton(t("关闭"), self)
        b.setFont(self._qfont(7))
        b.setDefault(True)
        self._place(b, 144, 124, 58, 15)
        b.clicked.connect(self.accept)

    # ------------------------------------------------------------------ 检查更新
    def _on_check_clicked(self) -> None:
        if self._mode == "downloading":
            self._fetcher and self._fetcher.cancel()
            self._on_cancelled()
            return
        if self._mode in ("cancelled", "failed"):
            self._mode = "idle"
            self._start_download()
            return
        if self._mode == "saved":
            self._open_folder()
            return
        if self._mode == "idle" and self._asset:
            self._start_download()
            return
        if self._remote_url:
            QDesktopServices.openUrl(QUrl(self._remote_url))
            return
        from .update import UpdateChecker

        self._status = t("检查中…")
        self._b_check.setEnabled(False)
        self.update()
        self._checker = UpdateChecker(self)
        self._checker.found.connect(self._on_found)
        self._checker.uptodate.connect(self._on_uptodate)
        self._checker.failed.connect(self._on_failed)
        self._checker.start()

    # ------------------------------------------------------------------ 一键下载
    def _start_download(self) -> None:
        """把新 exe 下到旧 exe 旁边，不碰任何数据文件。

        不做自我替换：本程序正开着，Windows 不允许删/覆盖它自己。所以退一步——
        文件放到位，用户关掉它、双击新的，两步。
        """
        from .update import UpdateFetcher

        self._mode = "downloading"
        self._pct = -1
        self._hint = ""
        self._status = t("下载中…")
        self._status_hit = False
        self._b_check.setText(t("取消"))
        self.update()

        # 国内直连 GitHub 常常只有几十 KB/s，35MB 要下好几分钟。
        # 半分钟还没下完就把蓝奏云那条路指出来，别让人干等。
        # 定时器挂在窗口上：窗口一关就跟着销毁，不会回调到已经没了的控件上。
        from PySide6.QtCore import QTimer

        if self._slow_timer is not None:        # 重试时先停掉上一次的计时器
            self._slow_timer.stop()
        self._slow_timer = QTimer(self)
        self._slow_timer.setSingleShot(True)
        self._slow_timer.timeout.connect(self._slow_hint)
        self._slow_timer.start(30_000)

        f = UpdateFetcher(self, self._asset, self._size, self._v_remote)
        f.progress.connect(self._on_progress)
        f.done.connect(self._on_download_done)
        f.failed.connect(self._on_download_failed)
        self._fetcher = f
        f.start()

    def _on_progress(self, got: int, total: int) -> None:
        # 百分比变了才重绘：下载进度一来就是几百次，每次重画整窗不划算
        pct = int(got * 100 / total) if total > 0 else -1
        if pct == self._pct:
            return
        self._pct = pct
        mb = got / (1024 * 1024)
        self._status = (t("下载中 {pct}%（{mb} MB）", pct=pct, mb=f"{mb:.1f}")
                        if pct >= 0 else t("下载中 {x}", x=f"{mb:.1f} MB"))
        self.update()

    def _on_download_done(self, path: str) -> None:
        import os

        self._fetcher = None
        self._mode = "saved"
        self._folder = os.path.dirname(path)
        self._status = t("已下好 {x}", x=os.path.basename(path))
        self._status_hit = True
        self._hint = t("关掉我，双击新的那个；设置和记录都还在")
        self._b_check.setText(t("打开文件夹"))
        self._b_check.setEnabled(True)
        self.update()

    def _on_download_failed(self, why: str) -> None:
        self._fetcher = None
        self._mode = "failed"
        self._status = why
        self._status_hit = False
        self._hint = self._cn_hint()
        self._b_check.setText(t("重试"))
        self._b_check.setEnabled(True)
        self.update()

    def _on_cancelled(self) -> None:
        self._fetcher = None
        self._mode = "cancelled"
        self._status = t("已取消下载")
        self._status_hit = False
        self._hint = self._cn_hint()
        self._b_check.setText(t("重试"))
        self._b_check.setEnabled(True)
        self.update()

    def _slow_hint(self) -> None:
        """下载超过半分钟还没完，就把蓝奏云摆出来——不是催，是给条快路。"""
        if self._mode != "downloading":
            return
        self._hint = t("下载慢的话点「取消」，再点「蓝奏云」")
        self.update()

    def _cn_hint(self) -> str:
        pwd = self._cn[1]
        return (t("点「蓝奏云」更快，提取码 {x}", x=pwd) if pwd
                else t("点「蓝奏云」下载更快"))

    def _open_lanzou(self) -> None:
        from .update import FALLBACK_CN_URL

        QDesktopServices.openUrl(QUrl(self._cn[0] or FALLBACK_CN_URL))

    def _open_github(self) -> None:
        QDesktopServices.openUrl(QUrl(
            self._remote_url
            or "https://github.com/Tao-BlueChubbyFish/Minecraft-Worktimer/releases/latest"))

    def _open_folder(self) -> None:
        if self._folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._folder))

    def closeEvent(self, event):  # noqa: N802
        # 下载中关窗 = 放弃：取消会顺手把半截文件删掉，不留个坏 exe 在文件夹里
        if self._mode == "downloading" and self._fetcher is not None:
            self._fetcher.cancel()
        super().closeEvent(event)

    def reject(self) -> None:
        if self._mode == "downloading" and self._fetcher is not None:
            self._fetcher.cancel()
        super().reject()

    def _on_found(self, version: str, url: str, cn_url: str = "", cn_pwd: str = "") -> None:
        # 默认走 GitHub（正式、无密码）；蓝奏云留在连不上时兜底
        from .update import short_label

        self._status = t("有新版本 {x}", x=short_label(version))
        self._status_hit = True
        self._remote_url = url
        self._cn = (cn_url, cn_pwd)
        self._v_remote = version
        self._asset = getattr(self._checker, "asset_url", "") or ""
        self._size = int(getattr(self._checker, "asset_size", 0) or 0)
        self._mode = "idle"
        self._b_check.setText(t("更新"))
        self._b_check.setEnabled(True)
        self.update()

    def _on_uptodate(self, version: str) -> None:
        self._status = t("已是最新 {x}", x=f"v{version}")
        self._status_hit = False
        self._b_check.setEnabled(True)
        self.update()

    def _on_failed(self) -> None:
        # 连不上多半是 GitHub 在国内被墙。程序下不了，就交给浏览器 + 蓝奏云：
        # 蓝奏云国内秒开，但要输提取码，所以提取码直接写在状态里。
        from .update import FALLBACK_CN_PWD, FALLBACK_CN_URL

        cn_url, cn_pwd = getattr(self, "_cn", ("", ""))
        self._remote_url = cn_url or FALLBACK_CN_URL
        pwd = cn_pwd or FALLBACK_CN_PWD
        self._status = t("连不上，蓝奏云下载（密码 {x}）", x=pwd)
        self._b_check.setText(t("去蓝奏云"))
        self._b_check.setEnabled(True)
        self.update()

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(t("MC 工时牌 {v}（{x}）", v=__version_label__,
                                             x=__version__))
        self._copied = True
        self.update()

    def render_body(self, p: QPainter, w: int, h: int) -> None:
        pal = self.pal
        family = self.family

        pixel_font.draw_cjk(p, 0, self.u(30), t("MC 工时牌"), self.u(13),
                            QColor(pal["text"]), family, bold=True,
                            align="center", max_w=w)
        # 版本号给足字号：这一行就是"我在用哪一版"的答案
        # 像素字体里小写 v 会渲染成倒三角，这里用大写
        pixel_font.draw_cjk(p, 0, self.u(50), __version_label__.upper(), self.u(11),
                            QColor(pal["accent"]), family, bold=True,
                            align="center", max_w=w)

        # 只有源码版才有这一行：exe 用户不需要知道自己是"exe 版"，那是打包方式，
        # 不是他该关心的事。写"源码运行"而不是"开发预览版"——2.0 起已正式发布，
        # 跑源码的人用的是同一个版本，说成"预览"等于告诉他不稳定。
        if not getattr(sys, "frozen", False):
            pixel_font.draw_cjk(p, 0, self.u(70), t("源码运行"), self.u(7),
                                QColor(pal["text_dim"]), family, align="center", max_w=w)

        total = t("累计加班 {x}", x=engine.humanize(self.cumulative))
        pixel_font.draw_cjk(p, 0, self.u(84), total, self.u(8),
                            QColor(pal["text"]), family, align="center", max_w=w)

        if self._hint:
            # 下载相关的说明占掉"陪你数完今天"那一行：两行字刚好说清"下一步做什么"
            pixel_font.draw_cjk(p, 0, self.u(98), self._hint, self.u(7),
                                QColor(pal["text_dim"]), self.read_family, dilate=1,
                                align="center", max_w=w)
        else:
            tip = t("已复制到剪贴板") if self._copied else t("陪你数完今天，就下班。")
            pixel_font.draw_cjk(p, 0, self.u(98), tip, self.u(7),
                                QColor(pal["accent"] if self._copied else pal["text_dim"]),
                                self.read_family, dilate=1, align="center", max_w=w)

        if self._status:
            hit = self._status_hit
            pixel_font.draw_cjk(p, 0, self.u(110), self._status, self.u(7),
                                QColor(pal["accent"] if hit else pal["text_dim"]),
                                self.read_family, dilate=1, align="center", max_w=w)


class StatsDialog(MCDialog):
    W_UNITS = 208
    H_UNITS = 124
    TITLE = "累计加班"

    def __init__(self, parent, cfg, pal, S, dpr, cumulative, store, today_ot):
        self.cumulative = cumulative
        self.store = store
        self.today_ot = today_ot
        super().__init__(parent, cfg, pal, S, dpr)
        b_clear = QPushButton(t("清空累计"), self)
        b_clear.setFont(self._qfont(7))
        self._place(b_clear, 14, 102, 62, 15)
        b_clear.clicked.connect(self._clear)
        b = QPushButton(t("关闭"), self)
        b.setFont(self._qfont(7))
        self._place(b, 136, 102, 58, 15)
        b.clicked.connect(self.accept)

    def _clear(self) -> None:
        if confirm(self, self.cfg, self.pal, self.S, self._dpr, t("清空累计加班"),
                   t("确定清空全部累计加班记录？")):
            self.store.reset_cumulative()
            self.cumulative = 0
            self.today_ot = 0
            self.update()

    def render_body(self, p: QPainter, w: int, h: int) -> None:
        pal = self.pal
        S = self.S
        family = self.family
        pixel_font.draw_cjk(p, self.u(14), self.u(28), t("累计加班总时长"),
                            self.u(8), QColor(pal["text_dim"]), family)

        k = max(2, S * 2)
        h_, m_ = divmod(int(self.cumulative), 60)
        items = []
        if h_:
            items += [("b", f"{h_:02d}", k), ("g", self.u(5)),
                      ("c", t("小时"), self.u(12)), ("g", self.u(4))]
        items += [("b", f"{m_:02d}", k), ("g", self.u(5)), ("c", t("分钟"), self.u(12))]
        pixel_font.draw_items(p, self.u(self.W_UNITS // 2), self.u(56), items,
                              QColor(pal["accent"]), family)

        # 分隔线
        theme.fill(p, self.u(14), self.u(64), w - self.u(28), S,
                   QColor(pal["bevel_dark"]))

        days = int(self.store.data.get("days_counted", 0))
        best = int(self.store.data.get("max_single_day", 0))
        rows = [
            (t("累计记录"), f"{days} {i18n.day_word(days)}"),
            (t("单日最高"), engine.humanize(best)),
            (t("今日加班"), engine.humanize(self.today_ot)),
        ]
        y = 70
        right = self.u(self.W_UNITS - 14)
        for label, value in rows:
            pixel_font.draw_cjk(p, self.u(14), self.u(y), label, self.u(8),
                                QColor(pal["text_dim"]), family)
            pixel_font.draw_cjk(p, 0, self.u(y), value, self.u(8),
                                QColor(pal["text"]), family,
                                align="right", max_w=right)
            y += 9


class DayDialog(MCDialog):
    """今日结算：只讲工作本身，不写花草。

    顶上那行是「累计」——用「一共干了多少天、多少小时」代替「连续准点几天」：
    弹性制没有标准上班时刻，说准点没意义；累计是真实发生过的，谁也赖不掉。
    累计工时按「标准在岗时长 × 登记天数 + 累计加班」推算，因为不加班的日子
    根本不落 ledger，没法逐日累加。这是估算，但方向永远单调向上。

    底下三件才是「记事」：我常几点到、今天怎么样、今天想说什么。
    高度按内容算，没有内容就不留空行。
    """

    W_UNITS = 208
    TITLE = "今日结算"

    def __init__(self, parent, cfg, pal, S, dpr, store, rule, now, live_ot):
        self.store = store
        self.rule = rule
        self.now = now
        self.live_ot = max(0, int(live_ot))
        self._st = self._stat()
        self._rows_cache = self._rows()
        self._verdict = self._make_verdict()
        self._note_lines = _note_lines(self.store.note(self.now.date()))
        self.H_UNITS = (82 + 12 * len(self._rows_cache)
                        + (14 if self._verdict else 0)
                        + (12 * len(self._note_lines)) + 28)
        super().__init__(parent, cfg, pal, S, dpr)
        b_copy = QPushButton(t("复制"), self)
        b_copy.setFont(self._qfont(7))
        self._place(b_copy, 44, self.H_UNITS - 24, 56, 15)
        b_copy.clicked.connect(self._copy)
        self._b_copy = b_copy
        if self._st["start"] is None:
            b_copy.setEnabled(False)
        b = QPushButton(t("关闭"), self)
        b.setFont(self._qfont(7))
        b.setDefault(True)
        self._place(b, 108, self.H_UNITS - 24, 56, 15)
        b.clicked.connect(self.accept)

    def _copy_text(self) -> str:
        st = self._st
        txt = t("{d} {a}→{b}，有效 {e}",
                d=self.now.strftime("%m-%d"),
                a=st["start"].strftime("%H:%M"),
                b=st["off"].strftime("%H:%M"),
                e=engine.humanize(st["effective"]))
        if self.live_ot:
            txt += t("，加班 {o}", o=engine.humanize(self.live_ot))
        return txt

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self._copy_text())
        self._b_copy.setText(t("已复制"))

    # ------------------------------------------------------------------
    def _stat(self) -> dict:
        today = self.now.date()
        start = self.store.work_start(today)
        st = {"start": start, "off": None, "effective": 0, "diff": None}
        if start is None:
            return st
        off = engine.offwork_at(today, start, self.rule)
        st["off"] = off
        seated = max(0, int((self.now - datetime.combine(today, start)).total_seconds() // 60))
        lunch = int(self.rule.lunch_overlap_minutes(start, self.now.time()))
        st["effective"] = max(0, seated - lunch)
        # 只有过了下班点，和昨天比才公平：否则拿半天比人家一整天，永远显示负数
        yday = self.store.day_minutes(today - timedelta(days=1), self.rule)
        if yday is not None and self.now >= off:
            st["diff"] = st["effective"] - yday
        return st

    def _rows(self) -> list[tuple[str, str]]:
        """今天的三四行就够了。数据不全的不出现，不留 0 和 —。

        不列「本周累计」：一周面板里有合计，这里再写一遍只是把面板塞满。
        不列「对比昨天」：短评已经说了"比昨天早走/晚走"，同一件事说两遍。
        """
        st = self._st
        start = st["start"]
        if start is None:
            return [(t("到岗"), t("还没登记"))]
        off = st["off"]
        rows = [
            (t("在岗时段"), f"{start.strftime('%H:%M')} → {off.strftime('%H:%M')}"),
            (t("有效工时"), engine.humanize(st["effective"])),
        ]
        if self.live_ot:
            rows.append((t("今日加班"), engine.humanize(self.live_ot)))
        typical = self.store.typical_start(self.now.date())
        if typical is not None:
            rows.append((t("常在"), t("{x} 前后到岗", x=typical.strftime('%H:%M'))))
        return rows

    def _make_verdict(self) -> str:
        """一句实话。上班中间不评价——那时候说什么都像催促。"""
        st = self._st
        if st["start"] is None:
            return ""
        if self.now < st["off"]:
            return ""
        if self.live_ot >= 60:
            return t("今天多干了不少，早点睡")
        if self.live_ot > 0:
            return t("加了会儿，不算多")
        diff = st["diff"]
        if diff is not None and diff <= -30:
            return t("比昨天早走，挺好")
        if diff is not None and diff >= 30:
            return t("比昨天晚走，明天早点")
        return t("今天没吃亏")

    def render_body(self, p: QPainter, w: int, h: int) -> None:
        pal = self.pal
        S = self.S
        family = self.family

        days = self.store.worked_days()
        total = self.store.worked_minutes(self.rule, self.live_ot)
        pixel_font.draw_cjk(p, self.u(14), self.u(28), t("累计"), self.u(8),
                            QColor(pal["text_dim"]), family)

        k = max(2, S * 2)
        pixel_font.draw_items(p, self.u(self.W_UNITS // 2), self.u(54),
                              [("b", f"{days}", k), ("g", self.u(5)),
                               ("c", i18n.day_word(days), self.u(12))],
                              QColor(pal["accent"]), family)
        pixel_font.draw_cjk(p, self.u(14), self.u(60),
                            t("共 {x}", x=engine.humanize(total)), self.u(8),
                            QColor(pal["text"]), family, align="center",
                            max_w=w - self.u(28))

        theme.fill(p, self.u(14), self.u(72), w - self.u(28), S, QColor(pal["bevel_dark"]))

        right = self.u(self.W_UNITS - 14)
        y = 82
        for label, value in self._rows_cache:
            pixel_font.draw_cjk(p, self.u(14), self.u(y), label, self.u(8),
                                QColor(pal["text_dim"]), family)
            pixel_font.draw_cjk(p, 0, self.u(y), value, self.u(8),
                                QColor(pal["text"]), family,
                                align="right", max_w=right)
            y += 12

        y = 82 + 12 * len(self._rows_cache)
        if self._verdict:
            theme.fill(p, self.u(14), self.u(y), w - self.u(28), S,
                       QColor(pal["bevel_dark"]))
            pixel_font.draw_cjk(p, self.u(14), self.u(y + 6), self._verdict, self.u(8),
                                QColor(pal["accent"]), self.read_family, dilate=1)
            y += 14
        for i, line in enumerate(self._note_lines):
            # 只有第一行带"吐槽："；第二行顶格接着写，省下来的宽度给正文
            text = t("吐槽：{x}", x=line) if i == 0 else line
            pixel_font.draw_cjk(p, self.u(14), self.u(y + 3 + 12 * i), text,
                                self.u(7), QColor(pal["text_dim"]), self.read_family,
                                dilate=1, max_w=w - self.u(28))


class WeekDialog(MCDialog):
    """一周：七天各一根柱子，柱高就是当天的有效工时。

    比七行数字好读——哪几天长、哪几天短，一眼分得出来。
    超出标准工时的天用亮色，不加文字标注：这个尺度下字最容易读错。
    """

    W_UNITS = 208
    H_UNITS = 172
    TITLE = "一周"

    def __init__(self, parent, cfg, pal, S, dpr, store, rule, now, live_ot):
        self.store = store
        self.rule = rule
        self.now = now
        self.live_ot = max(0, int(live_ot))
        super().__init__(parent, cfg, pal, S, dpr)
        b = QPushButton(t("关闭"), self)
        b.setFont(self._qfont(7))
        self._place(b, 74, 150, 60, 15)
        b.clicked.connect(self.accept)

    def render_body(self, p: QPainter, w: int, h: int) -> None:
        pal = self.pal
        S = self.S
        family = self.family
        today = self.now.date()
        week = self.store.week_minutes(today, self.rule, self.live_ot)
        base = max(1, int(round(self.rule.net_minutes)))
        total = sum(v for _, v in week if v)
        pixel_font.draw_cjk(p, self.u(14), self.u(28), t("本周"), self.u(8),
                            QColor(pal["text_dim"]), family)
        pixel_font.draw_cjk(p, self.u(14), self.u(38), t("共 {x}", x=engine.humanize(total)),
                            self.u(9), QColor(pal["text"]), family)

        # 和上周比：让人看见趋势，而不只是本周的形状
        last = self.store.week_total(today - timedelta(days=today.weekday() + 7),
                                     self.rule, today, self.live_ot)
        if last:
            diff = total - last
            if abs(diff) < 5:
                trend = t("和上周差不多")
            else:
                trend = (t("比上周多 {x}", x=engine.humanize(abs(diff))) if diff > 0
                         else t("比上周少 {x}", x=engine.humanize(abs(diff))))
            pixel_font.draw_cjk(p, self.u(14), self.u(52), trend, self.u(8),
                                QColor(pal["text_dim"]), self.read_family, dilate=1)

        bottom = self.u(124)
        top = self.u(78)
        max_h = bottom - top
        bw = self.u(20)
        gap = self.u(5)
        x0 = self.u(16)
        for i, (d, mins) in enumerate(week):
            x = x0 + i * (bw + gap)
            if mins is None:
                theme.fill(p, x, bottom - S, bw, S, QColor(pal["track"][1]))
            else:
                bar = max(S, int(max_h * min(1.0, mins / base * 0.9)))
                color = pal["fill_light"] if mins > base else pal["fill"][1]
                theme.fill(p, x, bottom - bar, bw, bar, QColor(color))
                if d == today:
                    theme.fill(p, x, bottom - bar, bw, max(2, S), QColor(pal["bevel_light"]))
            pixel_font.draw_cjk(p, x, self.u(128), i18n.day_chars()[i], self.u(8),
                                QColor(pal["accent"] if d == today else pal["text_dim"]),
                                family, align="center", max_w=bw)

        pixel_font.draw_cjk(p, self.u(14), self.u(140), t("亮色 = 超出标准工时"),
                            self.u(7), QColor(pal["text_dim"]), self.read_family,
                            dilate=1)


# 输入框里的那行提示：一天换一句，不重复。都是让人敢写的话——
# 写下来这一步本身有门槛，提示语太正式，就更不想写了。
NOTE_HINTS = (
    "烦心事都写在这里，本宝宝帮你记住！",
    "今天谁惹你了？写两句，别憋着。",
    "骂吧，写完就放下。",
    "不写名字也行，反正它不会告状。",
    "今天有什么想吐槽的？",
    "写下来就存住了，明天再看也不迟。",
)


class NoteDialog(MCDialog):
    """吐槽两句：今天想说的，不必是工作。

    存进 data.json 的 notes，按天一条，跟着 schedule 一起被修剪。
    「今日结算」底部会显示今天那句——它和工作数据不是一类东西，所以另起一行。

    输入框是多行的：一句吐槽常常不止一句，只给一个单行框，写到边缘就没法往下。
    一天仍然只存一条（不是流水），写多行就是同一条里的好几句。

    按钮用「取消 / 确定」而不是「清空 / 记住」：清空看着像"要把我写的删掉"，
    实际上它以前是"清空并保存"，取消才是人真正想表达的那个意思。
    真想删掉这句，把内容删干净再按确定就行。
    """

    W_UNITS = 208
    H_UNITS = 116
    TITLE = "吐槽两句"
    SHOW_ICON = False

    LIMIT = NOTE_LIMIT   # 与存储上限同一个数：输入框多写的字不会被悄悄截掉

    def __init__(self, parent, cfg, pal, S, dpr, text: str = "", day=None):
        super().__init__(parent, cfg, pal, S, dpr)
        self.edit = QPlainTextEdit(self)
        self.edit.setFont(self._qfont(8))
        self.edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        seed = (day or getattr(parent, "_day", None))
        hint = t(NOTE_HINTS[(seed.toordinal() if seed else 0) % len(NOTE_HINTS)])
        self.edit.setPlaceholderText(hint)
        self.edit.setPlainText(text or "")
        self.edit.setStyleSheet(
            f"QPlainTextEdit{{background:{pal['panel_shade'][0]};color:{pal['text']};"
            f"border:2px solid {pal['bevel_dark']};padding:2px 4px;}}"
        )
        self._place(self.edit, 14, 26, self.W_UNITS - 28, 60)

        b_cancel = QPushButton(t("取消"), self)
        b_cancel.setFont(self._qfont(7))
        self._place(b_cancel, 14, 92, 60, 15)
        b_cancel.clicked.connect(self.reject)
        b_ok = QPushButton(t("确定"), self)
        b_ok.setFont(self._qfont(7))
        self._place(b_ok, 134, 92, 60, 15)
        b_ok.clicked.connect(self.accept)
        self.edit.setFocus()
        self.edit.moveCursor(QTextCursor.MoveOperation.End)

    def text(self) -> str:
        return self.edit.toPlainText().strip()[:self.LIMIT]


def confirm(parent, cfg, pal, S, dpr, title, message) -> bool:
    dlg = ConfirmDialog(parent, cfg, pal, S, dpr, title, message)
    return bool(dlg.exec())


class SettingsDialog(PlaceCheckMixin, MCDialog):
    """设置：上班时间 / 下班时间 / 午休开始 / 午休时长 / 哪几天上班。

    下班时间是直接选的，不是"上班加八小时"算出来的——公司几点下班是定死的。
    只有第一次打开（还没选过）时，才按 9 小时在岗（含午休）推一个默认值垫在框里，
    用户改一次，以后就一直用他选的那个。

    休息日给了七个可点的小格，因为它真的不是"双休/单休"两档：有人单休，
    有人周六休但周日上班。点亮 = 那天上班，灰 = 那天休息。
    """

    W_UNITS = 212
    H_UNITS = 236
    TITLE = "设置"

    # 七个格子在这一行里的位置（布局单位）：点亮=上班，灰=休息
    CELL_X = 52
    CELL_Y = 116
    CELL_W = 19
    CELL_H = 13
    CELL_GAP = 2

    STEP_W = 14          # 步进器方按钮的边长（单位）
    STEP_H = 14

    def __init__(self, parent, cfg, pal, S, dpr, current):
        self._start = current or engine.parse_hhmm(
            cfg.get("schedule.default_work_start", "09:00"), dt_time(9, 0))
        self._lunch_start = engine.parse_hhmm(cfg.get("schedule.lunch_start", "12:00"),
                                              dt_time(12, 0))
        self._lunch_min = int(cfg.get("schedule.lunch_minutes", 60) or 0)
        self._days = {int(x) for x in (cfg.get("schedule.workdays") or [1, 2, 3, 4, 5])}
        text = str(cfg.get("schedule.offwork_time") or "").strip()
        if ":" in text:
            self._offwork = engine.parse_hhmm(text, dt_time(18, 0))
            # 弹性上班：今天是 9:00 来的，而那个下班时刻是对着 8:30 设的，
            # 打开设置时先按偏移平移过来，别让人以为下班还是老时间。
            try:
                off0 = engine.build_rule(cfg).offwork_for(self._start)
                if off0 is not None:
                    self._offwork = off0
            except Exception:
                pass
        else:
            # 还没选过：按 9 小时在岗（含午休）算一个，垫在输入框里等下改
            self._offwork = engine.suggested_offwork(self._start,
                                                     engine.build_rule(cfg))
        super().__init__(parent, cfg, pal, S, dpr)
        self._steps: list[tuple] = []          # (按钮, x, y, 符号)，绘制与命中都看它

        self._t_start = TimeInput(self, pal, self.S, self._dpr, self.family, self._start)
        self._place(self._t_start, 96, 24, TimeInput.W_UNITS, TimeInput.H_UNITS)

        # 下班时间：直接填钟点，不是在岗时长倒推。
        # 公司几点走是定死的，"17:30 下班"比"在岗 8.5 小时"更像人会说的那句话；
        # 在岗时长由它反算（含午休），只用来显示和推累计。
        self._t_end = TimeInput(self, pal, self.S, self._dpr, self.family, self._offwork)
        self._place(self._t_end, 96, 48, TimeInput.W_UNITS, TimeInput.H_UNITS)

        self._t_lunch = TimeInput(self, pal, self.S, self._dpr, self.family,
                                  self._lunch_start)
        self._place(self._t_lunch, 96, 72, TimeInput.W_UNITS, TimeInput.H_UNITS)

        # 午休时长：两边各一个 15 分钟的加减键
        self._mk_step(96, 98, "-", lambda: self._bump("lunch", -15))
        self._mk_step(168, 98, "+", lambda: self._bump("lunch", 15))

        # 真实天气：勾上才展开地点。并进这里之后，设过也能随时改，
        # 不像原来只有首次那个窗能设。
        self.use_real = str(cfg.get("weather.mode", "random")) == "real"
        self.place = str(cfg.get("weather.place", "") or "")
        self._chk_w = QPushButton("", self)
        self._chk_w.setCheckable(True)
        self._chk_w.setChecked(self.use_real)
        self._chk_w.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._chk_w.setStyleSheet("QPushButton{background:transparent;border:none;}"
                                  "QPushButton:hover{background:rgba(255,255,255,26);}")
        self._place(self._chk_w, 12, 166, 188, 16)
        self._chk_w.toggled.connect(self._on_weather_toggle)

        self._place_edit = QLineEdit(self)
        self._place_edit.setFont(self._qfont(8))
        self._place_edit.setMaxLength(24)
        self._place_edit.setPlaceholderText(t("比如 杭州"))
        self._place_edit.setText(self.place)
        self._place_edit.setStyleSheet(
            f"QLineEdit{{background:{pal['panel_shade'][0]};color:{pal['text']};"
            f"border:2px solid {pal['bevel_dark']};padding:2px 4px;}}")
        self._place(self._place_edit, 40, 184, 156, 18)
        self._place_edit.setVisible(self.use_real)
        self._init_place_check()

        b_cancel = QPushButton(t("取消"), self)
        b_cancel.setFont(self._qfont(7))
        self._place(b_cancel, 76, 214, 54, 15)
        b_cancel.clicked.connect(self.reject)

        b_ok = QPushButton(t("保存"), self)
        b_ok.setObjectName("primary")
        b_ok.setFont(self._qfont(7, bold=True))
        b_ok.setDefault(True)
        self._place(b_ok, 134, 214, 58, 15)
        b_ok.clicked.connect(self.accept)

    def _on_weather_toggle(self, on: bool) -> None:
        self._place_edit.setVisible(bool(on))
        if on:
            self._place_edit.setFocus()
            self._on_place_typed(self._place_edit.text())
        else:
            self._wx_timer.stop()
            self._wx_state = "idle"
            self._wx_name = ""
        self.update()

    def weather_choice(self):
        """(要不要真实天气, 地点)。以控件当前状态为准，不看 __init__ 时的快照。"""
        return (bool(self._chk_w.isChecked()),
                self._place_edit.text().strip())

    # ------------------------------------------------------------------
    def _mk_step(self, x: float, y: float, text: str, cb) -> None:
        """步进器：透明按钮只当点击层，方块和符号都由 render_body 自绘。

        直接摆一个带文字的 QPushButton，长出来就是 Windows 原生 3D 按钮，
        符号还是系统字体渲染的、边缘带子像素彩色——跟整窗的像素风完全两回事。
        所以按钮本身清空、透明、无边框，画法交给 _draw_steps（同 self._chk 那套）。
        """
        b = QPushButton("", self)
        b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        b.setStyleSheet("QPushButton{background:transparent;border:none;}")
        # 午休两小时要按 4 次 +，太琐碎：按住不放连续加
        b.setAutoRepeat(True)
        b.setAutoRepeatDelay(400)
        b.setAutoRepeatInterval(90)
        self._place(b, x, y, self.STEP_W, self.STEP_H)
        b.clicked.connect(lambda _=False: cb())
        # 悬停 / 按下都要重画，否则方块不会跟着凹下去
        b.pressed.connect(self.update)
        b.released.connect(self.update)
        b.installEventFilter(self)
        self._steps.append((b, x, y, text))

    def eventFilter(self, obj, ev):  # noqa: N802
        if ev.type() in (QEvent.Type.Enter, QEvent.Type.Leave):
            self.update()
        return super().eventFilter(obj, ev)

    def _draw_steps(self, p: QPainter) -> None:
        """14×14 的小方按钮：MC 立体边框 + 5×7 像素符号，坐标取自 _mk_step 的记录。"""
        pal = self.pal
        S = self.S
        w = self.u(self.STEP_W)
        h = self.u(self.STEP_H)
        for b, x, y, text in self._steps:
            bx, by = self.u(x), self.u(y)
            down = b.isDown()
            theme.draw_button(p, bx, by, w, h, S, pal,
                              pressed=down, hover=b.underMouse())
            k = max(1, (h // 2) // pixel_font.GLYPH_H)
            tw = pixel_font.text_width(text, k)
            th = pixel_font.text_height(k)
            # 按下时符号跟着凹 1 单位，不然只是框变了、字没动，看着像没按
            pixel_font.draw_bits(p, bx + (w - tw) // 2,
                                 by + (h - th) // 2 + (S if down else 0),
                                 text, k, QColor(pal["text"]))

    def _bump(self, _kind: str, delta) -> None:
        self._lunch_min = max(0, min(240, self._lunch_min + int(delta)))
        self.update()

    # ------------------------------------------------------------------ 休息日
    def _day_at(self, pos) -> int:
        """点在哪个格子上？返回 1~7，点空返回 0。"""
        dpr = self._dpr or 1.0
        ux = pos.x() * dpr / max(1, self.S)
        uy = pos.y() * dpr / max(1, self.S)
        if not (self.CELL_Y - 1 <= uy <= self.CELL_Y + self.CELL_H + 1):
            return 0
        for i in range(7):
            x0 = self.CELL_X + i * (self.CELL_W + self.CELL_GAP)
            if x0 <= ux <= x0 + self.CELL_W:
                return i + 1
        return 0

    def _toggle_day(self, day: int) -> None:
        if day in self._days:
            if len(self._days) <= 1:       # 一个星期一天班都不上，不成立
                return
            self._days.discard(day)
        else:
            self._days.add(day)
        self.update()

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            day = self._day_at(event.position().toPoint())
            if day:
                self._toggle_day(day)
                return
        super().mousePressEvent(event)

    # ------------------------------------------------------------------
    def result(self):
        """(上班时间, 下班时间, 午休开始, 午休分钟, 上班日列表)"""
        return (self._t_start.value, self._t_end.value,
                self._t_lunch.value, int(self._lunch_min), sorted(self._days))

    def _preview_span(self) -> str:
        """按当前四项算出的在岗 / 有效工时；下班早于上班时给个提醒。"""
        try:
            off = self._t_end.value
            if off == self._t_start.value:
                return t("上班和下班一样，先改一个")
            if off < self._t_start.value:
                return t("下班早于上班，会当成跨夜")
            rule = engine.Rule(offwork=off,
                               lunch_start=self._t_lunch.value,
                               lunch_end=engine.shift_time(self._t_lunch.value,
                                                           self._lunch_min))
            span = int(rule.span_minutes(self._t_start.value))
            net = int(rule.target_minutes(self._t_start.value))
            return t("在岗 {x}（含午休） · 有效 {y}",
                     x=engine.humanize(span), y=engine.humanize(net))
        except Exception:
            return ""

    def _draw_day_cell(self, p: QPainter, i: int, on: bool) -> None:
        """一格：点亮=上班（草绿底），灰=休息（凹陷暗底）。"""
        pal = self.pal
        S = self.S
        x = self.u(self.CELL_X + i * (self.CELL_W + self.CELL_GAP))
        y = self.u(self.CELL_Y)
        w = self.u(self.CELL_W)
        h = self.u(self.CELL_H)
        if on:
            theme.fill(p, x, y, w, h, QColor(pal["grass"][1]))
            theme.fill(p, x, y, w, S, QColor(pal["bevel_light"]))
            theme.fill(p, x, y, S, h, QColor(pal["bevel_light"]))
            theme.fill(p, x, y + h - S, w, S, QColor(pal["grass"][4]))
            theme.fill(p, x + w - S, y, S, h, QColor(pal["grass"][4]))
            ink = QColor(pal["text_on_grass"])
        else:
            theme.fill(p, x, y, w, h, QColor(pal["panel_shade"][0]).darker(112))
            theme.fill(p, x, y, w, S, QColor(pal["bevel_dark"]))
            theme.fill(p, x, y, S, h, QColor(pal["bevel_dark"]))
            ink = QColor(pal["text_dim"]).darker(118)
        theme.fill(p, x, y, w, S, QColor(pal["outline"]))
        theme.fill(p, x, y + h - S, w, S, QColor(pal["outline"]))
        theme.fill(p, x, y, S, h, QColor(pal["outline"]))
        theme.fill(p, x + w - S, y, S, h, QColor(pal["outline"]))
        pixel_font.draw_cjk_vcenter(p, x, y, h, i18n.day_chars()[i], self.u(8), ink,
                                    self.family, bold=True, align="center", max_w=w)

    def render_body(self, p: QPainter, w: int, h: int) -> None:
        pal = self.pal
        fam = self.family
        dim = QColor(pal["text_dim"])
        ink = QColor(pal["text"])

        rows = ((26, t("上班时间")), (50, t("下班时间")),
                (74, t("午休开始")), (98, t("午休多长")))
        for y, text in rows:
            pixel_font.draw_cjk(p, self.u(14), self.u(y + 4), text, self.u(9), ink, fam)

        # 步进器的方块画在正文上面一层（按钮本身是透明的点击层）
        self._draw_steps(p)

        label = t("{m} 分钟", m=self._lunch_min)
        tw, _th = pixel_font.measure_cjk(label, self.u(9), fam, bold=True)
        pixel_font.draw_cjk(p, self.u(139) - tw // 2, self.u(96), label, self.u(9),
                            QColor(pal["accent"]), fam, bold=True)

        # 休息日：一共七天，点亮的那几天算上班
        pixel_font.draw_cjk(p, self.u(14), self.u(120), t("上班日"), self.u(9), ink, fam)
        for i in range(7):
            self._draw_day_cell(p, i, (i + 1) in self._days)

        theme.fill(p, self.u(14), self.u(136), w - self.u(28), self.S,
                   QColor(pal["bevel_dark"]))
        hint = self._preview_span()
        if hint:
            pixel_font.draw_cjk(p, 0, self.u(142), hint, self.u(8), dim,
                                self.read_family, dilate=1, align="center", max_w=w)
        # 点了最后一格会点不动，这里说明一句，免得以为坏了
        if len(self._days) <= 1:
            pixel_font.draw_cjk(p, 0, self.u(153), t("至少留一天上班"), self.u(7),
                                QColor(pal["warn"]), self.read_family, dilate=1,
                                align="center", max_w=w)
        else:
            pixel_font.draw_cjk(p, 0, self.u(153), t("点亮=上班，灰=休息（点一下切换）"),
                                self.u(7), dim, self.read_family, dilate=1,
                                align="center", max_w=w)

        # 真实天气：同一套方块勾选，勾上才展开地点
        wx, wy, ws = self.u(14), self.u(166), self.u(10)
        theme.fill(p, wx, wy, ws, ws, QColor("#3a3a3a"))
        theme.fill(p, wx + self.S, wy + self.S, ws - 2 * self.S, ws - 2 * self.S,
                   QColor("#e2e2e2"))
        if self._chk_w.isChecked():
            theme.fill(p, wx + self.S, wy + self.S, ws - 2 * self.S, ws - 2 * self.S,
                       QColor(pal["accent"]))
            tick = QColor("#1b2f10")
            for i in range(3):
                theme.fill(p, wx + (2 + i) * self.S, wy + (5 + i) * self.S,
                           self.S, self.S, tick)
            for i in range(5):
                theme.fill(p, wx + (4 + i) * self.S, wy + (7 - i) * self.S,
                           self.S, self.S, tick)
        pixel_font.draw_cjk(p, self.u(28), self.u(166), t("真实天气"), self.u(9), ink, fam)
        if not self._chk_w.isChecked():
            return
        pixel_font.draw_cjk(p, self.u(14), self.u(190), t("地点"), self.u(9), ink, fam)
        self._draw_place_hint(p, 40, 204, 7, 156)
