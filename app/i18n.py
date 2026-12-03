"""界面文案的中英对照。

用法：`t("距离下班")`；带数字的写成模板 `t("累计加班（{x}）", x="3 小时")`。
表里查不到就原样返回中文——所以翻译可以一层层补，不会因为漏一句就崩。

为什么用中文原文当键，而不是 `menu.settings` 这种键名：
* 改一处文案不用同时改两个文件；
* 漏翻的地方在界面上仍然可读（中文），不会变成 `menu.settings`；
* 表本身就是"哪些句子出现过"的清单，搜中文就能找到对应英文。
"""
from __future__ import annotations

LANG_ZH = "zh"
LANG_EN = "en"

_lang = LANG_ZH

_EN: dict[str, str] = {
    # ---------------------------------------------------------- 右键菜单
    "工作时长设置…": "Work hours…",
    "今天就到这（收工）": "Call it a day",
    "重置当日计时": "Reset today",
    "牛马日常": "Records",
    "今日结算…": "Today…",
    "本周工作时长…": "This week…",
    "吐槽两句…": "Add a note…",
    "累计加班（{x}）": "Overtime total ({x})",
    "窗口尺寸": "Window size",
    "大": "Large",
    "标准": "Standard",
    "小": "Small",
    "迷你": "Mini",
    "外观": "Looks",
    "每日一句": "Daily quote",
    "倒计时到秒": "Show seconds",
    "云朵": "Clouds",
    "下落物：{x}": "Falling bits: {x}",
    "开": "on",
    "关": "off",
    "帧率": "Frame rate",
    "高": "High",
    "中": "Medium",
    "低（省电）": "Low (saves power)",
    "音效（下班、里程碑各一声）": "Sound (clock-out, milestones)",
    "　试听一下": "  Preview",
    "系统": "System",
    "鼠标穿透（{x} 秒）": "Click-through ({x}s)",
    "贴边吸附": "Snap to edges",
    "开机自启：{x}": "Start with Windows: {x}",
    "语言：{x}": "Language: {x}",
    "中文": "Chinese",
    "English": "English",
    "关于…": "About…",
    "退出": "Quit",

    "程序已经在运行了，看右下角托盘。": "Already running — check the tray icon.",

    # ---------------------------------------------------------- 托盘
    "MC 工时牌 · 今天已收工": "MC Work Timer · done for today",
    "MC 工时牌 · 今日已加班 {x}": "MC Work Timer · {x} overtime",
    "MC 工时牌 · 午休中，还有 {x}": "MC Work Timer · lunch, {x} left",
    "MC 工时牌 · 今天休息": "MC Work Timer · day off",
    "MC 工时牌 {v} · 还没设置今天的上班时间": "MC Work Timer {v} · start time not set",
    "MC 工时牌 {v} · 距离上班 {x}": "MC Work Timer {v} · {x} until work",
    "MC 工时牌 {v} · 距离下班 {x}": "MC Work Timer {v} · {x} until clock-out",
    "MC 工时牌": "MC Work Timer",
    "MC 工时牌 {v}": "MC Work Timer {v}",
    "雪": "Snow",
    "雨": "Rain",
    "落叶": "Leaves",
    "无": "None",
    "已最小化到托盘，计时继续运行。点击托盘图标可以恢复窗口。":
        "Minimized to tray. The timer keeps running — click the icon to bring the window back.",

    "已经记了 {x} {u}": "{x} {u} logged",
    "累计 {x} 小时了": "{x}h in total",
    "午休 {x}-{y}": "Lunch {x}-{y}",

    # ---------------------------------------------------------- 主界面
    "工作计时": "Work timer",
    "今天不用上班": "No work today",
    "休息日": "Day off",
    "周末愉快": "Enjoy the weekend",
    "还没登记今天的上班时间": "Today's start time isn't set",
    "还没设置上班时间": "Set start time",
    "未设置": "Not set",
    "点右上角按钮 或 右键菜单设置": "Use the corner button or right-click to set",
    "先把饭吃了": "Lunch first",
    "休息中": "On break",
    "还有 {x}": "{x} left",
    "加班 {x}": "{x} overtime",
    "距上班 {x}": "{x} to start",
    "收工": "Done",
    "下班 {x}": "Off at {x}",
    "今天干了": "Worked today",
    "下班 {x} · 明天见": "Off at {x} · see you tomorrow",
    "到点了": "Time's up",
    "加班中": "Overtime",
    "下班 {x} · 早点回家": "Off at {x} · go home soon",
    "距离上班": "Until work",
    "距离下班": "Until off",
    "上班 {x} · 下班 {y}": "Start {x} · off {y}",
    "小时": "h",
    "分钟": "m",
    "秒": "s",

    # ---------------------------------------------------------- 时间量词
    "{h} 小时 {m} 分钟": "{h}h {m}m",
    "{h} 小时": "{h}h",
    "{m} 分钟": "{m}m",

    # ---------------------------------------------------------- 木牌 / 选择
    "回家": "Home",
    "再干会儿": "Stay",
    "还加班吗": "Staying late?",
    "今天几点开始上班？": "What time did you start today?",
    "天气取自 {x}": "Weather from {x}",
    "已从 {x} 备份恢复": "Restored from {x} backup",
    "打开数据文件夹": "Open data folder",
    "打开备份文件夹": "Open backup folder",
    "已识别：{x}": "Found: {x}",
    "查不到这个地名，换成英文或加「市」": "Not found. Try the English name",
    "连不上天气服务，先保存也行": "Weather service unreachable. You can still save",
    "查询中…": "Checking…",
    "填城市名。中文查不到就换英文，如 Tokyo": "City name. If Chinese fails, use English, e.g. Tokyo",

    # ---------------------------------------------------------- 对话框：公共
    "设置上班时间": "Start time",
    "确认操作": "Confirm",
    "关于": "About",
    "累计加班": "Overtime",
    "今日结算": "Today",
    "一周": "Week",
    "吐槽两句": "Add a note",
    "设置": "Settings",
    "取消": "Cancel",
    "确定": "OK",
    "保存": "Save",
    "关闭": "Close",
    "更新": "Update",
    "检查更新": "Check",
    "复制版本号": "Copy",
    "清空累计": "Clear total",
    "打开文件夹": "Open folder",
    "重试": "Retry",
    "现在": "Now",

    # ---------------------------------------------------------- 首次弹窗
    "以后每天用这个时间，不再问我": "Use this time every day, don't ask again",
    "改下班时间 / 午休 / 休息日…": "Off time / lunch / days…",
    "真实天气": "Live weather",
    "地点": "City",
    "填到市就行。软件会按你填的地址改变天气。":
        "City is enough — weather follows it.",
    "比如 杭州": "e.g. Hangzhou",
    "扣 {x} 分钟午休": "{x}-min lunch",
    "不扣午休": "No lunch break",

    "MC 工时牌 {v}（{x}）": "MC Work Timer {v} ({x})",
    "清空今天的上班时间与加班记录？": "Clear today's start time and overtime?",
    "真实天气没设上：{x}": "Live weather didn't stick: {x}",
    "还没填地点": "No city given yet",
    "连不上天气服务": "Can't reach the weather service",
    "没找到「{x}」这个地方": "Couldn't find \"{x}\"",
    "天气数据格式不对": "Unexpected weather data",

    # ---------------------------------------------------------- 关于 / 更新
    "开发预览版": "Dev preview",
    "累计加班 {x}": "Overtime {x}",
    "已复制到剪贴板": "Copied to clipboard",
    "陪你数完今天，就下班。": "Count today down together, then go home.",
    "检查中…": "Checking…",
    "下载中…": "Downloading…",
    "下载中 {x}": "Downloading {x}",
    "下载中 {pct}%（{mb} MB）": "Downloading {pct}% ({mb} MB)",
    "有新版本 {x}": "New version {x}",
    "已是最新 {x}": "Up to date {x}",
    "已下好 {x}": "Saved {x}",
    "连不上，蓝奏云下载（密码 {x}）": "No connection · Lanzou (code {x})",
    "去蓝奏云": "Lanzou",
    "蓝奏云": "Lanzou",
    "蓝奏云更快，提取码 {x}": "Lanzou is faster · code {x}",
    "蓝奏云更快": "Lanzou is faster",
    "关掉我，双击新的那个；设置和记录都还在":
        "Close me, then run the new one — settings and records stay",
    "已取消下载": "Download cancelled",
    "下载慢的话点「取消」，改走蓝奏云": "Slow? Cancel and use Lanzou instead",

    "这个文件夹写不进去，请手动下载": "Can't write to that folder — download manually",
    "写文件失败，看看磁盘还剩多少": "Write failed — check free disk space",
    "下载中断了，网络不太稳": "Download cut off — connection is unstable",
    "文件不完整，没下全": "File incomplete — didn't finish",

    # ---------------------------------------------------------- 累计 / 结算 / 一周
    "清空累计加班": "Clear overtime",
    "确定清空全部累计加班记录？": "Clear all accumulated overtime?",
    "累计加班总时长": "Total overtime",
    "累计记录": "Days logged",
    "单日最高": "Best day",
    "今日加班": "Today's overtime",
    "累计": "Total",
    "共 {x}": "{x} in total",
    "到岗": "Clock-in",
    "还没登记": "Not logged",
    "在岗时段": "On site",
    "有效工时": "Effective",
    "常在": "Usually",
    "{x} 前后到岗": "around {x}",
    "今天多干了不少，早点睡": "Long day — get some sleep",
    "加了会儿，不算多": "A little overtime",
    "比昨天早走，挺好": "Left earlier than yesterday",
    "比昨天晚走，明天早点": "Later than yesterday — ease up tomorrow",
    "今天没吃亏": "Nothing lost today",
    "吐槽：{x}": "Note: {x}",
    "本周": "This week",
    "和上周差不多": "About the same as last week",
    "比上周多 {x}": "{x} more than last week",
    "比上周少 {x}": "{x} less than last week",
    "亮色 = 超出标准工时": "Bright = over standard hours",

    "烦心事都写在这里，本宝宝帮你记住！": "Everything that bugs you goes here — I'll remember it.",
    "今天谁惹你了？写两句，别憋着。": "Who annoyed you today? Write it down, don't hold it in.",
    "骂吧，写完就放下。": "Let it out. Once it's written, put it down.",
    "不写名字也行，反正它不会告状。": "No names needed — it won't tell.",
    "今天有什么想吐槽的？": "Anything you want to get off your chest today?",
    "写下来就存住了，明天再看也不迟。": "Write it down and it stays — no rush to read it.",

    # ---------------------------------------------------------- 设置窗
    "上班时间": "Start",
    "下班时间": "Off",
    "午休开始": "Lunch",
    "午休多长": "Break",
    "上班日": "Days",
    "上班和下班一样，先改一个": "Start and off are the same — change one",
    "下班早于上班，会当成跨夜": "Off before start — counted as overnight",
    "在岗 {x}（含午休） · 有效 {y}": "On site {x} (incl. lunch) · effective {y}",
    "至少留一天上班": "Keep at least one work day",
    "点亮=上班，灰=休息（点一下切换）": "Lit = work, gray = off (click to toggle)",
}

