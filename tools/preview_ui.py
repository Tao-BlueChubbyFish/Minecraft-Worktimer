"""渲染 README 用的预览图（仅开发用，不参与打包）。

用法：python tools/preview_ui.py
输出：assets/ 下 README 实际引用的那 8 张，一张不多：
    preview.png            计时中
    preview_lunch.png      休息中
    preview_overtime.png   加班中（木牌已经挂上）
    preview_plank.png      刚过下班点
    preview_offer.png      回家 / 再干会儿
    preview_celebrate.png  回家那一刻的烟花
    preview_mini.png       mini 档：只有一条进度条
    preview_settings.png   设置窗

为什么改成"只出这 7 张"：早先的版本按 3 个档位 × 7 个状态铺开，一次写 21 个文件，
其中 14 个没人引用；README 只用到 5 个，另外 4 张（木牌 / 选择 / 烟花 / 设置）
没有生成脚本，一直靠手工截图，于是长期停在旧版式上。
"""
from __future__ import annotations

import sys
import tempfile
from datetime import date, datetime, time as dt_time
from pathlib import Path

# 用真实平台渲染，offscreen 下拿不到中文字体会渲染成方框

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

# --lang=en 出英文版图（README.en.md 用），其余参数照旧
LANG = "en" if "--lang=en" in sys.argv else "zh"
app = QApplication([a for a in sys.argv if not a.startswith("--lang")])

from app import engine  # noqa: E402
from app import i18n  # noqa: E402
from app import pixel_font  # noqa: E402

i18n.set_language(LANG)

pixel_font.load_bundled(ROOT / "assets" / "fonts")

from app.config import Config  # noqa: E402
from app.render import palette as palette_mod  # noqa: E402
from app.store import Store  # noqa: E402
from app.widget import TimerWidget  # noqa: E402

OUT = ROOT / "assets" / "en" if LANG == "en" else ROOT / "assets"
OUT.mkdir(parents=True, exist_ok=True)

DAY = date(2026, 11, 18)
START = dt_time(9, 0)


class _Frozen:
    """冻结时间：问候语、木牌箭头都靠 perf_counter() 闪，不冻会拍到随机相位。"""

    def perf_counter(self) -> float:
        return 0.0

    def time(self) -> float:
        return 0.0


def _freeze() -> None:
    for name, mod in list(sys.modules.items()):
        if (name == "app" or name.startswith("app.")) and hasattr(mod, "_time"):
            mod._time = _Frozen()


def _widget(cfg: Config) -> TimerWidget:
    return TimerWidget(cfg, Store(Path(tempfile.mkdtemp()) / "data.json"),
                       engine.build_rule(cfg))


def _shot(w: TimerWidget, name: str) -> None:
    img = QImage(w.W_UNITS * w.S, w.H_UNITS * w.S,
                 QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, False)
    w.render_canvas(p, img.width(), img.height())
    p.end()
    img.save(str(OUT / name))
    print("saved", name, img.width(), "x", img.height())


def _at(w: TimerWidget, when: datetime, start: dt_time = START) -> None:
    w._day = when.date()
    w.store.set_work_start(when.date(), start)
    w.snap = engine.snapshot(when, start, w.rule)
    w._refresh_palette(when, force=True)


def main() -> None:
    _freeze()
    tmp = Path(tempfile.mkdtemp())
    cfg = Config(tmp / "config.json")     # 独立配置，不污染项目的 config.json
    cfg.set("ui.pixel_scale", 2)          # 与 2560×1440 实机一致
    cfg.set("ui.language", LANG)
    cfg.set("ui.fx.fps", "high")
    cfg.set("schedule.default_work_start", "09:00")
    cfg.save()

    # 1) 计时中 / 休息中 / 加班中
    for name, when in (("preview.png", datetime(2026, 11, 18, 15, 20)),
                       ("preview_lunch.png", datetime(2026, 11, 18, 12, 30)),
                       ("preview_overtime.png", datetime(2026, 11, 18, 19, 10))):
        w = _widget(cfg)
        _at(w, when)
        _shot(w, name)
        w.deleteLater()

    # 2) 刚过下班点：木牌挂出来，加班计数还是 0
    w = _widget(cfg)
    _at(w, datetime(2026, 11, 18, 18, 2))
    _shot(w, "preview_plank.png")
    w.deleteLater()

    # 3) 回家 / 再干会儿
    w = _widget(cfg)
    _at(w, datetime(2026, 11, 18, 18, 5))
    w._offer_open = True
    _shot(w, "preview_offer.png")
    w.deleteLater()

    # 4) 选了「回家」那一刻：烟花 + 彩纸
    w = _widget(cfg)
    _at(w, datetime(2026, 11, 18, 18, 5))
    w._evening_choice = "home"
    w._fx_kind = "home"
    w._fx_t = 0.55                        # 六簇错峰炸开到一半
    _shot(w, "preview_celebrate.png")
    w.deleteLater()

    # 5) mini 档：整窗只有一条进度条
    cfg_mini = Config(tmp / "config_mini.json")
    cfg_mini.set("ui.pixel_scale", 2)
    cfg_mini.set("ui.language", LANG)
    cfg_mini.set("ui.size_tier", "mini")
    cfg_mini.set("schedule.default_work_start", "09:00")
    cfg_mini.save()
    w = _widget(cfg_mini)
    _at(w, datetime(2026, 11, 18, 15, 20))
    _shot(w, "preview_mini.png")
    w.deleteLater()

    # 6) 设置窗：直接用它的正文绘制，省得真开一个模态框
    from app.dialogs import SettingsDialog  # noqa: E402

    pal = palette_mod.palette_at(palette_mod.PALETTES["grass_stone"], 13.0, "autumn")
    dlg = SettingsDialog(None, cfg, pal, 2, 1.0, START)
    # 设置窗里有一堆子控件（两个时间输入框、四个按钮），只调 render_body 画不出来。
    # 用 WA_DontShowOnScreen + grab()：布局与子控件都算完，但屏幕上不闪一下。
    dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    dlg.resize(dlg.W_UNITS * 2, dlg.H_UNITS * 2)
    dlg.show()
    app.processEvents()
    dlg.clearFocus()                     # 输入框刚拿到焦点时会画出深色分段框，截图里像全选
    app.processEvents()
    img = dlg.grab().toImage()
    dlg.hide()
    img.save(str(OUT / "preview_settings.png"))
    print("saved preview_settings.png", img.width(), "x", img.height())


if __name__ == "__main__":
    main()
