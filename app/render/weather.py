"""天气的画法：阴天压色、雨天压色 + 雨丝。

两条设计约束，都是从之前踩过的坑里来的：

1. **只做成片的重复，不做单个像素点。** 蝴蝶、蜜蜂、萤火虫都试过，在「1 单位 = 2px」
   这个尺寸上全是噪点。雨是竖线、而且成片，属于「重复成片」那一类，才读得出来。
2. **不加整体泛白 / 闪光。** 收工庆祝曾经整窗提亮一帧，被当成闪屏。天气也一样，
   只用低透明度的冷色压一层，让画面"暗下来、脏一点"，不制造明暗跳变。
"""
from __future__ import annotations

import math
import random

from PySide6.QtGui import QColor, QPainter

from .common import fill

# 压色：天比地压得重一点，雨天的天空本来就比草地更灰
_SKY_TINT = {
    "cloudy": QColor(108, 120, 132, 26),
    "rain": QColor(46, 62, 80, 52),
    "downpour": QColor(32, 44, 60, 76),
}
_GROUND_TINT = {
    "cloudy": QColor(96, 104, 112, 20),
    "rain": QColor(22, 32, 42, 72),
    "downpour": QColor(12, 18, 26, 98),
}

_HEAD = QColor(216, 234, 246, 205)      # 雨丝的下端（头），亮一点
_TAIL = QColor(176, 200, 218, 120)      # 上端（尾），淡一点

_DENSITY = 0.20         # 每一列有多少条雨丝（0.14 ≈ 每 7 列一条）
_SPEED = (9.0, 13.5)    # 单位/秒：约 1.6~2.3 秒落完整条（原 7~11，2026-12-18 提速一档）
_LEN = (2, 3, 3)        # 雨丝长度（单位）

# 大雨：雨丝长、速度快、密度高，而且是斜的（右上往左下，每落 2 单位左移 1 单位）。
# 小雨那套常量一个都不动——小雨是"下着"，大雨是"浇下来"，两者要一眼分得开。
_DP_HEAD = QColor(234, 246, 255, 225)     # #eaf6ff 的雨丝头（最下端）
_DP_TAIL = QColor(207, 224, 234, 150)     # #cfe0ea 的雨丝尾（上端，淡一点，拉出斜向的尾巴）
_DP_DENSITY = 0.28
# 大雨只用**一个**速度，而且这个数是挑过的：30 单位/秒 = 60 物理像素/秒，
# 在 60 / 30 / 15 帧下正好是每帧 1 / 2 / 4 个像素，整除、没有余数。
# 以前是 20~27 的随机区间，每帧要走 1.33~1.8 像素——像素不能落半格，
# 于是位移在 1px 和 2px 之间来回跳，30 帧下肉眼就是"抖"。
# 各滴的快慢差异改由长度和相位体现；大雨本来就该是同一片倾倒下来的水幕。
_DP_SPEED = 30.0
_DP_LEN = (3, 4, 4, 5)


def draw_tint(p: QPainter, ix: int, iy: int, iw: int,
              sky_h: int, ground_h: int, weather: str) -> None:
    """给天空和地面各压一层冷色。晴天什么都不画。"""
    sky = _SKY_TINT.get(weather)
    if sky is not None:
        fill(p, ix, iy, iw, sky_h, sky)
    ground = _GROUND_TINT.get(weather)
    if ground is not None:
        fill(p, ix, iy + sky_h, iw, ground_h, ground)