# 一 二 三 四 五 六 日 → Mo Tu We Th Fr Sa Su
# 英文必须两位：首字母里周二/周四都是 T、周六/周日都是 S，七格里分不出是哪天
_DAY_ZH = ("一", "二", "三", "四", "五", "六", "日")
_DAY_EN = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")


_WEEK_ZH = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
_WEEK_EN = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def week_names() -> tuple[str, ...]:
    """周一到周日。英文用三字母缩写，中文那套是"周一"这种带着"周"字的写法。"""
    return _WEEK_EN if _lang == LANG_EN else _WEEK_ZH


def day_word(n: int) -> str:
    """天数的量词：中文一律"天"，英文按单复数。写 `1 days` 比不写还难看。"""
    if _lang != LANG_EN:
        return "天"
    return "day" if int(n) == 1 else "days"


def day_chars() -> tuple[str, ...]:
    """休息日小格子里那七个字。英文取前两位（Mo/Tu/…），七格排得下，也不会有两个 T。"""
    return _DAY_EN if _lang == LANG_EN else _DAY_ZH

def language() -> str:
    return _lang


def set_language(lang: str) -> None:
    global _lang
    _lang = LANG_EN if str(lang).lower().startswith("en") else LANG_ZH


def t(text: str, **kw) -> str:
    """按当前语言取文案；查不到就返回原文（漏翻的句子仍是可读的中文）。"""
    out = _EN.get(text, text) if _lang == LANG_EN else text
    return out.format(**kw) if kw else out
