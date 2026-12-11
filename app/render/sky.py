"""天空：天色曲线、云、月亮、鸟群

从 app/theme.py 拆出（2026-11-20）。函数体逐字未改，只是挪了位置。
"""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage, QPainter


from .common import fill  # noqa: E402

_cloud_cache: dict[tuple, QImage] = {}
_scaled_cache: dict[tuple, QImage] = {}   # 放大到屏幕像素的副本，每帧只 blit


_SKY_CURVE = (
    # (小时, 天顶, 天中, 地平线, 云, 云影, 星空浓度)
    (0.0, "#111c30", "#17243c", "#1e2d47", "#3d4a60", "#333e51", 1.0),
    (4.6, "#1a2440", "#2b3054", "#5c4a63", "#4e4657", "#3f3948", 0.9),
    (6.2, "#5d6fa6", "#a2819a", "#e8a97f", "#f6d9c8", "#d9bda9", 0.15),
    # 白天三段比原来略饱和、略亮一档（S×1.06 / V×1.03）；日出日落那两段不动——
    # 它们本来就偏暖偏艳，再提就成了"调色盘"，也是整窗唯一会扎眼的地方。
    (7.6, "#679cda", "#8ebbeb", "#bfdbf5", "#f4f8ff", "#dbe6f7", 0.0),
    (11.0, "#478ad6", "#67a5e7", "#9cc9f5", "#ffffff", "#e6eefa", 0.0),
    (14.5, "#4d90d8", "#6eabe9", "#a2ccf3", "#fdfeff", "#e3ecf8", 0.0),
    (17.6, "#5f7fb8", "#a88b9a", "#ecac83", "#fbe0cc", "#e0c6b2", 0.0),
    (18.6, "#5b5fa2", "#b0708c", "#f0955f", "#ffd0ae", "#dcae91", 0.02),
    (19.6, "#3a3560", "#7d4f6e", "#c46a55", "#d99e86", "#b58270", 0.12),
    (20.8, "#1d2740", "#2a3450", "#4a3f57", "#575070", "#474159", 0.55),
    (22.0, "#111c30", "#17243c", "#1e2d47", "#3d4a60", "#333e51", 1.0),
    (24.0, "#111c30", "#17243c", "#1e2d47", "#3d4a60", "#333e51", 1.0),
)


_SKY_DAWN_H = 6.2            # 曲线里"日出"的锚点小时


_SKY_NIGHT_H = 20.8          # 曲线里"入夜"的锚点小时


# 每季的日出 / 入夜锚点（曲线小时）。数字越大 = 曲线越晚 = 天色越暗。
# 夏天日照长，下班时天还亮着，所以入夜锚点要**小**；冬天反过来，18:00 已经黑了。
# 第一版写反了（夏天给了 21.9），结果同一时刻夏天比冬天还黑。
_DAWN_BY_SEASON = {"spring": 6.2, "summer": 5.6, "autumn": 6.5, "winter": 6.9}
_NIGHT_BY_SEASON = {"spring": 20.4, "summer": 18.8, "autumn": 20.2, "winter": 22.4}


def work_sky_hour(real_hour: float, start_hour: float, span_hours: float,
                  season: str | None = None) -> float:
    """把真实钟点换算成"进度条里的天色小时"。

    曲线本身是按 24 小时做的：04:30 日出、12:00 正午、19:00 日落、20:30 入夜。
    但多数人只在 8:00~21:00 看着这个挂件，照真实钟点走的话，最好看的那几段
    全落在看不见的时间里（凌晨的日出、深夜的星空）。

    所以把 [上班, 上班 + span] 整段线性映射到曲线的 [日出, 入夜]：
    开工那一刻天刚亮，下午转暖，快下班时日落，加班时天彻底黑。
    上班之前 = 天刚亮；下班之后夜色继续慢慢加深（斜率减半），不会到点卡死。

    季节只挪两端的锚点：冬天日出晚、入夜早，夏天反过来。中间那段映射不变，
    所以同一段工作时间里感受到的"天黑速度"变了——这才是换季最直接的体感。
    """
    dawn = _DAWN_BY_SEASON.get(season or "", _SKY_DAWN_H)
    night = _NIGHT_BY_SEASON.get(season or "", _SKY_NIGHT_H)
    span = max(1.0, span_hours)
    t = (real_hour - start_hour) / span
    if t <= 0.0:
        return dawn
    if t <= 1.0:
        return dawn + t * (night - dawn)
    return min(23.9, night + (real_hour - start_hour - span) * 0.5)