def draw_rain(p: QPainter, ix: int, iy: int, iw: int, ih: int, s: int,
              secs: float, seed_day: int) -> None:
    """雨丝：一格格往下落。

    位置全部由（日期 + 秒数）算出来，不存状态——刷新、重启、切档都还是同一场雨，
    只是往下走了几格。

    **小雨只往下落，不吹风。** 2.0 时给每滴加过一丝左移的风（每落 1 单位左移
    0.08），但纵向一帧才走半像素，横向却是攒够一格才跳 1 像素——整条雨丝每隔
    半秒横着挪一下，看着就是"左右抖"（2026-12-18 用户反馈）。去掉风以后横向
    不动，起点仍是浮点、不落在整列上，所以也不会排成梳子。
    """
    cols = max(1, iw // s)
    rows = max(1, ih // s)
    count = max(6, int(cols * _DENSITY))
    rng = random.Random((seed_day * 149 + 41) & 0x7FFFFFFF)

    span = rows + 5
    for _ in range(count):
        x = rng.uniform(0.0, cols)            # 浮点起点：不落在整列上
        speed = rng.uniform(*_SPEED)          # 单位/秒，每滴都不一样
        offset = rng.uniform(0.0, span)
        length = rng.choice(_LEN)
        fall = offset + secs * speed          # 已经落下多少单位
        y = fall % span - 5
        for k in range(length):
            yu = y + k
            if 0 <= yu < rows:
                col = _HEAD if k == length - 1 else _TAIL
                fill(p, ix + int(x * s), iy + int(yu * s), s, s, col)


_SNOW = "#eaf2fb"
_SNOW_HI = "#ffffff"


def draw_snow(p: QPainter, ix: int, iy: int, iw: int, ih: int, s: int,
              secs: float, seed_day: int, heavy: bool = False) -> None:
    """雪花：慢、飘、小。和雨正相反。

    雨是又直又快的线，雪是慢慢晃下来的点——所以这里不画线段，只落方格，
    横向叠一条正弦让它左右飘。位置同样只由（日期 + 秒数）算出来，不存状态。
    随机数一律在判边界**之前**取完，否则越界的雪花会打乱后面所有雪花的位置。
    """
    cols = max(1, iw // s)
    rows = max(1, ih // s)
    count = max(5, int(cols * (0.62 if heavy else 0.34)))
    rng = random.Random((seed_day * 211 + 67) & 0x7FFFFFFF)
    span = rows + 4
    for _ in range(count):
        x0 = rng.randrange(cols)
        speed = rng.uniform(2.4, 4.0) if heavy else rng.uniform(1.3, 2.2)
        offset = rng.uniform(0.0, span)
        swing = rng.uniform(0.7, 2.0)
        phase = rng.uniform(0.0, 6.283)
        bright = rng.random() < 0.30
        # 和落叶同理：位置按**屏幕像素**取整。按"单位"取整的话，
        # 慢雪要三十多帧才挪一格，看着像钉在屏幕上。
        fy = (offset + secs * speed) % span - 4
        fx = (x0 + math.sin(secs * 0.8 + phase) * swing) % cols
        py = iy + int(round(fy * s))
        px = ix + int(round(fx * s))
        if not iy <= py < iy + ih - s:
            continue
        fill(p, px, py, s, s, _SNOW_HI if bright else _SNOW)


# 秋叶的四种颜色：枫红、银杏黄、枯褐、浅金。放在一起才像落叶堆，
# 只用一种会像下"橙色雨"。
_LEAF_COLORS = ("#c4692c", "#d39a3e", "#a2532a", "#d9ae55")

# 叶子点阵：4×4 一格一像素，`a` 叶片、`b` 叶脉（压暗一档）、`.` 透明。
# 早先是"三格横条 / 两格竖条"的纯色块，远看和雨丝的区别只剩颜色；
# 有了斜边和叶脉，才读得出是"一片东西在翻着往下飘"。
_LEAF_TEX = (
    ("aa..", "aaba", ".aba", "..a."),
    ("..aa", "abaa", "aba.", ".a.."),
)


def draw_leaves(p: QPainter, ix: int, iy: int, iw: int, ih: int, s: int,
                secs: float, seed_day: int, count: int | None = None) -> None:
    """秋天的落叶：比雪还慢，而且不打旋不行——直着掉就成雪了。

    每片是 4×4 的斜角叶子，翻面时换成镜像那一版，读起来像叶子翻了个面。
    位置只由（日期 + 秒数）算出来，不存状态——重启、切档都是同一场落叶。
    """
    n = count if count is not None else max(6, int(max(1, iw // s) * 0.10))
    rng = random.Random((seed_day * 373 + 29) & 0x7FFFFFFF)
    span = ih // s + 4
    for _ in range(n):
        x0 = rng.randrange(max(1, iw // s))
        # 速度差拉大：快的急着落地，慢的几乎悬着。混在一起，任何时刻都有人"正在动"，
        # 眼睛就不会盯住某一片看它卡。
        speed = rng.uniform(1.5, 5.5)
        offset = rng.uniform(0.0, span)
        swing = rng.uniform(1.4, 3.4)
        phase = rng.uniform(0.0, 6.283)
        color = QColor(_LEAF_COLORS[rng.randrange(len(_LEAF_COLORS))])
        flip = math.sin(secs * 2.2 + phase) > 0
        # 位置按**屏幕像素**取整，不按"单位"取整。
        # 一个单位是 s 个屏幕像素，按单位取整等于把精度砍掉 s 倍——
        # 慢速叶子就会连着十几帧停在同一个格子上。MC 的雪花能丝滑，
        # 靠的正是坐标连续、由光栅器落到半像素上，而不是"像素风所以该卡"。
        fy = (offset + secs * speed) % span - 4
        px = int(round((x0 + math.sin(secs * 1.3 + phase) * swing) * s))
        py = iy + int(round(fy * s))
        if not iy <= py < iy + ih - s:
            continue
        bx = ix + px
        if not ix <= bx <= ix + iw - 4 * s:      # 飘出画面的就不画，别在空中突然消失
            continue
        tex = _LEAF_TEX[0 if flip else 1]
        vein = color.darker(132)
        for ry, row in enumerate(tex):
            for rx, ch in enumerate(row):
                if ch == ".":
                    continue
                fill(p, bx + rx * s, py + ry * s, s, s,
                     vein if ch == "b" else color)


def draw_downpour(p: QPainter, ix: int, iy: int, iw: int, ih: int, s: int,
                  secs: float, seed_day: int, fps: float = 60.0) -> None:
    """大雨：斜雨丝，右上往左下浇下来。

    和小雨的区别全在形状上，不在"更多的小雨"上：
    * 长：一根 3~5 单元，比小雨（2~3）成段，但不再是拖到天际的长线；
    * 斜：每下落 2 单元左移 1 单元，方向一致，整片看上去是同一个风向；
    * 快：30 单元/秒，比小雨快一倍多，砸下来的分量靠速度给。

    **斜的不只是形状，是运动**：整条丝一边落一边往左挪，速度与倾角同源
    （每落 2 格左移 1 格），横向不取模，越界就不画。

    **按帧量化**：位置不是"时间 × 速度再取整"，而是"帧号 × 每帧整数像素"。
    前者在 30 帧下会让每帧位移在 1px / 2px 之间跳（看着抖），后者每帧位移恒定。
    横向前进量也从累计下落像素里推（//2），保证同一帧里 x 不会半像素抖动。
    位置仍然只由（日期 + 秒数）算出，不存状态。
    """
    cols = max(1, iw // s)
    rows = max(1, ih // s)
    count = max(8, int(cols * _DP_DENSITY))
    rng = random.Random((seed_day * 233 + 97) & 0x7FFFFFFF)
    span_px = (rows + 8) * s
    step = max(1, int(round(_DP_SPEED * s / max(1.0, fps))))   # 每帧走几个物理像素
    frame = int(secs * fps)

    for _ in range(count):
        cx = rng.uniform(0.0, cols)
        offset = rng.uniform(0.0, span_px)
        length = rng.choice(_DP_LEN)
        fall = int(offset) + frame * step
        y0 = fall % span_px - 6 * s             # 雨丝的头（最下端），物理像素
        x0 = (int(cx * s) - fall // 2) % (cols * s)   # 落 2px 左移 1px；到头从右边绕回
        for k in range(length):
            yu = y0 - k * s                     # 屏幕 y 向下增大，减才是往上
            if not (0 <= yu < rows * s):
                continue
            # 横向**不取模**：取模会让一条雨丝在边界处被切成两段，
            # 左半截凭空冒出来。越界就不画，让它自然划出画面。
            xu = x0 + k * (s // 2)               # 往上同时往右，才读成"斜"
            if not (0 <= xu < cols * s):
                continue
            fill(p, ix + xu, iy + yu, s, s,
                 _DP_HEAD if k == 0 else _DP_TAIL)
