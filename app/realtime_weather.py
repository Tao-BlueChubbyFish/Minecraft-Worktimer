"""真实天气：地名 → 经纬度 → 当天天气与气温。

只做一件事：把「用户填的城市」换成本项目那六种天气之一，外加一个气温。
取不到就什么都不改，上层继续用 weather.py 那套按日期播种的随机天气——
天气是氛围，不是核心功能，不能因为它连不上网就把程序卡住。

用的是 Open-Meteo：免费、不用注册 key。代价是国内访问不算快，
所以整个流程必须是异步的，界面先出来，天气晚几秒换过去。
"""
from __future__ import annotations

import json

from PySide6.QtCore import QObject, Signal, QUrl
from PySide6.QtNetwork import (QNetworkAccessManager, QNetworkProxyFactory,
                               QNetworkReply, QNetworkRequest)

from . import i18n, weather

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# 地名用哪种文字，就用哪套索引去查。
# 接口的 `language` 参数**不是"返回什么语言"**，而是"拿哪套名字索引匹配"：
# 传 zh 时西里尔、阿拉伯、泰文一律查不到，反过来传 ru 又查不到汉字。
# 所以按输入的首个非拉丁字符判断该传哪个。
_SCRIPT_LANG = (
    (0x0400, 0x04FF, "ru"),      # 西里尔：Москва
    (0x0600, 0x06FF, "ar"),      # 阿拉伯：القاهرة
    (0x0E00, 0x0E7F, "th"),      # 泰文：กรุงเทพ
    (0xAC00, 0xD7AF, "ko"),      # 谚文：서울（索引里没有，照样查不到，如实失败）
    (0x3040, 0x30FF, "ja"),      # 假名：とうきょう（同上，索引不认假名）
)


def _lang_for(place: str) -> str:
    """按输入文字的字符集挑索引语言。

    汉字走 zh；拉丁字母跟着界面语言走（en 界面用 en，返回的地名是英文，
    不然用户在英文界面填 Hangzhou、回来显示「浙江 杭州」）。两条索引都收
    拉丁写法，实测 Hangzhou / München 在 zh 和 en 下都能查到。
    """
    for ch in place:
        cp = ord(ch)
        for lo, hi, lang in _SCRIPT_LANG:
            if lo <= cp <= hi:
                return lang
    return "en" if i18n.language() == i18n.LANG_EN else "zh"

# WMO 天气代码 → 本项目的六档。
# 本项目只认「晴 / 阴 / 小雨 / 大雨 / 小雪 / 大雪」，所以要把几十个代码压成六档。
# 压的原则：看体感，不看术语——毛毛雨和阵雨对画面来说都是"在下雨"。
_CODE = {
    0: weather.CLEAR,
    1: weather.CLOUDY, 2: weather.CLOUDY, 3: weather.CLOUDY,
    45: weather.CLOUDY, 48: weather.CLOUDY,          # 雾：天色压着，当阴天
    51: weather.RAIN, 53: weather.RAIN, 55: weather.RAIN,
    56: weather.RAIN, 57: weather.RAIN,              # 冻雨也算雨
    61: weather.RAIN, 63: weather.RAIN, 65: weather.DOWNPOUR,
    66: weather.RAIN, 67: weather.DOWNPOUR,
    71: weather.SNOW, 73: weather.SNOW, 77: weather.SNOW,
    75: weather.BLIZZARD,
    80: weather.RAIN, 81: weather.RAIN, 82: weather.DOWNPOUR,
    85: weather.SNOW, 86: weather.BLIZZARD,
    95: weather.DOWNPOUR, 96: weather.DOWNPOUR, 99: weather.DOWNPOUR,
}


