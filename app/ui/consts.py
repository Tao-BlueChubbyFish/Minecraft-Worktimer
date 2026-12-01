"""窗口尺寸档位。

单独放一个文件，是为了让 app/ui 下的小模块能用到，而不用反过来依赖窗口本体
（那会形成互相导入）。app/widget.py 仍然把它们转发出去，老的 import 照旧有效。
"""
from __future__ import annotations

# 四档窗口尺寸：单位数是"逻辑布局"，S 是整数倍像素，所以切档永远是重绘而不是拉伸。
# mini 只留一条进度条（无标题、无大数字、无每日一句），鼠标移上来才在右上角浮出菜单键。
# small 走紧凑布局（无标签、无底栏），standard / large 共用完整布局，large 多一档像素。
TIERS: dict[str, dict] = {
    "mini":     {"label": "迷你", "w": 216, "h": 34, "compact": True,  "mini": True,  "s_add": 0},
    "small":    {"label": "小", "w": 168, "h": 56, "compact": True,  "s_add": 0},
    "standard": {"label": "标准", "w": 216, "h": 103, "compact": False, "s_add": 0},
    "large":    {"label": "大", "w": 216, "h": 103, "compact": False, "s_add": 1},
}
TIER_ORDER = ("mini", "small", "standard", "large")
