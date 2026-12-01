"""游戏台词的**官方英文原文**对照表。

中文池 `quotes.GAME_QUOTES` 里那些台词，英文界面不该是我自己翻译的——
玩家看到「旅行者」的东西，就该看到官方那句英文。所以这里按
`中文原文 → 官方英文原文` 一条条对，只收**核对过的**。

收录规矩（别放宽）：
* 只收能查到官方英文原文（游戏内语音 / 官方字幕 / 官方 Wiki 转写）的；
* 一句不改：标点、省略号、大小写都照原文；
* 一条中文只对一句英文。

**长度上限**（2026-11-28 实测）：每日一句只有一行，可用宽 208 单位、
字号自动缩的下限是 8，于是英文约 **45 字符**、中文约 **24 字** 是能完整显示的上限。
米哈游官方英文语音普遍 60~150 字符，收进来只会被裁成半截，所以**长的宁可不收**——
池子小是对的，别为了凑数往里塞长句。要收长句，得先让底栏支持折行。

没收录但中文池里还留着的，都是超长或查不到官方出处的（池子里标着「压缩」的那批
本来就是改写，没有官方对应）。

逐条核过的在下面注明出处（角色 · 语音条目），方便以后再查。
新核到一条就往 `ZH_TO_EN` 里加一条，别的不用改。
"""
from __future__ import annotations

ZH_TO_EN: dict[str, str] = {
    # ---------------------------------------------------------- 原神
    # 钟离 · Chat: Journeys
    "旅程总有一天会迎来终点，不必匆忙":
        "Every journey has its final day. Don't rush.",
    # 宵宫 · Chat: Fireworks
    "烟花易逝，人情长存":
        "Fireworks are for now, but friends are forever.",
    # 甘雨 · 元素爆发
    "这项工作，该划掉了":
        "This is long overdue.",

    # ---------------------------------------------------------- 崩坏：星穹铁道
    # 官方标语（立绘角标 / 官网），非角色语音
    "愿此行，终抵群星":
        "May This Journey Lead Us Starward",
    # 流萤 · 2.2 剧情告别
    "飞萤扑火，向死而生":
        "Like fireflies to a flame... Life begets death!",
    # 砂金 · 终结技
    "一无所有？或者，赢下所有！":
        "Bust? Or maybe I'll take it all!",
    # 流萤 · 战技「完全燃烧」
    "我将，点燃星海":
        "I shall... set the seas ablaze!",

    # ---------------------------------------------------------- 崩坏3
    # 官方宣传语（官网 / 六周年壁纸上的英文那句）
    "为世界上所有的美好而战！":
        "Fight for all that is beautiful in the world.",

    # ---------------------------------------------------------- 绝区零
    # 安东·伊万诺夫 · 角色介绍首句
    "有搞不定的活儿？让我来！":
        "Got a job you can't handle? Leave it to me!",
    # 普罗米娅 · 代理人档案（Promeia，非 Pulchra）
    "死亡不是我的敌人，它是我的救赎":
        "Death isn't my enemy, it's... my salvation.",
}


def english_of(chinese_pool) -> tuple[str, ...]:
    """按中文池的顺序取官方英文，重复的只留一次。

    传进来的 `chinese_pool` 用来定顺序和过滤：中文池里删掉哪条，
    英文这边自然就跟着没了，两边不会走散。
    """
    out: list[str] = []
    seen: set[str] = set()
    for zh in chinese_pool:
        en = ZH_TO_EN.get(zh)
        if en and en not in seen:
            seen.add(en)
            out.append(en)
    return tuple(out)