def _mix(a: str, b: str, t: float) -> QColor:
    ca, cb = QColor(a), QColor(b)
    return QColor(
        int(ca.red() + (cb.red() - ca.red()) * t),
        int(ca.green() + (cb.green() - ca.green()) * t),
        int(ca.blue() + (cb.blue() - ca.blue()) * t),
    )


def sky_at(hour: float, mul: float = 1.0) -> tuple[list[QColor], QColor, QColor, float]:
    """返回 (三段天色, 云色, 云影, 星空浓度)。mul 用来整体压暗（深色配色用）。

    这三段是**控制点**，不是最终画出来的条纹——`_draw_sky` 按每一行在它们之间取色。
    """
    h = hour % 24.0
    h0, h1 = _SKY_CURVE[0][0], _SKY_CURVE[1][0]
    t = 0.0
    for i in range(len(_SKY_CURVE) - 1):
        a, b = _SKY_CURVE[i], _SKY_CURVE[i + 1]
        if a[0] <= h <= b[0]:
            h0, h1 = a[0], b[0]
            t = 0.0 if h1 == h0 else (h - h0) / (h1 - h0)
            bands = [_mix(a[k], b[k], t) for k in (1, 2, 3)]
            cloud = _mix(a[4], b[4], t)
            shade = _mix(a[5], b[5], t)
            star = a[6] + (b[6] - a[6]) * t
            if mul != 1.0:
                def dim(c: QColor) -> QColor:
                    hh, ss, vv, aa = c.getHsvF()
                    return QColor.fromHsvF(hh if hh >= 0 else 0.0, min(1.0, ss * 0.85),
                                           min(1.0, vv * mul), aa)
                bands = [dim(c) for c in bands]
                cloud, shade = dim(cloud), dim(shade)
            return bands, cloud, shade, max(0.0, min(1.0, star))
    # 兜底：正午天色
    return [_mix(_SKY_CURVE[4][k], _SKY_CURVE[4][k], 0) for k in (1, 2, 3)], \
        _mix(_SKY_CURVE[4][4], _SKY_CURVE[4][4], 0), \
        _mix(_SKY_CURVE[4][5], _SKY_CURVE[4][5], 0), 0.0
def _mixq(a: QColor, b: QColor, t: float) -> QColor:
    """两个 QColor 之间取插值（t=0 是 a，t=1 是 b）。"""
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
    )
