"""草地：花海、草皮卷、道具，以及整条天空进度条的组装

从 app/theme.py 拆出（2026-11-20）。函数体逐字未改，只是挪了位置。
"""
from __future__ import annotations

import math
import os
import random

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter


from .palette import _curve_at  # noqa: E402
from .common import _grass_tones, fill, texture  # noqa: E402
from .sky import _draw_flock, _draw_sky  # noqa: E402
from .weather import (draw_downpour, draw_leaves, draw_rain,  # noqa: E402
                      draw_snow, draw_tint)
from ..weather import BLIZZARD, CLEAR, CLOUDY, DOWNPOUR, PRECIP, RAIN, SNOWY

# 花型只有一个来源：_MC_TEX 这张点阵表，见下方。
# 早先还有一套"手绘 5×4 点阵"，只在奇数倍率时当退路；2026-11-26 取消退路后
# 那套数据（以及 _draw_head / _colors_for）就是死代码，一并删掉。

_SPECIES_ORDER = ("poppy", "dandelion", "oxeye", "cornflower", "allium", "tulip",
                  "bluet", "sunflower", "orchid")

_PETAL_COLORS = ("#c4433c", "#e5c63c", "#eef0e4", "#5a7fd0", "#a978c2", "#d9782f",
                 "#8fb6ee", "#f0b429", "#cf6fae")

_day_picks_cache: dict[tuple[int, str], tuple[int, ...]] = {}

# 每季能开哪几种花。不是换花色，是换品种——秋天草地上不该有红罂粟和白雏菊，
# 那两样是春天的记号；冬天只剩耐寒的三种，比别的季节稀一档。
# 三季共用一个池之后，"换季"只由天色和天气体现，不再换品种——换品种换得太勤，
# 一个季节里反倒认不出这季是什么样。蓝亚麻不在这里：它只在贴地花毯里当碎花。
_COMMON_POOL = ("poppy", "oxeye", "tulip", "allium", "dandelion", "orchid",
                "cornflower", "sunflower")

_SEASON_POOL: dict[str, tuple[str, ...]] = {
    "spring": _COMMON_POOL,
    "summer": _COMMON_POOL,
    "autumn": _COMMON_POOL,
    # 耐寒的三种：白的、紫的、蓝的，全是冷调，灰天底下也立得住。
    # 2026-12-11 加了矢车菊：原来只有白紫两种，用户报"冬天花朵太少、颜色也少"——
    # 两种花撑一整条带子，怎么调权重都像"只种了一种"。
    "winter": ("oxeye", "allium", "cornflower"),
}

# 花带的密度系数：槽宽除以它。冬天 0.85 就是"槽放宽一点点"，比别的季节稀一档，
# 但不至于空。原来 0.65（槽宽 9~12）在实机上是"隔一大截才有一朵"，绿地看着发慌。
_SEASON_DENSITY: dict[str, float] = {"autumn": 1.0, "winter": 0.85}

# 冬天白雏菊仍是主调（雪地里的一朵白），蓝和紫做副色。
# 不写死顺序，只给概率：池子不足五种时按这个倍数**循环填满五个权重位**。
# 矢车菊给到 3.0 是因为它在 _HEAVY 里只有 0.4（花冠碎，画多了像噪点），
# 不先抬一手，它实际只占一成出头，等于没加。
_SEASON_PICK_MUL: dict[str, dict[str, float]] = {
    "winter": {"oxeye": 2.2, "cornflower": 3.0, "allium": 1.0},
}

# 花的色系：同色系在一条带里只给一个高位权重。
# 2026-11-27 用户反馈"今天的黄花有点多"——那天抽到向日葵 + 蒲公英，两个正好是
# 最高的两个权重位，2.4 + 3 占了六成，整条带子黄成一片。抽到什么花是随机的，
# 但"一天里主色和副色落在同一个颜色上"这件事应该被挡住。
_FAMILY: dict[str, str] = {
    "poppy": "red", "tulip": "orange",
    "sunflower": "yellow", "dandelion": "yellow",
    "oxeye": "white", "allium": "purple",
    "cornflower": "blue", "orchid": "blue", "bluet": "blue",
}


def _spread_by_color(picks: tuple[int, ...]) -> tuple[int, ...]:
    """把抽到的五种花按色系错开顺序：权重是从高到低发的，所以顺序就是主次。

    每一轮优先挑"还没出现过的色系"，直到色系凑齐，剩下的按原顺序接在后面。
    这样最坏的情况也只是一种颜色的花占两个权重位，且其中一个是末尾。
    """
    rest = list(picks)
    out: list[int] = []
    used: set[str] = set()
    while rest:
        idx = next((i for i in rest if _FAMILY.get(_SPECIES_ORDER[i]) not in used), rest[0])
        rest.remove(idx)
        out.append(idx)
        used.add(_FAMILY.get(_SPECIES_ORDER[idx], ""))
    return tuple(out)


def _day_picks(seed_day: int, season: str | None = None) -> tuple[int, ...]:
    """每天固定五种花：主色 / 副色 / 点缀 / 两种稀少。

    只有三种时，天天看都是那三色，跟 MC 的花田比太单调；但七种平均撒下去又会
    变成"彩纸"。折中是**五种、权重偏陡**（3 : 2.6 : 2.1 : 1.6 : 1.2）——主色仍占
    大头，稀有的那两种一天只露几朵，负责"今天好像不一样"。

    2026-12-11 从 (4 : 3 : 2 : 1.5 : 1) 拉平一档：原来主色占 35%，配上"独立抽样"
    就在一条带子里反复出现同一个品种，看着像只种了一种花。拉平到 29% 还不够，
    真正的解在 `pick()` 里的相邻避让。

    候选池按季节收窄：三季共用一个池，冬天只剩三种耐寒的。所以"换季"换的不只是
    颜色，还包括**这一季能开什么花**。冬天池子只有三种，凑不满五个权重位，
    就循环填——三种花摊到五个位次上，仍是"一主两辅"。
    """
    key = (seed_day, season or "")
    hit = _day_picks_cache.get(key)
    if hit is None:
        r = random.Random(seed_day * 977 + 3)
        pool = [i for i, name in enumerate(_SPECIES_ORDER)
                if not season or name in _SEASON_POOL.get(season, _SPECIES_ORDER)]
        if len(pool) >= 5:
            hit = _spread_by_color(tuple(r.sample(pool, 5)))
        else:
            # 池子不足五种（冬天）：按倍数从高到低**循环填满**五个权重位，
            # 不随机抽——随机抽的方差会让某一天的点缀花拿到最高的那个权重，
            # 整条花带就翻成紫色了。
            mul = _SEASON_PICK_MUL.get(season or "", {})
            order = sorted(pool, key=lambda i: -mul.get(_SPECIES_ORDER[i], 1.0))
            hit = tuple(order[i % len(order)] for i in range(5))
        if len(_day_picks_cache) > 64:
            _day_picks_cache.clear()
        _day_picks_cache[key] = hit
    return hit


