"""天空：天色曲线、云、月亮、鸟群

从 app/theme.py 拆出（2026-11-20）。函数体逐字未改，只是挪了位置。
"""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage, QPainter, qAlpha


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


def _puff_mask(w: int, h: int, rng: random.Random) -> set[tuple[int, int]]:
    """一朵小云的轮廓：底部两层满宽，往上收成一个拱顶。

    返回的是坐标集合，方便几朵云并成一大块——直接往同一张图上叠着画的话，
    后一朵的底边暗色会横穿前一朵的云身。

    顶上原来是一道很宽的横梁（13 宽的云，顶行就有 8 格平），并成大片之后
    顶上全是长条平台，远看就是一摞砖。这里改成**拱顶**：最上一行只留 2~4 格，
    往下逐行放宽，左右各自随机多鼓一格，收成自然的圆肩。
    """
    cells: set[tuple[int, int]] = set()
    for x in range(w):
        cells.add((x, h - 1))
        if h >= 2:
            cells.add((x, h - 2))
    rows = h - 2
    if rows <= 0:
        return cells
    top_w = max(3, min(4, w // 3))          # 顶冠宽 3~4 格
    li0 = (w - top_w) // 2
    ri0 = w - top_w - li0
    for y in range(rows):
        t = y / max(1, rows - 1)            # 0 = 顶，1 = 紧贴满宽那一行
        li = int(round(li0 * (1.0 - t)))
        ri = int(round(ri0 * (1.0 - t)))
        if 0 < y < rows - 1:                # 肩线别是笔直的斜线，偶尔鼓一格
            if li > 1 and rng.random() < 0.28:
                li -= 1
            if ri > 1 and rng.random() < 0.28:
                ri -= 1
        for x in range(li, w - ri):
            cells.add((x, y))
    if w >= 11 and rows >= 3:
        # 顶冠中间挖一格：一个拱顶变两个鼓包。只在顶冠是奇数格、且够宽时挖，
        # 不然左右两半不一样大，看着像磕掉一块。
        top = [x for x in range(w) if (x, 0) in cells]
        if len(top) >= 5 and len(top) % 2 == 1:
            cells.discard((top[len(top) // 2], 0))
    return cells


def _mixq(a: QColor, b: QColor, t: float) -> QColor:
    """两个 QColor 之间取插值（t=0 是 a，t=1 是 b）。"""
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
    )


def _cloud_img(cw: int, ch: int, col: str, shade: str, seed: int) -> QImage:
    """像素云：小云一朵，大云把两三朵小云并起来。

    一朵小云很好看，拉宽到三十格就成了一块白板——顶上要么平、要么一排 1px 小齿。
    真实的积云本来就是好几团并成的，所以宽云直接并两三朵，各自错开一两格高，
    轮廓自然就有了起伏和层次，还不用另造一套画法。

    明暗照 Terraria 的处理：**光源在左上**，所以每一列只看它自己那一列的顶和底——
    顶上 1~2 行是受光面（最亮），贴着底沿的 1~2 行是暗面，中间是云身。
    顶面最亮 + 云身压一档 + 底沿压两档，一共 4 个色阶，正好是这条尺度能读出来的上限；
    再多就成了渐变，像素风最忌这个。暗面跟着底沿走、不描整圈：描整圈云就成了一块贴纸。
    """
    key = (cw, ch, col, shade, seed)
    hit = _cloud_cache.get(key)
    if hit is not None:
        return hit
    rng = random.Random(seed)
    img = QImage(max(1, cw), max(1, ch), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    c0, cs = QColor(col), QColor(shade)
    body = _mixq(c0, cs, 0.55)     # 云身：比顶面压一档，白顶才立得起来
    low = cs                       # 底沿外的一行
    bot = cs.darker(104)           # 最底一行，压住云底

    def put(x: int, y: int, c: QColor) -> None:
        if 0 <= x < cw and 0 <= y < ch:
            img.setPixelColor(x, y, c)

    parts = 3 if cw >= 24 else (2 if cw >= 17 else 1)
    masks: list[tuple[int, int, set[tuple[int, int]]]] = []
    if parts == 1:
        masks.append((0, 0, _puff_mask(cw, ch, rng)))
    else:
        overlap = 0.28
        w0 = max(7, int(round(cw / (parts - overlap * (parts - 1)))))
        xs = [0]
        for _ in range(parts - 1):
            xs.append(int(round(xs[-1] + w0 * (1 - overlap))))
        xs[-1] = max(0, cw - w0)
        # 中间那团最高，两侧各矮一格。拱顶本身已经带起伏，再差两格就成了尖塔——
        # 宽云也不例外，宁可让三团一样高，也好过中间顶出一个山头。
        mid = len(xs) // 2
        for i, x0 in enumerate(xs):
            h = ch if i == mid else max(3, ch - 1)
            masks.append((x0, ch - h, _puff_mask(w0, h, rng)))
    cells: set[tuple[int, int]] = set()
    for x0, y0, m in masks:
        for (x, y) in m:
            cells.add((x0 + x, y0 + y))
    # 每一列自己的顶和底：并起来的云底沿是台阶状的，暗面得跟着它走，
    # 按整张图的底边画一条直线的话，云就又变成一块砖了。
    top: dict[int, int] = {}
    btm: dict[int, int] = {}
    for (x, y) in cells:
        if y < top.get(x, ch):
            top[x] = y
        if y > btm.get(x, -1):
            btm[x] = y
    deep = ch >= 8                  # 高一点的云才用两行暗面，矮云两行就占满了
    for (x, y) in cells:
        if y <= top[x] + 1:
            put(x, y, c0)
        elif y >= btm[x] - 1:
            put(x, y, bot if (deep and y == btm[x]) else low)
        else:
            put(x, y, body)
    for x in (0, cw - 1):                    # 两个底角削掉，不然是两块直角
        img.setPixelColor(x, ch - 1, Qt.GlobalColor.transparent)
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


def _round_corners(img: QImage) -> QImage:
    """把云外轮廓的外凸角削掉 1 像素，凹角不动。

    云是一块块方块拼起来的，直角在这个尺度上就是"刀切"的边。削掉一格外凸角，
    轮廓就带一点圆意——只削外凸的角，且只削 1px，不做圆角矩形。
    凹角千万别动：一动云的层次就塌进云身里，看着像被虫蛀了。

    只在 S 为偶数时调用：奇数倍率下 1px 落不到整数格上，削完反而撒成锯齿。
    """
    w, h = img.width(), img.height()
    solid = [[qAlpha(img.pixel(x, y)) > 0 for x in range(w)] for y in range(h)]
    out = img.copy()

    def empty(x: int, y: int) -> bool:
        return not (0 <= x < w and 0 <= y < h) or not solid[y][x]

    for y in range(h):
        for x in range(w):
            if not solid[y][x]:
                continue
            if ((empty(x - 1, y) and empty(x, y - 1))
                    or (empty(x + 1, y) and empty(x, y - 1))
                    or (empty(x - 1, y) and empty(x, y + 1))
                    or (empty(x + 1, y) and empty(x, y + 1))):
                out.setPixelColor(x, y, QColor(0, 0, 0, 0))
    return out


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
    every = 32 if tall else 45
    n_cloud = max(1, int(total / every * max(0.15, cloud_mul)))
    for i in range(n_cloud):
        # 体型分两档：多数是小云，约三分之一是整片积云。
        # 天上只有一种尺寸的云，看久了像一排贴纸；有了大小才有远近和层次。
        if rng.random() < 0.34:
            cw = rng.randint(24, 38) if tall else rng.randint(18, 28)
            ch = 9 if tall else 6
        else:
            cw = rng.randint(9, 14) if tall else rng.randint(7, 11)
            ch = 6 if tall else 4
        if sky_u < 6:
            ch = 3
        if ch + 2 > sky_u:
            ch = max(2, sky_u - 2)
        cw = max(5, min(cw, int(total * 0.5)))
        base = rng.uniform(0, total + cw)
        # 这朵云自己那一档快慢，再抖 ±8%：两朵同档的云也不会像被同一根绳拖着走。
        # 速度先由"像素/秒"折算回单位（画的时候按单位算、按像素落）。
        speed = (_CLOUD_PX_PER_SEC / s) * tiers[i % len(tiers)] * rng.uniform(0.92, 1.08)
        if cw >= 18:
            speed *= 0.6                # 大片积云走得慢：云越大，看着越沉
        cx = (base + secs * speed) % (total + cw) - cw
        y = iy + (1 + rng.randint(0, max(0, sky_u - ch - 3))) * s
        key = (cw, ch, cloud.name(), shade.name(), seed_day * 31 + i, s)
        img = _scaled_cache.get(key)
        if img is None:
            img = _cloud_img(cw, ch, cloud.name(), shade.name(),
                             seed_day * 31 + i).scaled(
                cw * s, ch * s, Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.FastTransformation)
            # 圆角放在缩放之后做：源图 1 像素就是一整格，削它等于削掉一整个单位，
            # 太狠；缩到屏幕像素再削，才是真的"1px 圆角"。
            if s % 2 == 0:
                img = _round_corners(img)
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