def _cloud_img_block(cw: int, ch: int, col: str, shade: str, seed: int,
                     ambient: str | None = None) -> QImage:
    """像素积云：**三层圆团堆起来的一块，云底压平**。

    形状按真实积云的轮廓来卡，不靠随机图形碰运气——四条硬约束：

    1. **底平**。所有团的下半截都插到同一条基线上，再逐列裁齐。真实积云是被
       上升气流托住的一层，底面近乎水平；底面参差的云看着像被撕过。
    2. **三层收口**。底层团铺满整宽、中层收窄、顶层再收窄并抬高。云的体量集中在
       下部，顶上只留一个小鼓包，所以是"梯形塔"而不是"一条平板"。
    3. **必须是连成一片的并集**。团与团横向重叠、纵向叠压，列与列之间若被算空，
       就按左右两列补一档——缺口会让云看着像断成两块。
    4. **只留大圆弧**。团半径按云高取（约占高度的三成），小于 2 像素的团不画：
       这么小的圆在格子上只会露出一根 1 像素的尖，看着像毛刺。

    明暗分四级：顶白 → 中间调 → 云身 → 暗部。**暗部不压黑，往天光色偏**——被云挡住
    的那一面接的是天空的光，所以暗部 = 云影与天空色混一档再压暗；团与团之间的谷更
    深一档。只压灰会让云像石头。

    依据：用户 2026-12-11 提供的像素画教程 + 一张游戏截图（"要这种团块感"）。
    """
    key = ("cloud", cw, ch, col, shade, seed, ambient or "")
    hit = _cloud_cache.get(key)
    if hit is not None:
        return hit
    rng = random.Random(seed)
    img = QImage(max(1, cw), max(1, ch), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)

    c0, cs = QColor(col), QColor(shade)
    amb = QColor(ambient) if ambient else cs
    mid = _mixq(c0, cs, 0.22)                        # 中间调：亮部与云身之间
    body = _mixq(c0, cs, 0.48)                       # 云身
    gray = _mixq(c0, cs, 0.74)                       # 灰面：云身与暗部之间
    low = _mixq(cs, amb, 0.34).darker(106)           # 暗部：偏向天光，再压一档

    pad = max(2, min(3, cw // 14))                   # 只留边缘台阶的余地
    left, right = pad, max(pad + 2, cw - pad)
    span = right - left
    base = ch - 1                                    # 云底所在行
    h = base - 1                                     # 云顶到云底可用高度

    # --- 三层团：底层铺满、中层收窄、顶层收口 ---------------------------
    puffs: list[tuple[float, float, float]] = []      # (cx, cy, r)
    for top_k, r_k, w_k in ((0.42, 0.30, 1.00),
                            (0.74, 0.27, 0.72),
                            (0.98, 0.20, 0.30)):
        r = max(1.7, h * r_k)
        w = span * w_k
        n = max(2, int(round(w / (r * 1.35))))
        for i in range(n):
            t = (i + 0.5) / n
            rr = r * rng.uniform(0.86, 1.12)
            cx = left + span * 0.5 + (t - 0.5) * w + rng.uniform(-0.3, 0.3) * r
            cy = base - (h * top_k + rng.uniform(-0.8, 0.8)) + rr
            puffs.append((cx, cy, rr))

    # 每列的云顶 = 各团圆弧取最高
    top: dict[int, int] = {}
    for x in range(cw):
        best = ch
        for cx, cy, r in puffs:
            dx = x + 0.5 - cx
            if abs(dx) <= r:
                best = min(best, cy - math.sqrt(max(0.0, r * r - dx * dx)))
        if best < ch:
            top[x] = int(round(best))

    # 被两团夹空的那一列按左右补一档：否则云中间会裂开一道直落到底的缝
    xs = sorted(top)
    if not xs:
        return img
    for x in range(xs[0], xs[-1] + 1):
        if x in top:
            continue
        lo = max((v for k, v in top.items() if k < x), default=top[xs[0]])
        hi = min((v for k, v in top.items() if k > x), default=top[xs[-1]])
        top[x] = (lo + hi) // 2

    cells: set[tuple[int, int]] = set()
    for x in range(xs[0], xs[-1] + 1):
        for y in range(max(0, top[x]), base + 1):
            cells.add((x, y))
    # 云底两端各收 1 像素：真实的云底端不是直角断口
    for x in (xs[0], xs[-1]):
        cells.discard((x, base))

    # --- 每列自己的顶和底：分形轮廓的暗部要跟着台阶走 -------------------
    btm: dict[int, int] = {}
    for (x, y) in cells:
        btm[x] = max(btm.get(x, -1), y)
    for (x, y) in cells:
        d = y - top[x]
        if d == 0:
            c = c0
        elif y >= btm[x]:
            c = low
        elif y == btm[x] - 1:
            c = gray
        elif d == 1:
            c = mid
        else:
            c = body
        img.setPixelColor(x, y, c)

    if len(_cloud_cache) > 64:
        _cloud_cache.clear()
    _cloud_cache[key] = img
    return img


# 云速：**一个屏幕像素 / 3 秒**（用户要的"几秒钟才挪一下"）。
#
# 这里按"像素/秒"定义，不按"单位/秒"——单位的大小随窗口档位变（大档一个单位=3像素），
# 按单位定义的话，小档窗口里云会明显更快。按像素定义，三档看到的云一样慢。
#
# 附带的好处：云这么慢，晴天就不必为它开 60 帧的马达了（见 clock._sync_rain_timer），
# 靠每秒一次的例行重绘就够——每 3 秒自然挪一格，晴天 CPU 回到接近 0。
_CLOUD_PX_PER_SEC = 1.0 / 3.0

# 每朵云各挑一档快慢：慢的六秒多才挪一格，快的不到两秒一格，中间差五倍。
# 整片天一起平移最假，几朵云各飘各的才像空中真有东西在走。
# 步长始终锁在 1 像素，所以差的是"多久挪一下"，不是"一下跳多远"——不会出现某朵云在飞。
_CLOUD_SPEEDS = (0.4, 0.75, 1.3, 2.2)


def _draw_sky(p: QPainter, ix: int, iy: int, iw: int, sky_u: int, s: int,
              hour: float, secs: float, seed_day: int, mul: float,
              moon: bool = True, clouds: bool = True, sun: bool = True,
              cloud_mul: float = 1.0) -> list[QColor]:
    bands, cloud, shade, star = sky_at(hour, mul)
    # 逐行插值：数据表只给天顶 / 中天 / 地平三色，条子上按**每一行**取色。
    # 早先是把三色摊成几段纯色条，分段处那两道硬边比渐变更抢眼——
    # 天空本来就该是连续的，这里不省这十几行 fill。
    last = len(bands) - 1
    for row in range(sky_u):
        t = (row / (sky_u - 1) * last) if sky_u > 1 else 0.0
        if last > 0:
            a = min(int(t), last - 1)
            col = _mixq(bands[a], bands[a + 1], t - a)
        else:
            col = bands[0]
        fill(p, ix, iy + row * s, iw, s, col)

    # 星星：只在夜里亮，位置按日期固定，亮度随秒数轻轻呼吸
    if star > 0.02 and sky_u >= 4:
        rng = random.Random(seed_day * 613 + 29)
        for i in range(max(1, int(iw / s / 16))):
            sx = ix + rng.randrange(max(1, iw // s)) * s
            sy = iy + (1 + rng.randrange(max(1, sky_u - 3))) * s
            tw = 0.7 + 0.3 * (1.0 - abs(((secs / 4.0 + i) % 2.0) - 1.0))
            col = QColor(255, 255, 236)
            col.setAlpha(int(235 * star * tw))
            fill(p, sx, sy, s, s, col)

    # 流星：每 22 秒一发，划 0.6 秒。慢一点才看得清，太快就只剩闪一下。
    if star > 0.3 and sky_u >= 8:
        _draw_meteor(p, ix, iy, iw, sky_u, s, secs, seed_day)

    # 太阳：白天在天上从左走到右。画在云之前，于是云会从它前面飘过去。
    # 上界卡在月亮之前（18.2），否则傍晚有几十分钟两个圆盘一起挂在天上。
    if sun and 6.0 <= hour < 18.1:
        _draw_sun(p, ix, iy, iw, sky_u, s, hour)

    # 月亮：日落之后挂上。必须晚于银河和星星，否则会被雾带盖住。
    if moon and hour >= 18.2 and sky_u >= 6:
        _draw_moon(p, ix, iy, iw, sky_u, s)

    # 云：按秒横移，落点吸到单位网格上，保持像素感
    if not clouds:
        return bands
    total = iw / s
    rng = random.Random(seed_day * 97 + 13)
    tall = sky_u >= 14                      # 天空加高之后，云也得跟着长，否则一片空
    # 先洗一遍快慢档：保证同一天里必定有快的也有慢的，不靠运气
    tiers = list(_CLOUD_SPEEDS)
    rng.shuffle(tiers)
    # 云量随天气走：晴天只留几朵，阴雨天铺满。以前四种天气云一样多，
    # 只能靠压色分辨，看着就是"同一片天换了滤镜"。
    # 云少而大：云是"一片一片"的，不是满地碎絮。
    every = 56 if tall else 64
    # 下限给到 2：晴天 cloud_mul 只有 0.5，按面积折算常常只剩一朵，
    # 一朵大云孤零零挂在半边天，反而比小云更空。
    n_cloud = max(2, int(total / every * max(0.15, cloud_mul)))
    for i in range(n_cloud):
        # 体型分两档：多数是小云，约三分之一是整片积云。
        # 天上只有一种尺寸的云，看久了像一排贴纸；有了大小才有远近和层次。
        # 尺寸按"团画得出来"来定：团半径约云高的三成，云高不足 9 格时
        # 团只剩 2 格，圆弧就退成台阶——所以大云给小到 13 格高、46 格宽。
        if rng.random() < 0.42:
            cw = rng.randint(34, 44) if tall else rng.randint(26, 32)
            ch = rng.randint(12, 14) if tall else rng.randint(8, 10)
        else:
            cw = rng.randint(24, 32) if tall else rng.randint(18, 24)
            ch = rng.randint(9, 11) if tall else rng.randint(6, 8)
        if sky_u < 6:
            ch = 3
        if ch + 2 > sky_u:
            ch = max(2, sky_u - 2)
        cw = max(5, min(cw, int(total * 0.5)))
        # 宽度按高度收：超过 3.2:1 就成了一条横带，团再多也读不出"蓬松"。
        # 小档的天空只有 8 格高，这里把它自动收成 19 格宽的矮云。
        cw = max(8, min(cw, int(ch * 3.2)))
        base = rng.uniform(0, total + cw)
        # 这朵云自己那一档快慢，再抖 ±8%：两朵同档的云也不会像被同一根绳拖着走。
        # 速度先由"像素/秒"折算回单位（画的时候按单位算、按像素落）。
        speed = (_CLOUD_PX_PER_SEC / s) * tiers[i % len(tiers)] * rng.uniform(0.92, 1.08)
        if cw >= 40:
            speed *= 0.55               # 大片积云走得慢：云越大，看着越沉
        elif cw >= 26:
            speed *= 0.78
        speed *= 0.55                   # 整片慢慢挪，不是一朵朵飘
        cx = (base + secs * speed) % (total + cw) - cw
        y = iy + (1 + rng.randint(0, max(0, sky_u - ch - 3))) * s
        key = (cw, ch, cloud.name(), shade.name(), seed_day * 31 + i, s)
        img = _scaled_cache.get(key)
        if img is None:
            # 天空色一起传进去：暗部要往天光偏，不能拿灰压。
            img = _cloud_img_block(cw, ch, cloud.name(), shade.name(),
                                   seed_day * 31 + i, bands[1].name()).scaled(
                cw * s, ch * s, Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.FastTransformation)
            if len(_scaled_cache) > 64:
                _scaled_cache.clear()
            _scaled_cache[key] = img
        p.setOpacity(0.95 if star < 0.3 else 0.8)
        p.drawImage(QPoint(ix + int(round(cx * s)), y), img)
        p.setOpacity(1.0)
    return bands


# 花色：每种花一个像素花冠图案，a=花瓣 b=花心/暗部 '.'=透明。
# 花冠边长就是它的"体型"——宽度决定同层里下一朵要让出多远，高度决定它站哪一层。
# 所以这里不再单独记高度范围。


def _draw_sun(p: QPainter, ix: int, iy: int, iw: int, sky_u: int, s: int,
              hour: float) -> None:
    """白天的太阳：一枚暖黄的圆盘，位置跟着钟点从左走到右。

    和月亮同一套画法（圆盘 + 十字光晕 + 内圈提亮），只是颜色反过来、
    而且会移动——不动的话它就是个黄点，动起来才像"这一天在走"。
    """
    if sky_u < 6:
        return
    r = max(2, sky_u // 7)
    t = max(0.0, min(1.0, (hour - 6.0) / 12.0))
    cx = ix + int((0.12 + 0.76 * t) * iw) // s * s
    cy = iy + (r + 2) * s
    halo = QColor("#ffe9a0")
    halo.setAlpha(34)
    hw = r + 1
    fill(p, cx - hw * s, cy - s, (2 * hw + 1) * s, 3 * s, halo)
    fill(p, cx - s, cy - hw * s, 3 * s, (2 * hw + 1) * s, halo)
    core = QColor("#fff8cf")
    edge = QColor("#ffe066")
    inner = (r - 1) * (r - 1)
    for uy in range(-r, r + 1):
        for ux in range(-r, r + 1):
            d2 = ux * ux + uy * uy
            if d2 <= r * r + 1:
                fill(p, cx + ux * s, cy + uy * s, s, s, core if d2 <= inner else edge)


def _draw_moon(p: QPainter, ix: int, iy: int, iw: int, sky_u: int, s: int) -> None:
    """入夜后挂一弯冷白月牙（云从它前面飘过去）。

    逐像素算：外圆挖掉一个偏左上的内圆。按整单位格算不出来——r=2 单位时外圆
    只有 5×5，内圆一减就把缺口吃光了，出来是个十字（2026-12-01 试过）。
    1 像素精度才拿得到那条弯钩。

    形状必须是**冷白月牙**：原来那版是淡黄圆盘，和太阳同尺寸同画法，
    天一黑就没人分得清——有人报「天黑了太阳还挂着」，其实是月亮。
    暗面不要留底色：试过给被挡住那半边铺一层 alpha 26 的浅色，想暗示"月亮是圆的"，
    结果在深蓝天上就是一块灰斑，看着像月亮脏了。只画亮的那一道弯钩。
    """
    if sky_u < 6:
        return
    r = max(3.5, min(7.0, sky_u * s * 0.17))     # 像素半径
    size = int(r * 2) + 4
    left = ix + int(iw * 0.86) // s * s - size // 2
    top = iy + 1
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(0, 0, 0, 0))
    o = size / 2.0
    dx, dy = -r * 0.34, -r * 0.34                # 内圆往左上偏，亮面朝右下
    ir = r * 0.74
    face = QColor("#eef3ff")                     # 冷白：太阳是暖黄，必须一眼分开
    for yy in range(size):
        for xx in range(size):
            fx, fy = xx + 0.5 - o, yy + 0.5 - o
            if fx * fx + fy * fy > r * r:
                continue
            gx, gy = fx - dx, fy - dy
            if gx * gx + gy * gy > ir * ir:       # 内圆以外才是亮的，其余留透明
                img.setPixelColor(xx, yy, face)
    p.drawImage(left, top, img)


def _draw_meteor(p: QPainter, ix: int, iy: int, iw: int, sky_u: int, s: int,
                 secs: float, seed_day: int) -> None:
    """流星：斜着划一道短线，头亮、尾逐格变淡。

    周期 22 秒、可见 0.6 秒。太勤会变成"背景在闪"，太久又完全感觉不到。
    """
    period, dur = 22.0, 0.6
    k = int(secs // period)
    phase = secs - k * period
    if phase > dur:
        return
    rng = random.Random(seed_day * 31 + k)
    x0 = rng.randrange(3, max(4, iw // s - 8))
    y0 = rng.randrange(1, max(2, sky_u - 7))
    head = phase / dur                      # 0 → 1 沿轨迹前进
    # 尾巴每格退 1 格宽、0.5 格高：步进小于 1 格的话 5 个点会落在同一格，
    # 看起来就只是一个亮点（第一版就是这个毛病）。
    for i in range(5):
        x = ix + int(x0 + head * 6 - i * 1.6) * s
        y = iy + int(y0 + head * 3 - i) * s
        if x < ix or x + s > ix + iw or y + s > iy + sky_u * s:
            continue
        col = QColor(255, 255, 250) if i == 0 else QColor(226, 236, 255)
        col.setAlpha(max(60, 255 - i * 40))
        fill(p, x, y, s, s, col)


def _draw_bird(p: QPainter, cx: int, cy: int, s: int, up: bool) -> None:
    """单只鸟：3 单位宽的 V 字，两帧之间翻个面就算扇翅。"""
    ink = QColor("#24232c")
    if up:
        fill(p, cx - s, cy - s, s, s, ink)
        fill(p, cx + s, cy - s, s, s, ink)
        fill(p, cx, cy, s, s, ink)
    else:
        fill(p, cx - s, cy, s, s, ink)
        fill(p, cx + s, cy, s, s, ink)
        fill(p, cx, cy + s, s, s, ink)


def _draw_flock(p: QPainter, elapsed: float, dur: float, ix: int, iy: int,
                iw: int, sky_u: int, s: int, seed: int) -> None:
    """鸟群从左框外斜斜飞过去。elapsed/dur 是秒。

    队形按日期固定，扇翅各错半拍——一起飞的一群鸟本来就不会完全同步。
    """
    if sky_u < 5:          # 小档天空只有 3 行，六只鸟挤进去只会糊成一团墨点，干脆不画
        return
    t = 0.0 if dur <= 0 else max(0.0, min(1.0, elapsed / dur))
    rng = random.Random(seed * 977 + 53)
    shape = _FLOCK_SHAPES[seed % len(_FLOCK_SHAPES)]
    # 整队压在天空带的上沿：再往下就是花冠，画在花之后会像鸟在草里爬
    lo = 2 + (seed // 3) % max(1, sky_u - 6)
    drift = int(round(math.sin(t * 3.14) * s))
    lead = int(round(ix - 20 * s + t * (iw + 34 * s)))
    for i, (bx, by) in enumerate(shape):
        if rng.random() < 0.10:            # 每天有一两只飞得不太齐，位置偏一点
            bx += rng.randint(-1, 1)
            by += rng.randint(-1, 1)
        up = int(elapsed * 7 + i * 0.5) % 2 == 0
        row = max(1, min(sky_u - 2, lo + by))     # 别贴着上边框，会被裁
        _draw_bird(p, lead + bx * s, iy + row * s + drift, s, up)


# ---------------------------------------------------------------- 草地上的道具
# 不是生物，所以不用"像"某个具体东西：轮廓和颜色不糊成噪点就成立。
# 按进度条的固定比例摆，铺到那儿才出现——地是一路铺过去的，东西也是慢慢多起来的。


_FLOCK_SHAPES = (
    ((0, 0), (-4, -1), (-4, 1), (-8, -2), (-8, 2), (-12, 0)),    # V 字
    ((0, 0), (-3, 0), (-6, 0), (-9, 0), (-12, 0)),                # 一字长蛇
    ((0, 0), (-4, -2), (-7, 1), (-11, -1), (-14, 2)),             # 松散
)


_BIRD = _FLOCK_SHAPES[0]