def _shade(col: QColor, f: float) -> QColor:
    """按明度倍数压暗/提亮，用于让花色跟着天色走。"""
    if abs(f - 1.0) < 0.01:
        return col
    h, s, v, a = col.getHsvF()
    return QColor.fromHsvF(h if h >= 0 else 0.0, s, max(0.0, min(1.0, v * f)), a)


# 九种花的点阵：一个字符 = 一格，pal 是该格的颜色，"." 是透明。
# 绘制时一格 = 一个单位（s 物理像素），整数倍放大，形状不走样。
# **不要"改良"这里的形状**——此前凭印象手画的那几版，进窗口全没有 MC 的既视感；
# 这九张是逐格定稿的，每一格的位置和颜色都试过，随手改一笔就走味。
# 这张表与绘制逻辑解耦：要换一套花型，只改这个 dict，其余代码不用动。
_MC_TEX: dict[str, dict] = {
    "poppy": {
        "pal": {"a": "#ed302c", "b": "#204626", "c": "#bf2529", "d": "#265a25", "e": "#9b221a", "f": "#4a8f28", "g": "#742303", "h": "#2b702a"},
        "rows": (
            "...ae..",
            ".aceac.",
            "acgcae.",
            "aaaae..",
            ".cbd...",
            "...f...",
            "...f...",
            "...f...",
        ),
    },
    "dandelion": {
        "pal": {"a": "#ffec4f", "b": "#177c04", "c": "#4a8f28", "d": "#fed639", "e": "#55ab2d", "f": "#f19d25", "g": "#bd6a22"},
        "rows": (
            "..aa..",
            ".adfa.",
            "afagda",
            ".agda.",
            "..bb..",
            "bcec..",
            ".beccb",
        ),
    },
    "oxeye": {
        "pal": {"a": "#f7f7f7", "b": "#d6e8e8", "c": "#177c04", "d": "#9bbdbd", "e": "#fed639", "f": "#55ab2d", "g": "#f5ba27", "h": "#529a2e", "i": "#ffec4f", "j": "#f19d25"},
        # 花冠从 7 行收到 5 行（2026-11-26 用户"这朵花也有点大"）：只砍掉最上和最下
        # 那两条缺口行，形状一个像素没重画，八角的缺口还在左右两侧，仍是一眼的白雏菊。
        # 整朵 10 格高 → 7 格，着色格从 43 降到 34，和蒲公英（27）一个量级。
        "rows": (
            ".bbaab.",
            "bageebd",
            "aaeigaa",
            "dbgejab",
            ".baabb.",
            "...hc..",
            "...f...",
        ),
    },
    "cornflower": {
        "pal": {"a": "#578c4d", "b": "#466aeb", "c": "#728ff1", "d": "#2e6924", "e": "#5b9c51", "f": "#6281e8", "g": "#2a4cc7", "h": "#3f7935", "i": "#432e99", "j": "#8e6cc3"},
        "rows": (
            ".c.cbf.",
            "bccbfbb",
            ".fggibg",
            "...dj..",
            "...aa..",
            "....d..",
            "a...a..",
            ".a..e..",
        ),
    },
    # 绒球葱：一整颗绒球，削角之后自然收成圆的。宽度从 7 收到 6（裁掉最外右列），
    # 它原来和向日葵一样是"整条花带里最亮的一颗"，收一格才不抢眼。
    "allium": {
        "pal": {"a": "#d2a6f6", "b": "#b878ed", "c": "#a65ee1", "d": "#7b4ea0", "e": "#e8cffe", "f": "#4a8f28", "g": "#529a2e", "h": "#55ab2d", "i": "#177c04"},
        "rows": (
            "..abc.",
            ".aeabd",
            "aeaeca",
            "bababc",
            ".cabcb",
            "..dfb.",
            "...f..",
            "...g..",
            "...h..",
        ),
    },
    "tulip": {
        "pal": {"a": "#177c04", "b": "#55ab2d", "c": "#4a8f28", "d": "#f19d25", "e": "#bd6a22", "f": "#529a2e", "g": "#d37d32"},
        "rows": (
            ".d.d.",
            ".ddg.",
            ".ege.",
            "..e..",
            "..a.c",
            "c.afa",
            "b.cba",
        ),
    },
    "bluet": {
        "pal": {"a": "#55ab2d", "b": "#f7f7f7", "c": "#d6e8e8", "d": "#ffec4f", "e": "#529a2e", "f": "#4a8f28"},
        "rows": (
            "....c....",
            "..dbdc...",
            "..cea.bd.",
            "db.cbbac.",
            "ba.fcde..",
            ".fae.e.bd",
            "..bdea.ac",
            "..bcaaa..",
        ),
    },
    # 向日葵：这张点阵只有花头，宽度一路收到 6 格——
    # 它整块实心亮黄，在 5~7 格的花里最扎眼（见下面 6×6 那条注释）。
    "sunflower": {
        "pal": {"a": "#fed639", "b": "#ffec4f", "c": "#f5ba27", "d": "#f19d25", "e": "#d37d32", "f": "#bd6a22"},
        # 6×6（2026-11-26）：原来是 7×7、实心 44 格，是九种里最重的一朵，
        # 摆在花带里比谁都显眼。收成 6×6、24 黄 + 4 深蕊，重量和罂粟（24 格）持平。
        "rows": (
            ".baab.",
            "baaaab",
            "aaffaa",
            "aaffaa",
            "baaaab",
            ".baab.",
        ),
    },
    "orchid": {
        "pal": {"a": "#27a9f4", "b": "#1c92d6", "c": "#2abffd", "d": "#4a8f28", "e": "#55ab2d", "f": "#177c04", "g": "#2fcefd"},
        "rows": (
            "....gc.......",
            "...acab....a.",
            "...abda...acc",
            "....be....db.",
            "......d..e...",
            ".ab...b.e....",
            "acad.baca....",
            ".b..e.cg.....",
            "....deb......",
        ),
    },
}

