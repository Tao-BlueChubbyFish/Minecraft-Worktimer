"""美术改动对照图：出一组"放大 N 倍 + 1:1"截图，用于改动前后肉眼比对。

    python tools/art_compare.py <输出目录>            # 拍当前代码
    python tools/art_compare.py --sheet <前> <后> <输出目录>

第一条命令拍四张图（全景 1:1 / 云 8 倍 / 花冠 8 倍 / 草叶 8 倍）。
第二条命令把两次拍的图左右并成对比图，左=改动前，右=改动后。

为什么不逐像素比对：这一轮改的就是像素，比对只会告诉你"全都不一样"。
要看的是"变好还是变糊"，只能靠眼睛，所以这里负责把画面放大到看得清。

固定日期 + 固定时刻 + 固定进度，两次拍出来才有可比性。日期必须选晴天：
雨天的冷色调会盖住云和花的层次，改了半天看不出差别。
"""
from __future__ import annotations

import sys
import tempfile
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPoint, QRect, Qt             # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication                # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from app import engine, weather                           # noqa: E402
from app.config import Config                             # noqa: E402
from app.store import Store                               # noqa: E402
from app.widget import TimerWidget                        # noqa: E402

# 裁切窗口：(名字, 左边, 顶边, 宽, 高) —— 画布绝对单位，放大倍数。
# 标准档进度条占 y 60~87（天空 61~77、草地 77~87），见 widget.FULL_LAYOUT。
# 云和花要分开拍：花长到 13 单位高，会盖住天空，同一个进度下两头都看不清。
CROPS = {
    "sky": (
        ("02_云", 14, 60, 56, 17, 6),
    ),
    "meadow": (
        ("03_花冠", 100, 65, 30, 14, 8),
        ("04_草叶", 44, 72, 40, 14, 8),
    ),
}
# 云要拍"几乎没开垦"的状态：花能长到 13 单位高，一开满就把天空挡掉了。
RATIO_SKY, RATIO_MEADOW, RATIO_FULL = 0.02, 0.88, 0.55


class _Frozen:
    def perf_counter(self) -> float:
        return 0.0

    def time(self) -> float:
        return 0.0


for _name, _mod in list(sys.modules.items()):
    if _name == "app" or _name.startswith("app."):
        if hasattr(_mod, "_time"):
            _mod._time = _Frozen()


def clear_day(start: date = date(2026, 10, 1)) -> date:
    """秋天里挑一个晴天：雨天会压色，看不出云的层次。"""
    for i in range(200):
        d = start + timedelta(days=i)
        if weather.weather_of(d) == weather.CLEAR:
            return d
    raise SystemExit("200 天里找不到晴天")


DAY = clear_day()
WHEN = datetime.combine(DAY, time(11, 0))


def build(ratio: float) -> TimerWidget:
    tmp = Path(tempfile.mkdtemp(prefix="mca_")) / "s"
    tmp.mkdir(parents=True, exist_ok=True)
    cfg = Config(tmp / "config.json")
    cfg.set("ui.pixel_scale", 2)
    cfg.save()
    store = Store(tmp / "data.json")
    store.set_work_start(DAY, time(9, 0))
    w = TimerWidget(cfg, store, engine.build_rule(cfg))
    w._day = DAY
    w.snap = engine.snapshot(WHEN, time(9, 0), w.rule)
    w._refresh_palette(WHEN, force=True)
    w._animating = True
    w._anim_ratio = ratio
    return w


def render(w: TimerWidget) -> QImage:
    img = QImage(w.W_UNITS * w.S, w.H_UNITS * w.S,
                 QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, False)
    w.render_canvas(p, img.width(), img.height())
    p.end()
    return img


def _zoom(img: QImage, k: int) -> QImage:
    return img.scaled(img.width() * k, img.height() * k,
                      Qt.AspectRatioMode.IgnoreAspectRatio,
                      Qt.TransformationMode.FastTransformation)