class WeatherFetcher(QObject):
    """查一次真实天气。用完就丢，不要复用同一个实例查两地。

    done(code, temp, shown)  code 是 weather.py 里的那六种之一；
                             shown 是服务返回的地名（"浙江 杭州"），
                             用来在顶栏提示"天气取自哪儿"，让认错的地方露出来
    failed(code, place)      code 是给程序判断的（noplace / network / notfound /
                             baddata），句子由界面按当前语言拼

    地名支持范围（2026-11-30 实测，接口背后是 GeoNames，按文字选索引）：
    拉丁字母（含 `ü` `ó` 这类变音符）、汉字、西里尔、阿拉伯、泰文都能查；
    假名与谚文查不到（索引里没有这两种写法）。中文译名覆盖率不全，
    写英文或拼音最稳。**不支持"省+市"复合地址**。
    """

    done = Signal(str, float, str)
    located = Signal(str)      # 只要地名这一跳的结果（设置窗边填边验用）
    failed = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._nam = None
        self._place = ""
        self._shown = ""
        self._geo_only = False

    def start(self, place: str, geo_only: bool = False) -> None:
        """geo_only=True 时查到地名就发 located 并停下。

        设置窗要边填边验，只需要"认不认这个地名"；预报那一跳既慢（两个请求），
        又可能在预报接口抽风时把好地名判成网络错误，所以不能拿它来验。
        """
        self._geo_only = geo_only
        self._place = (place or "").strip()
        if not self._place:
            self.failed.emit("noplace", "")
            return
        if self._nam is None:
            # 用户机器上常有加速工具，它们改的是系统代理，Qt 跟着走更稳
            QNetworkProxyFactory.setUseSystemConfiguration(True)
            self._nam = QNetworkAccessManager(self)
        # 地名按原样发（UTF-8 百分号编码），索引按文字选，见 _lang_for。
        # 已知边界（2026-11-30 实测）：
        # * 中文译名覆盖面不全——「东京」只命中江苏/浙江两个同名小村，
        #   「大阪」「首尔」「纽约」直接查不到，「伦敦」会落到加拿大安大略；
        # * 写成英文/拼音最稳（Tokyo / Osaka / Seoul / London / New York）；
        # * 不支持"省+市"这种复合地址：「浙江嘉兴」「浙江省嘉兴市」都是 0 结果，
        #   接口只认单个地名，要求用户填详细地址反而更容易什么都查不到。
        self._get(GEO_URL, {
            "name": self._place, "count": 1,
            "language": _lang_for(self._place), "format": "json",
        }, self._on_geo)

    # ------------------------------------------------------------------
    def _get(self, base: str, params: dict, handler) -> None:
        query = "&".join("%s=%s" % (k, QUrl.toPercentEncoding(str(v)).data().decode())
                         for k, v in params.items())
        req = QNetworkRequest(QUrl(base + "?" + query))
        req.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                         QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        req.setTransferTimeout(12000)
        reply = self._nam.get(req)
        reply.finished.connect(lambda r=reply: handler(r))

    def _read(self, reply):
        """读走 body 并回收 reply；返回 (是否成功, 解析后的字典)。"""
        ok = reply.error() == QNetworkReply.NetworkError.NoError
        body = bytes(reply.readAll()).decode("utf-8", "replace") if ok else ""
        reply.deleteLater()
        if not ok or not body.strip():
            return False, {}
        try:
            return True, json.loads(body)
        except Exception:
            return False, {}

    def _on_geo(self, reply) -> None:
        ok, data = self._read(reply)
        if not ok:
            self.failed.emit("network", "")
            return
        rows = data.get("results") or []
        if not rows:
            self.failed.emit("notfound", self._place)
            return
        row = rows[0]
        try:
            lat = float(row["latitude"])
            lon = float(row["longitude"])
        except Exception:
            self.failed.emit("notfound", self._place)
            return
        # 记住服务认的是哪个地方："浙江 杭州"。用户填「伦敦」时它会是
        # 「安大略 伦敦」，顶栏那句话就是唯一能让人发现认错的机会。
        name = str(row.get("name") or self._place)
        admin = str(row.get("admin1") or "")
        self._shown = name if (not admin or admin == name) else "%s %s" % (admin, name)

        if self._geo_only:             # 只验地名，不再问天气
            self.located.emit(self._shown)
            return

        self._get(FORECAST_URL, {
            "latitude": lat, "longitude": lon,
            "current": "temperature_2m,weather_code",
            "timezone": "auto",
        }, self._on_forecast)

    def _on_forecast(self, reply) -> None:
        ok, data = self._read(reply)
        if not ok:
            self.failed.emit("network", "")
            return
        cur = data.get("current") or {}
        try:
            code = int(cur.get("weather_code"))
            temp = float(cur.get("temperature_2m"))
        except Exception:
            self.failed.emit("baddata", "")
            return
        self.done.emit(_CODE.get(code, weather.CLOUDY), temp, self._shown)