# 补两项绘制时要用的元数据：宽高、花冠的左右中心（补茎时对齐全朵），茎色。
for _k, _t in _MC_TEX.items():
    _r = _t["rows"]
    _t["w"], _t["h"] = max(len(x) for x in _r), len(_r)
    _top = [i for row in _r[:max(2, _t["h"] // 2)] for i, ch in enumerate(row) if ch != "."]
    _all = [i for row in _r for i, ch in enumerate(row) if ch != "."]
    _t["ax"] = (min(_top or _all) + max(_top or _all) + 1) / 2
    _c: dict[str, int] = {}
    for _row in _r[-3:]:
        for _ch in _row:
            if _ch != ".":
                _c[_ch] = _c.get(_ch, 0) + 1
    _t["stem"] = _t["pal"][max(_c, key=_c.get)]


# 键里带"是否冬天"：只按品种缓存的话，先渲染冬天再切回夏天，会拿到冬色。
_TEX_PAL: dict[tuple[str, bool], dict] = {}

# 向日葵这张点阵里只有花头、没有茎，落到窗口里得自己补一根。
_TEX_STEMLESS = frozenset({"sunflower"})

# 补茎的那几种，整张图都是花瓣，上面"取底部三行最常见的颜色当茎色"会取到黄色，
# 所以显式换成深绿——和叶子同一档。
# 兰花同理：底部三行全是蓝花，不换的话它拖着一根蓝茎（蓝花本来就没对比度，
# 再配蓝茎就彻底糊进天色里了）。
_TEX_STEM_FIX = {"sunflower": "#177c04", "orchid": "#4a8f28"}
for _k, _v in _TEX_STEM_FIX.items():
    _MC_TEX[_k]["stem"] = _v


def _tex_colors(key: str, pal: dict) -> dict:
    """点阵的配色表，按季节缓存一份。

    点阵本身是大块纯色（#ed302c、#ffec4f），摆进这扇粉彩窗里
    会像贴纸——花和草地是两套光源。所以统一压一点饱和（0.94；压太多整片花带
    会发灰、跟草地糊在一起），冬天再压到 0.7 并降亮度。
    """
    winter = (pal.get("_season") or "") == "winter"
    hit = _TEX_PAL.get((key, winter))
    if hit is not None:
        return hit
    hit = {}
    for k, v in _MC_TEX[key]["pal"].items():
        q = QColor(v)
        hue, sat, val, _a = q.getHsvF()
        if winter:
            hit[k] = QColor.fromHsvF(hue if hue >= 0 else 0.0,
                                     min(1.0, sat * 0.70), val * 0.97).name()
        else:
            hit[k] = QColor.fromHsvF(hue if hue >= 0 else 0.0,
                                     min(1.0, sat * 0.94), val).name()
    _TEX_PAL[(key, winter)] = hit
    return hit


def _draw_flower(p: QPainter, cx: int, gy: int, s: int, key: str, height_u: int,
                 paused: bool, pal: dict, dim: float = 1.0) -> None:
    """一枝花：茎 + 花冠，**点阵一格 = 一个单位**（s 物理像素）。

    点阵自带茎和叶，所以这里不再自画茎——两套叠着会变成"一根茎上又挂一根"。
    要错落就在点阵底下接一段同色直茎，接多长由 height_u 决定。

    唯一的例外是向日葵：它的点阵里只有花头、没有茎，落进窗口就是
    "一颗悬在空中的盘"。所以给它补一段 4~5 格的真茎（长度由调用方算进 height_u），
    再加左右各一片斜叶——只有茎没有叶，读起来是一根竖线，不像向日葵。
    """
    t = _MC_TEX[key]
    cols = _tex_colors(key, pal)
    stem = _shade(QColor(t["stem"]), dim)
    h = max(0, height_u) * s

    if paused:                       # 午休：一根茎顶着一个花苞
        fill(p, cx, gy - h - s, s, h + s, stem)
        fill(p, cx - s // 2, gy - h - 3 * s, s, 2 * s,
             _shade(QColor(cols["a"]), dim))
        return

    if h > 0:
        fill(p, cx - s // 2, gy - h, s, h, stem)
        if key in _TEX_STEMLESS:
            # 两片斜叶：3 格 45° 台阶，叶尖提亮一格。斜着的短叶片比横条自然
            # （看蒲公英那张点阵），画成横条会像挂在茎上的绿胶带。
            lo = _shade(QColor("#177c04"), dim)
            hi = _shade(QColor("#4a8f28"), dim)
            for sign, frac in ((-1, 2), (1, 3)):      # 左叶偏低、右叶偏高
                yy = gy - (h * frac) // 5
                x0 = cx - s // 2 + (sign * s)
                for step in range(3):
                    fill(p, x0 + sign * step * s, yy - step * s, s, s,
                         hi if step == 2 else lo)

    top = gy - h - (t["h"] - 1) * s
    left = cx - int(round(t["ax"] * s))
    for ry, row in enumerate(t["rows"]):
        yy = top + ry * s
        for rx, ch in enumerate(row):
            if ch == ".":
                continue
            fill(p, left + rx * s, yy, s, s, _shade(QColor(cols[ch]), dim))


def _draw_tuft(p: QPainter, cx: int, gy: int, s: int, pal: dict, rng: random.Random) -> None:
    """纯草叶：填在高枝之间，给花丛补体积。"""
    tones = [QColor(v) for v in pal["grass"]]
    blades = rng.randint(2, 4)
    for i in range(blades):
        bh = rng.randint(2, 6) * s
        bx = cx + (i - blades // 2) * s
        col = tones[rng.randrange(len(tones))].darker(105)
        fill(p, bx, gy - bh, s, bh, col)
        # 草尖收成 1px：方头读起来像栅栏，收尖之后才有"草"的毛边。
        # 只在偶数倍率下做——奇数时 1px 落不到整数格，会错位。
        if s % 2 == 0:
            fill(p, bx + (s - 1) // 2, gy - bh - s // 2, 1, s // 2, col)


# 贴地小花的几种像素花冠（a=花瓣，b=暗部，'.'=透明）


_BLOSSOM_HEADS = (
    ("aa", "aa"),
    (".a.", "aaa"),
    ("aa", "ab"),
    ("a.a", ".a."),
    (".a", "aa", "a."),
    ("a",),
    ("aa",),
)


def _draw_blossom(p: QPainter, x: int, gy: int, s: int, rng: random.Random,
                  pal: dict, seed_day: int, dim: float = 1.0) -> None:
    """贴地小花：低矮花冠压在草皮上，成丛连片才有花海感。"""
    base = QColor(_PETAL_COLORS[rng.choices(_day_picks(seed_day),
                                            weights=(7, 5, 2, 1, 0.6))[0]])
    k = rng.randint(-8, 8)
    col = base.lighter(100 + k) if k >= 0 else base.darker(100 - k)
    col = _shade(col, dim)
    stem = QColor(pal["grass"][2]).darker(126)
    head = _BLOSSOM_HEADS[rng.randrange(len(_BLOSSOM_HEADS))]
    hw, hh = len(head[0]), len(head)
    sh = rng.choice((0, 0, 0, 1, 1, 2))
    if sh:
        fill(p, x, gy - sh * s, s, sh * s, stem)
    dm = QColor(col).darker(118)
    left = x - ((hw - 1) // 2) * s
    top = gy - (sh + hh) * s
    for ry, row in enumerate(head):
        for rx, ch in enumerate(row):
            if ch == ".":
                continue
            fill(p, left + rx * s, top + ry * s, s, s, col if ch == "a" else dm)


def _draw_flower_field(p: QPainter, ix: int, gy: int, cols: int, s: int, pal: dict,
                       seed_day: int, paused: bool, sky_u: int, dim: float = 1.0,
                       press: int = 0, press_x: int | None = None) -> None:
    """已开垦的草地：一条**槽位花带** + 一层贴地碎花。

    花带按槽位铺：整条横向切成 6~8 单位宽的槽，**每槽必出一朵**，槽宽按当天密度
    放宽，槽内左右抖 ±1 单位。

    早先是三层各自随机撒点（`while x < cols: if rng.random() < 率: 种一朵; x += 3~6`），
    两个毛病都出在概率上：
      * 连掷不中就是一片空地——"大片草地像荒地"就是这么来的；
      * 三层之间互不知情，同一段横向位置会被三层各放一朵，花叠在一起。
    槽位把"铺满"和"不重叠"一次做掉：槽横向独占、一槽只放一朵，层级也在槽里随机
    指给某一层（高枝 25% / 主层 45% / 贴地 30%），不再靠调出现率去凑密度。
    """
    if cols <= 1:
        return
    rng = random.Random(seed_day * 131 + 5)
    # 花带单独一条随机流。共用上面那个 rng 的话，草叶那圈循环的**次数**依赖 cols
    # （进度每涨一列就多跑一轮），会把随机数提前吃掉几颗 —— 于是同一天里进度一动，
    # 整条花带就换个排法，过一会儿又换回来。分开之后，进度只会在右边接着长。
    rng_flower = random.Random(seed_day * 137 + 11)
    # 贴地花毯再单独一条：它排在花带后面，而花带的循环**次数**依赖 cols，
    # 多跑一轮就多消耗几颗随机数，花毯会跟着整片错位。
    rng_carpet = random.Random(seed_day * 139 + 17)
    top_u = max(4, sky_u - 1)          # 花冠顶端最高到哪儿（单位，从草地线数起）

    # 当天开哪五种花（权重 4 : 3 : 2 : 1.5 : 1），和贴地花毯同一套配色。
    # 九种颜色全上，画面是"彩纸"；五种成片，才是"一片花田"。
    picked = _day_picks(seed_day, pal.get("_season"))

    # 三种花要降权，不动大小：
    #   * 蓝花（兰花 #27a9f4 / 矢车菊 #466aeb / 蓝亚麻 #d6e8e8）贴在花带的天空底色
    #     #548ccc 上几乎没有对比度，糊成一块色斑；而且**有两种蓝花同时在池子里**，
    #     都按 0.55 走的话蓝花仍占四分之一，所以压到 0.4；
    #   * 兰花那张点阵 13 格宽，一个占两朵的位置，权重再单独压低一档——
    #     不然它抽到当天的主色位，整条花带就被几丛蓝草占满；
    #   * 向日葵、绒球葱块头大、颜色又亮，几朵就把整条花带压住。
    _HEAVY = {"sunflower": 0.6, "allium": 0.6,
              "orchid": 0.28, "cornflower": 0.4, "bluet": 0.4}

    def pick(weights=(3, 2.6, 2.1, 1.6, 1.2), nk: str | None = None,
             nf: str | None = None) -> str:
        """抽一朵花。nk/nf 是紧挨着的上一朵（品种 / 色系），用来压重复。

        没有这两个参数时是**独立抽样**，于是"同一品种连着开两三朵"和"同色连成一条"
        都只是概率问题：主色占 35%，相邻同品种的概率就有 12%，一条 40 朵的带子里
        必然出现好几对。2026-12-11 用户报的就是这个——那天一堆紫绒球葱配白雏菊。

        惩罚而非禁止：×0.22 / ×0.5。硬禁在冬天行不通——冬天池子只有白紫两种，
        禁掉就变成死板的 ABAB；打折能让它们大部分错开，偶尔连一朵也不突兀。
        """
        # 蓝亚麻的正片只有 9×8 却极碎，做花冠像噪点，只让它留在下面的贴地花毯里
        pairs = []
        for w, p in zip(weights, picked):
            k = _SPECIES_ORDER[p]
            if k == "bluet":
                continue
            ww = w * _HEAVY.get(k, 1.0)
            if nk and k == nk:
                ww *= 0.22                # 紧挨着再来一朵一样的
            elif nf and _FAMILY.get(k) == nf:
                ww *= 0.5                 # 同色系挨着：颜色要错开
            pairs.append((ww, k))
        if not pairs:
            pairs = [(1.0, _SPECIES_ORDER[picked[0]])]
        return rng_flower.choices([k for _, k in pairs], weights=[w for w, _ in pairs])[0]

    def hw_of(key: str) -> int:
        """一朵花横着占多少单位。1 点阵格 = 1 单位，**永不缩放**。"""
        return _MC_TEX[key]["w"]

    def tall_of(key: str) -> int:
        """整朵点阵竖着占多少单位，用来判断会不会顶出边框。"""
        return _MC_TEX[key]["h"]

    # 1) 草叶垫底：矮草铺一层，花才有落脚的东西，草地也不至于露出大片纯绿
    x = 0
    while x < cols - 1:
        if rng.random() < 0.55:
            _draw_tuft(p, ix + x * s, gy, s, pal, rng)
        x += rng.randint(2, 4)

    # 2) 槽位花带。"在点阵底下再接几格茎"的区间——同一条带里高度全一样会连成
    #    一条彩色横线，所以每个槽自己抽一个。
    #    再高的那一版（花冠顶到 13）试过：比 6 单位高的草地带高出一倍，像一排小树。
    layers = ((4, 7), (1, 3), (0, 1))          # 高枝 / 主层 / 贴地
    dens = _SEASON_DENSITY.get(pal.get("_season") or "", 1.0)
    slot_lo = max(4, int(round(6 / dens)))     # 冬天槽宽放宽，花稀但不断档
    slot_hi = max(slot_lo + 1, int(round(8 / dens)))
    limit = cols - 2

    x = 0.0
    prev_right = 0.0                   # 上一朵的右边缘（单位），用浮点算才不会差半格
    prev_key: str | None = None        # 上一朵的品种 / 色系，给 pick() 压重复用
    prev_fam: str | None = None
    while x < limit:
        slot = rng_flower.randint(slot_lo, slot_hi)
        key = pick(nk=prev_key, nf=prev_fam)
        prev_key, prev_fam = key, _FAMILY.get(key)
        hw = hw_of(key)
        ax = _MC_TEX[key]["ax"]        # 点阵的绘制锚点离花冠左缘多远
        # 槽宽不够就按花自己的宽度撑开：13 宽的兰花塞进 6 单位的槽必然压到邻居。
        # 花冠左缘 = cu - ax，右缘 = cu - ax + hw，占位一律按**实际边缘**算。
        cu = x + max(slot, hw) / 2 + (ax - hw / 2) + rng_flower.randint(-1, 1)
        if cu - ax < prev_right:                       # 被上一朵挡住就顺延到它右边
            cu = prev_right + ax
        if cu - ax < 0:
            cu = ax
        if cu - ax + hw > limit:                       # 右端放不下，收尾
            break
        cx = ix + int(round(cu * s))
        prev_right = cu - ax + hw

        lo, hi = layers[rng_flower.choices((0, 1, 2), weights=(25, 45, 30))[0]]
        h_eff = rng_flower.randint(lo, hi)
        room = max(0, top_u - tall_of(key) - 1)        # 这朵花头上还能再顶几格
        if h_eff > room:
            h_eff = 0                                  # 顶到天了就贴地开，不越框
        if key == "sunflower":
            # 向日葵的茎得靠自己补 4~5 格，但也别补到出框（小档天空只有 7 格）
            h_eff = max(h_eff, min(rng_flower.randint(4, 5), room))

        # 点下去是一次冲击：中间的花被顶开、四周向外倒。
        # 不做成"整片压矮"——那样像地震；花海该像水面，中心一圈空出来，
        # 外圈往两边挤，才读得出"被一股力推开了"。
        #
        # **被顶开的槽不能 continue 跳过**：下面还要取 4~5 次随机数（伴花那几颗），
        # 少取一次，后面每个槽的花种都会跟着错位——表现就是点一下草地，
        # 整条花带闪成另一套花，等冲击散开又变回来（2026-12-01 用户报的）。
        # 所以照常把随机数取完，只是不画。
        pushed = False
        if press and press_x is not None:
            dd = cx - press_x
            ad = abs(dd)
            if ad <= 5 * s * press:
                pushed = True                          # 冲击中心：这一槽直接被顶开
            elif ad <= 14 * s:
                k = (14 * s - ad) / (9 * s)
                cx += int(round(press * 5 * s * k)) * (1 if dd > 0 else -1)
                h_eff = max(0, h_eff - int(round(2 * press)))

        if not pushed:
            _draw_flower(p, cx, gy, s, key, h_eff, paused, pal, dim)
        main_h = h_eff

        # 成簇：主花旁边再塞一朵半挡住它的（花海是"挤"出来的，不是一排站岗的）。
        # 跟着一起画的伴花不参与 prev_right 占位——它就是来压在前一朵身上的。
        for _ in range(rng_flower.choice((0, 0, 1, 1))):   # 约一半的主花带一个伴
            bkey = pick(nk=prev_key, nf=prev_fam)          # 伴花贴在主花身上，更该错开
            bhw = hw_of(bkey)
            bax = _MC_TEX[bkey]["ax"]
            bnear = cu + rng_flower.choice((-3.0, -2.0, 2.0, 3.0))
            bl = bnear - bax
            if bl < 0 or bl + bhw > limit:
                continue
            broom = max(0, top_u - tall_of(bkey) - 1)
            bh = max(0, min(broom, main_h + rng_flower.randint(-3, 2)))
            if pushed:                 # 主花被顶开了，伴花也不画（随机数已取完）
                continue
            _draw_flower(p, ix + int(round(bnear * s)), gy, s, bkey, bh,
                         paused, pal, dim)
        x = max(x + slot, prev_right)

    # 3) 贴地花毯：最底一条线上的小碎花，负责"花海"的颗粒感
    if paused:
        return
    x = 0
    while x < cols - 2:
        if rng_carpet.random() < 0.55 * dens:
            for k in range(rng_carpet.randint(2, 3)):
                bx = x + k * 2
                # 这里**不能**判 bx 越界就跳过：_draw_blossom 内部要取 4 次随机数，
                # 少调一次后面整条花毯就全部错位——表现就是"进度动一动，碎花换一片"。
                # 越界的那格画到缓存图外面，自然被裁掉。
                _draw_blossom(p, ix + bx * s, gy, s, rng_carpet, pal, seed_day, dim)
            x += rng_carpet.randint(3, 6)
        else:
            x += rng_carpet.randint(2, 4)


_SOD_ROLL_TURN_PER_UNIT = 0.25   # 滚过 1 单位转多少圈（略作夸张，否则一天也转不了几圈）


def _roll_radius(grass_u: int, ratio: float = 0.5) -> int:
    """卷的半径（单位）：跟真的一卷草皮一样，是越铺越少的。

    起手是完整的一卷（3，7×7），铺开一段就瘦成薄薄一卷（2，5×5）——一卷草皮
    摊开多少就少多少，从大变小才是现实里的样子。上限压到 3（原来是 4），因为
    再大一档就成了"草地上一颗绿球"，反而看不出是卷。
    """
    cap = 3 if grass_u >= 3 else 2
    r = 3 if ratio < 0.35 else 2
    return min(r, cap)


def _roll_cells(r: int) -> set[tuple[int, int]]:
    R = float(r)
    return {(ux, uy) for uy in range(-r, r + 1) for ux in range(-r, r + 1)
            if math.hypot(ux, uy) <= R + 0.5}


def _sod_roll(p: QPainter, cx: int, gy: int, s: int, pal: dict, grass_u: int,
              phase: float = 0.0, lift: int = 0, dust: int = 0,
              ratio: float = 0.5) -> None:
    """推进前沿的那卷草皮：端面朝着我们，一圈圈卷到偏在右下的小卷芯。

    不是"一颗绿球"，区别就在断面：草皮是一层压一层卷起来的，切开的端面必然
    是"草 + 一条土"交替的螺旋。所以端面只做两件事——平涂绿身（柱面光，上亮
    下暗，不要球面中心高光），再沿参数曲线逐格描一条土色螺旋，从外缘一直卷到
    偏右下的卷芯。卷底沾一层土、压进草皮压住，就落在地上了。
    """
    tones = sorted((QColor(v) for v in pal["grass"]), key=lambda c: c.lightness())
    out = tones[1].darker(126)
    dcol = QColor(pal["dirt"][0])

    r = _roll_radius(grass_u, ratio)
    n = 2 * r + 1
    cells = _roll_cells(r)
    bury = 2 if r == 3 else 1
    base_y = gy + bury * s - lift * s
    cy = base_y - r * s
    gtex = texture("grass", n, n, s, pal)
    R = float(r)

    def put(ux: int, uy: int, col: QColor) -> None:
        fill(p, cx + ux * s, cy + uy * s, s, s, col)

    def base_at(ux: int, uy: int) -> QColor:
        c = gtex.pixelColor((ux + r) * s + s // 2, (uy + r) * s + s // 2)
        avg = tones[2]
        return QColor((c.red() + avg.red() * 2) // 3,
                      (c.green() + avg.green() * 2) // 3,
                      (c.blue() + avg.blue() * 2) // 3)

    # 卷芯偏右下：真实的卷，芯一定不在几何中心——这一条就把"球"排除掉了
    corex, corey = 0.90, 0.62
    turns = 1.2
    mouth = -0.45 * math.pi + phase * 2 * math.pi

    # 1) 卷身：平涂绿，上亮下暗（柱面光，不是球面那种中心高光）
    for (ux, uy) in cells:
        h = (uy + r) / max(1, 2 * r)
        f = 1.20 - 0.15 * h - 0.05 * (math.hypot(ux, uy) / (R + 0.5))
        put(ux, uy, _shade(base_at(ux, uy), f))

    # 2) 断面上的土线：沿参数曲线逐格描，连成一条螺旋。
    #    草皮是一圈圈卷起来的，切开的端面必然是"草 + 一条土"交替的螺旋，
    #    这是卷和球最根本的区别，比任何打光都管用。
    steps = 240
    drawn: set[tuple[int, int]] = set()
    for k in range(steps + 1):
        t = k / steps
        th = mouth + 2 * math.pi * turns * t
        rad = (R - 0.1) * (1.0 - 0.90 * t ** 1.1)
        drift = t ** 0.9
        px = int(round(rad * math.cos(th) + corex * drift))
        py = int(round(rad * math.sin(th) + corey * drift))
        if (px, py) in cells and (px, py) not in drawn:
            drawn.add((px, py))
            put(px, py, _shade(dcol, 0.98 - 0.06 * t))

    # 3) 卷芯那格：卷到最后剩的一小截草皮，颜色最鲜
    put(int(round(corex)), int(round(corey)), _shade(tones[-1], 1.08))

    # 4) 卷口：螺旋起点那一格换成薄土，草皮就是在这儿断的
    hx = int(round((R - 0.1) * math.cos(mouth)))
    hy = int(round((R - 0.1) * math.sin(mouth)))
    if (hx, hy) in cells:
        put(hx, hy, _shade(dcol, 1.00))

    # 5) 卷底沾着的土：只压最底一行中间三格
    bot = max(uy for _, uy in cells)
    for ux in range(-1, 2):
        if (ux, bot) in cells:
            put(ux, bot, _shade(dcol, 0.92))

    # 6) 描边：一圈深草绿，闭口才不会像贴纸
    for (ux, uy) in cells:
        if any((ux + dx, uy + dy) not in cells
               for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            put(ux, uy, out)

    # 7) 压在地上的影 + 右前方扬起的土粒
    fill(p, cx - r * s, base_y, n * s, s, QColor(0, 0, 0, 58))
    if dust:
        dcol2 = QColor(pal["dirt"][-1]).lighter(126)
        for i in range(dust):
            fill(p, cx + (r + 1 + (i % 2)) * s, base_y - (1 + i % 2) * s, s, s, dcol2)


# 天空里飞过的鸟群。为什么是"群"而不是"一只"：1 单位 = 2px 的尺度下，
# 单只 10px 的小鸟在 400px 宽的条子里就是个污点（蝴蝶、蜜蜂、单鸟都画过放大图，全读不出来）。
# 六只排成 V 字一起移动，队形本身就成了信号——跟花海靠"重复"成片是同一个道理。
# 领头的在最前，两条胳膊往后张开。三种队形按日期轮换，天天一个样容易看腻。


_PROP_FRACS = (0.19, 0.53, 0.84)


def _prop_fence(p: QPainter, cx: int, gy: int, s: int, pal: dict) -> None:
    """三柱两横的木栅栏，12×8 单位——比花高一头，才不会被花海埋掉。"""
    wood = QColor(pal["dirt"][0]).darker(96)
    dark = QColor(pal["dirt"][0]).darker(132)
    for dx in (-5, 0, 5):
        fill(p, cx + dx * s, gy - 10 * s, s, 10 * s, wood)
        fill(p, cx + dx * s, gy - 10 * s, s, s, wood.lighter(126))
    fill(p, cx - 5 * s, gy - 9 * s, 11 * s, s, dark)
    fill(p, cx - 5 * s, gy - 5 * s, 11 * s, s, dark)


def _prop_hay(p: QPainter, cx: int, gy: int, s: int, pal: dict) -> None:
    """一捆干草，9×6 单位：上沿收一格 + 中间一道捆绳，不然就是块黄砖。"""
    hay = QColor("#d9b45c")
    dark = QColor("#a8842f")
    fill(p, cx - 4 * s, gy - 5 * s, 9 * s, 5 * s, hay)
    fill(p, cx - 3 * s, gy - 6 * s, 7 * s, s, hay.lighter(108))
    fill(p, cx - 4 * s, gy - 5 * s, 9 * s, s, hay.lighter(116))
    fill(p, cx - 4 * s, gy - s, 9 * s, s, dark)
    fill(p, cx - s, gy - 4 * s, s, 4 * s, dark)
    fill(p, cx - 4 * s, gy - 3 * s, s, s, dark)


def _prop_stones(p: QPainter, cx: int, gy: int, s: int, pal: dict) -> None:
    """石头堆，7×5 单位：大石压小石，轮廓不齐才像堆的。"""
    light = QColor("#9a9a94")
    dark = QColor("#6f6f6a")
    fill(p, cx - 3 * s, gy - 3 * s, 5 * s, 3 * s, light)
    fill(p, cx - 3 * s, gy - 3 * s, 2 * s, s, light.lighter(118))
    fill(p, cx + 2 * s, gy - 2 * s, 3 * s, 2 * s, dark)
    fill(p, cx - s, gy - 5 * s, 3 * s, 2 * s, dark.lighter(112))
    fill(p, cx + 3 * s, gy - 4 * s, 2 * s, 2 * s, light.darker(108))


def _draw_props(p: QPainter, ix: int, gy: int, iw: int, s: int, pal: dict,
                seed_day: int, ratio: float) -> None:
    for i, fr in enumerate(_PROP_FRACS):
        if ratio < fr + 0.02:          # 还没铺到那儿
            continue
        cx = ix + int(iw * fr) // s * s
        kind = (seed_day + i * 2) % 3
        if kind == 0:
            _prop_fence(p, cx, gy, s, pal)
        elif kind == 1:
            _prop_hay(p, cx, gy, s, pal)
        else:
            _prop_stones(p, cx, gy, s, pal)


# 地面层（泥土剖面 + 草皮 + 草叶 + 花）的离屏缓存。
# 这一层只在"进度前进一格 / 换小时 / 换季 / 换天"时变，却占掉一帧七成的绘制量
# （1500 多次填色 + 1000 多次取随机数），所以整块存成一张透明图，平时每帧只贴一次。
# 冲击波要顶开花，那一瞬不走缓存——0.42 秒，值不回一次失效。
_ground_cache: dict = {"key": None, "img": None}

# 排查开关：怀疑画面被缓存搞脏了，用 MCW_NO_CACHE=1 启动就能退回逐帧直画对照
_NO_CACHE = os.environ.get("MCW_NO_CACHE") == "1"


def _paint_ground(p: QPainter, ix: int, gy: int, dirt_y: int, cols: int, s: int,
                  ground_u: int, grass_u: int, sky_u: int, pal: dict,
                  seed_day: int, paused: bool, dim: float,
                  press: int, press_x: int | None) -> None:
    """把"已开垦区"整段画出来（坐标是窗口绝对坐标，调用方需自行平移）。

    抽出来只为一件事：让这段能在离屏图上重画、再贴回主画布。
    """
    p.drawImage(QPoint(ix, dirt_y), texture("dirt", cols, ground_u - grass_u, s, pal))
    rng = random.Random((seed_day * 31 + 7) & 0x7FFFFFFF)
    for _ in range(max(1, cols // 6)):
        bx = ix + rng.randrange(max(1, cols)) * s
        by = dirt_y + (1 + rng.randrange(max(1, max(1, ground_u - grass_u - 2)))) * s
        col = QColor(pal["dirt"][-1]).darker(126)
        fill(p, bx, by, s, s, col)
        if rng.random() < 0.5:
            fill(p, bx + s, by, s, s, col.lighter(112))

    p.drawImage(QPoint(ix, gy), texture("grass", cols, grass_u, s, pal))
    rng = random.Random((seed_day * 53 + 11) & 0x7FFFFFFF)

    # 草叶也用收敛后的四档近色：单根草叶不该比整条绿带还显眼
    tones = [QColor(x) for x in _grass_tones(pal)]
    for cidx in range(cols):
        cx = ix + cidx * s
        jag = rng.choice((0, 0, 0, 1, 1, 2))
        fill(p, cx, dirt_y + jag * s, s, s, tones[-1].darker(130))
        if rng.random() < 0.30:
            bh = s if rng.random() < 0.7 else 2 * s
            fill(p, cx, gy - bh, s, bh, tones[rng.randrange(len(tones))])

    # 草皮卷脚下留 2 单位新铺的裸草：刚铺开的草皮本来就还没长花，
    # 顺带让卷的轮廓不糊在花丛里
    flower_cols = max(0, cols - 2)
    _draw_flower_field(p, ix, gy, flower_cols, s, pal, seed_day, paused, sky_u,
                       dim=dim, press=press, press_x=press_x)


def draw_meadow_bar(p: QPainter, x: int, y: int, w: int, h: int, s: int, pal: dict,
                    ratio: float, paused: bool = False, seed_day: int = 0,
                    hour: float = 12.0, secs: float = 0.0,
                    roll_phase: float = 0.0, roll_lift: int = 0,
                    roll_on: bool = True, landmark: float | None = None,
                    landmark_passed: bool = False,
                    flock: tuple[float, float] | None = None,
                    moon: bool = True, props: bool = True,
                    weather: str | None = "clear", press: int = 0,
                    press_x: int | None = None,
                    clouds: bool = True, fall: bool = True,
                    fps: float = 60.0) -> None:
    """草地进度条：一整条花海剖面，天空在上一路铺满。

    分层自下而上：泥土剖面 → 锯齿草皮 → 草叶与花 → 天空（云会飘、天色随钟点变）。
    已开垦区是开满花的草地，未开垦区是压实的暗色泥地，中间留一道断口。
    """
    if w <= 4 * s or h <= 4 * s:
        return

    ix, iy = x + s, y + s
    iw, ih = w - 2 * s, h - 2 * s
    uh = max(5, ih // s)

    if uh >= 16:
        # 草地 6 格 + 泥土 3 格：草地是"地台"，不是主体。7 格时占掉太多，
        # 天空只剩 15 格，花顶上显得闷；6 格把这一格让给天空。
        # 进度条 27 - 2 边框 = 25，9 给地面、16 给天空。
        grass_u, dirt_u = 6, 3
    elif uh >= 12:
        # 小档的条子只有 14 格高，泥土 4 格占了近三成，像一条厚土埂。
        # 按标准档的 2:1 收到 4:2，让出来的两格给天空。
        grass_u, dirt_u = 4, 2
    else:
        grass_u, dirt_u = 2, max(2, uh - 7)
    ground_u = min(uh - 2, grass_u + dirt_u)
    sky_u = uh - ground_u
    grass_u = min(grass_u, ground_u - 1)
    ground_h = ground_u * s
    grass_h = grass_u * s
    gy = iy + sky_u * s                       # 草地顶面
    dirt_y = gy + grass_h

    # 边框先画，植物最后画，才能"越过"边框
    o = QColor(pal["outline"])
    fill(p, x, y, w, s, o)
    fill(p, x, y + h - s, w, s, o)
    fill(p, x, y, s, h, o)
    fill(p, x + w - s, y, s, h, o)

    # 内容一律裁在内框里：飘到边上的云、贴边的草皮卷都不许画到框外
    p.save()
    p.setClipRect(QRect(ix, iy, iw, ih))

    # 1) 天空：整条通铺，云按秒横移，天色随钟点连续渐变
    # 压色跟着"云"走：没有云，天就不该暗下来——用户关掉的是云，不是白天
    mul = float(pal.get("sky_mul", 1.0) or 1.0)
    cloud_den = 1.0                     # 云量倍率：晴少、阴多、雨天铺满
    if clouds and weather is not None:
        if weather == BLIZZARD:        # 大雪：压暗，但比大雨亮一档——雪是反光的
            mul *= 0.68
            cloud_den = 1.8
        elif weather == DOWNPOUR:      # 大雨：天压得最暗，云几乎看不出层次
            mul *= 0.58
            cloud_den = 1.9
        elif weather == RAIN:          # 阴雨天：天色压暗且降饱和，云也跟着发灰
            mul *= 0.70
            cloud_den = 1.6
        elif weather in SNOWY:         # 小雪：只加云，不压色——雪天本来就亮
            cloud_den = 1.5
        elif weather == CLOUDY:
            mul *= 0.86
            cloud_den = 1.4
        else:                          # 晴：留几朵就够了，满天云就不叫晴天
            cloud_den = 0.5
    bands = _draw_sky(p, ix, iy, iw, sky_u, s, hour, secs, seed_day, mul,
                      moon and weather not in PRECIP,
                      clouds=clouds and weather is not None,
                      sun=(weather is None or weather == CLEAR),
                      cloud_mul=cloud_den)
    fill(p, ix, gy - s, iw, s, bands[-1].lighter(104))     # 地平线亮线

    ratio = max(0.0, min(1.0, ratio))
    fill_w = int(round(iw * ratio))
    cols = fill_w // s
    fx = ix + cols * s

    # 2) 未开垦区：压实的暗色泥地，天空照样在它上面
    if fx < ix + iw:
        ncols = max(1, (ix + iw - fx) // s)
        p.drawImage(QPoint(fx, gy), texture("dirt", ncols, ground_u, s, pal))
        # 压暗分几档渐入：前沿不留一条笔直的硬边，卷才像"压过去"而不是"切过去"
        x0 = fx
        for band, alpha in ((1, 38), (2, 76), (3, 102), (None, 118)):
            if x0 >= ix + iw:
                break
            bw = (ix + iw - x0) if band is None else band * s
            fill(p, x0, gy, min(bw, ix + iw - x0), ground_h, QColor(26, 21, 16, alpha))
            x0 += bw
        fill(p, fx, gy, ix + iw - fx, s, QColor(pal["track"][0]).darker(150))

    # 3) 已开垦区：泥土剖面 + 草皮 + 花海（整块走离屏缓存，见 _paint_ground）
    if cols >= 1:
        dim = max(0.55, min(1.0, _curve_at(hour)[2]))
        if _NO_CACHE:                          # 排查用：MCW_NO_CACHE=1 时退回逐帧直画
            _paint_ground(p, ix, gy, dirt_y, cols, s, ground_u, grass_u, sky_u,
                          pal, seed_day, paused, dim, press, press_x)
        else:
            cap_u = sky_u                      # 高枝能长到贴天顶，缓存图就照整段天空留
            cap_y = gy - cap_u * s
            # 花冠会向左/右探出已开垦区几个单位（贴着开垦区边缘的那朵最明显），
            # 缓存图得留出余量，否则边上那朵会被图边裁掉半个脑袋。
            mg = 6 * s
            key = (cols, s, ground_u, grass_u, seed_day, paused, press, press_x,
                   int(dim * 20), pal.get("_season"), pal.get("_rev"),
                   tuple(pal.get("grass") or ()), tuple(pal.get("dirt") or ()))
            img = _ground_cache["img"] if _ground_cache["key"] == key else None
            if img is None:
                img = QImage(cols * s + 2 * mg, (cap_u + ground_u) * s,
                             QImage.Format.Format_ARGB32_Premultiplied)
                img.fill(Qt.GlobalColor.transparent)
                gp = QPainter(img)
                gp.setRenderHint(QPainter.RenderHint.Antialiasing, False)
                gp.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
                gp.translate(mg - ix, -cap_y)
                _paint_ground(gp, ix, gy, dirt_y, cols, s, ground_u, grass_u, sky_u,
                              pal, seed_day, paused, dim, press, press_x)
                gp.end()
                if press <= 0:                 # 冲击波那几帧不覆盖缓存，散了立刻复用
                    _ground_cache["key"], _ground_cache["img"] = key, img
            p.drawImage(QPoint(ix - mg, cap_y), img)

    # 3.4) 草地上的道具：画在花之后，不然全被花挡住
    if props:
        _draw_props(p, ix, gy, iw, s, pal, seed_day, ratio)

    # 3.5) 午休地标：插在"午休开始"那一刻的位置，过了就点亮
    if landmark is not None and 0.02 < landmark < 0.99:
        draw_lunch_marker(p, ix + int(round(iw * landmark)), gy, s, pal,
                          landmark_passed)

    # 4) 推进前沿：一卷草皮横躺在那儿，正往右滚
    if roll_on and 0.0 < ratio < 1.0 and cols >= 2:
        roll_x = ix + int(round(iw * ratio))          # 用像素位，滚动不跳格
        rr = _roll_radius(grass_u, ratio) * s          # 卷的半径：贴边时整圆留在框内
        roll_x = max(ix + rr, min(ix + iw - rr, roll_x))
        _sod_roll(p, roll_x, gy, s, pal, grass_u, roll_phase, roll_lift,
                  dust=3 if roll_lift else 0, ratio=ratio)

    # 4.5) 路过的鸟群：在天上，跟草地那一堆细节不打架
    if flock is not None:
        _draw_flock(p, flock[0], flock[1], ix, iy, iw, sky_u, s, seed_day)

    # 4.6) 天气：先压一层冷色（盖住天与地），再把雨丝落到最上面
    if clouds and weather not in (None, CLEAR):
        draw_tint(p, ix, iy, iw, sky_u * s, ground_u * s, weather)
    if fall and weather is not None:
        if weather in PRECIP:
            # 降水只落在天空那一段：落到花海上会变成一片噪点，花海才是主角
            if weather in SNOWY:
                draw_snow(p, ix, iy, iw, sky_u * s, s, secs, seed_day,
                          heavy=(weather == BLIZZARD))
            elif weather == DOWNPOUR:
                draw_downpour(p, ix, iy, iw, sky_u * s, s, secs, seed_day, fps=fps)
            else:
                draw_rain(p, ix, iy, iw, sky_u * s, s, secs, seed_day)

    # 4.65) 秋天的落叶：不是天气，是季节的常态。雨雪天不飘——天空已经够满。
    if fall and (pal.get("_season") or "") == "autumn" and weather is not None \
            and weather not in PRECIP:
        draw_leaves(p, ix, iy, iw, sky_u * s, s, secs, seed_day)

    # 4.7) 午休：花已经收成花苞了（见 _draw_flower），再从草地上飘三个 z
    if paused:
        _draw_sleep_z(p, ix + iw - 18 * s, gy - 3 * s, s, secs)

    p.restore()

    # 底部一条极淡的亮线，暗示整条是"挖进去"的
    hi = QColor(pal["bevel_light"])
    hi.setAlpha(45)
    fill(p, x + s, y + h - s, w - 2 * s, s, hi)


# 三个 z 的像素字形：4 宽 4 高。跟 5×7 点阵不同，这里只有 4×4，才塞得进天空
_Z_GLYPH = ("1111", "..1.", ".1..", "1111")


def _draw_sleep_z(p: QPainter, bx: int, by: int, s: int, secs: float) -> None:
    """午休时从草地上飘起三个 z。

    午休时人基本不在屏幕前，所以这里不做"剧场"，只留一个不用读字的提示：
    花已经合上了，再加上缓缓上飘的 z，"在睡觉"这件事一眼就成立。
    白色配一点深色投影，白天和夜里的天空上都读得出来。
    """
    for i in range(3):
        phase = (secs * 0.55 + i * 0.34) % 1.0     # 三个 z 错开相位，一个接一个往上飘
        rise = int(round(phase * 5))               # 0~5 单位
        alpha = int(235 * (1.0 - phase) ** 0.7)
        if alpha <= 10:
            continue
        x = bx + i * 2 * s - int(round(phase * 2)) * s
        y = by - (rise + i * 2) * s
        for ry, row in enumerate(_Z_GLYPH):
            for rx, ch in enumerate(row):
                if ch != "1":
                    continue
                fill(p, x + rx * s + s, y + ry * s + s, s, s, QColor(20, 24, 30, alpha // 3))
                fill(p, x + rx * s, y + ry * s, s, s, QColor(255, 255, 255, alpha))


def draw_lunch_marker(p: QPainter, x: int, gy: int, s: int, pal: dict,
                      passed: bool) -> None:
    """午休开始的地标：一根小木桩挑一面三角旗，插在草地上。

    中午那一段没人盯着屏幕，做成"庆祝"也没人看；改成常驻地标更划算——
    一眼就知道今天几点开始午休，以及自己已经铺到旗子的哪一边。
    """
    post = QColor(pal["dirt"][1]).darker(120)
    flag = QColor("#f0c04a") if passed else QColor("#e6e6e6")
    fill(p, x, gy - 7 * s, s, 8 * s, post)          # 杆子挑高，越过花冠才看得见
    fill(p, x + s, gy - 7 * s, 4 * s, 3 * s, flag)  # 旗面 3 行，收窄成三角
    fill(p, x + s, gy - 6 * s, 3 * s, s, flag)
    fill(p, x + s, gy - 5 * s, 2 * s, s, flag)