def shoot(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for scene, ratio in (("sky", RATIO_SKY), ("meadow", RATIO_MEADOW),
                         ("full", RATIO_FULL)):
        w = build(ratio)
        s = w.S
        full = render(w)
        if scene == "full":                    # 全景只要一张
            full.save(str(out / "01_全景_1x.png"))
        for name, x, y, cw, ch, k in CROPS.get(scene, ()):
            crop = full.copy(QRect(x * s, y * s, cw * s, ch * s))
            _zoom(crop, k).save(str(out / f"{name}_{k}x.png"))
    species(out)
    clouds(out)
    print(f"拍完：{out}（{DAY} 11:00，进度 {RATIO_SKY:.0%} / {RATIO_MEADOW:.0%}）")


def clouds(out: Path) -> None:
    """把几档体型的云单独摆出来：花田里它们被花挡掉一半，看不出明暗层次。"""
    from app.render import sky as sky_mod

    w = build(0.0)
    s = w.S
    _, cloud, shade, _ = sky_mod.sky_at(11.0)
    specs = ((11, 6), (20, 6), (30, 9), (38, 9))
    gap, pad = 6, 4
    width = sum(cw + gap for cw, _ in specs) + pad
    height = max(ch for _, ch in specs) + pad * 2
    img = QImage(width * s, height * s, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor("#6ba4e0"))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
    x = pad
    for cw, ch in specs:
        qi = sky_mod._cloud_img(cw, ch, cloud.name(), shade.name(), 7).scaled(
            cw * s, ch * s, Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.FastTransformation)
        if s % 2 == 0:
            qi = sky_mod._round_corners(qi)
        p.drawImage(QPoint(x * s, (pad + 1) * s), qi)
        x += cw + gap
    p.end()
    _zoom(img, 6).save(str(out / "06_云谱_6x.png"))


def species(out: Path) -> None:
    """九个品种各画一朵，摆在平色背景上——花田里挤在一起，看不出单朵的色阶。"""
    from app.render import meadow as md

    w = build(0.0)
    s, pal = w.S, w.pal
    cols, rows = 3, 3
    cell_w, cell_h = 11, 14                   # 单位
    img = QImage(cols * cell_w * s, rows * cell_h * s,
                 QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(pal["grass"][2]))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    for i, key in enumerate(md._SPECIES_ORDER):
        gx, gy = i % cols, i // cols
        cx = (gx * cell_w + cell_w // 2) * s
        base = (gy * cell_h + cell_h - 3) * s
        p.fillRect(QRect(gx * cell_w * s, base, cell_w * s, 3 * s),
                   QColor(pal["grass"][0]).darker(112))     # 一条草皮当基线
        md._draw_flower(p, cx, base, s, key, 7, False, pal)
    p.end()
    _zoom(img, 6).save(str(out / "05_花谱_6x.png"))


def sheet(before: Path, after: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    names = [p.name for p in sorted(before.glob("*.png"))]
    for n in names:
        a, b = before / n, after / n
        if not b.exists():
            continue
        ia, ib = QImage(str(a)), QImage(str(b))
        pad, head = 16, 30
        w = ia.width() + ib.width() + pad * 3
        h = max(ia.height(), ib.height()) + pad * 2 + head
        img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(QColor("#20242c"))
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        f = QFont("Microsoft YaHei", 11)
        p.setFont(f)
        p.setPen(QColor("#e8e8e8"))
        p.drawText(QRect(pad, 4, ia.width(), head), Qt.AlignmentFlag.AlignLeft
                   | Qt.AlignmentFlag.AlignVCenter, "改动前")
        p.drawText(QRect(pad * 2 + ia.width(), 4, ib.width(), head),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   "改动后")
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.drawImage(QPoint(pad, head), ia)
        p.drawImage(QPoint(pad * 2 + ia.width(), head), ib)
        p.end()
        img.save(str(out / f"对比-{n}"))
    print(f"对比图：{out}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "--sheet":
        sheet(Path(args[1]), Path(args[2]), Path(args[3]))
    else:
        shoot(Path(args[0] if args else ROOT / "assets" / "art"))
