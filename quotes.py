# -*- coding: utf-8 -*-
"""行情模块：腾讯 -> 新浪 -> 东方财富 -> akshare（兜底）。

规则：
  * 代码不存在 / 名称获取失败 -> ok=False, reason="未找到该代码"，绝不返回可成交价格；
  * 所有源都失败 -> ok=False, reason="行情获取失败，无法下单"；
  * 非交易时段用「最新收盘价」成交，明确标注并显示行情时间，不冒充实时。
"""
from __future__ import annotations

import datetime as dt
import json
import re

import requests

CN_TZ = dt.timezone(dt.timedelta(hours=8))
UA = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
}
SINA_HEADERS = {**UA, "Referer": "https://finance.sina.com.cn"}
EM_HEADERS = {**UA, "Referer": "https://quote.eastmoney.com/"}
TIMEOUT = 6

# 沪市 / 深市 / 北交所代码前缀
_SH_NUM = ("5", "6", "9", "11", "13", "51", "56", "58", "68")
_ETF_PREFIX = ("15", "16", "50", "51", "52", "56", "58")


def now_cn() -> dt.datetime:
    return dt.datetime.now(CN_TZ)


def today_str() -> str:
    return now_cn().strftime("%Y-%m-%d")


def market_prefix(symbol: str) -> str:
    s = str(symbol or "").strip()
    if s.startswith("4") or s.startswith("8"):
        return "bj"
    return "sh" if s.startswith(_SH_NUM) else "sz"


def is_etf(symbol: str) -> bool:
    return str(symbol or "").strip()[:2] in _ETF_PREFIX


def is_trading_time(now: dt.datetime | None = None) -> bool:
    """北京时间 周一~周五 09:30-11:30 / 13:00-15:00。"""
    n = now or now_cn()
    if n.weekday() >= 5:
        return False
    hm = n.hour * 60 + n.minute
    return (9 * 60 + 30) <= hm <= (11 * 60 + 30) or (13 * 60) <= hm <= (15 * 60)


def _f(a, i, d=0.0) -> float:
    try:
        return float(a[i])
    except (ValueError, TypeError, IndexError):
        return d


def _get(url: str, params=None, headers=None, encoding=None) -> str:
    r = requests.get(url, params=params, headers={**UA, **(headers or {})}, timeout=TIMEOUT)
    r.raise_for_status()
    if encoding:
        r.encoding = encoding
    return r.text


def _normalize(symbol, name, price, pre_close, pct, quote_time, source,
               close_price_mode=False) -> dict | None:
    """统一出口；价格/名称无效一律视为未取到行情。"""
    try:
        p = float(price)
        pre = float(pre_close or 0)
    except (TypeError, ValueError):
        return None
    nm = str(name or "").strip(" \"\t")
    if not nm or p <= 0:
        return None
    if pre <= 0:
        pre = p
    try:
        pct_v = float(pct)
    except (TypeError, ValueError):
        pct_v = (p / pre - 1) * 100 if pre else 0.0
    trading = is_trading_time()
    return {
        "ok": True, "symbol": str(symbol), "name": nm, "price": round(p, 4),
        "pre_close": round(pre, 4), "pct": round(pct_v, 2),
        "quote_time": str(quote_time or now_cn().strftime("%Y-%m-%d %H:%M:%S")),
        "source": source, "is_trading": trading,
        "close_price_mode": bool(close_price_mode or not trading),
        "reason": "",
    }


# --------------------------------------------------------------------------
def _q_tencent(symbol: str):
    """v_sz159516="51~名称~代码~现价~昨收~今开~...~时间~涨跌~涨跌幅~最高~最低~..."""
    try:
        txt = _get("https://qt.gtimg.cn/q=" + market_prefix(symbol) + str(symbol),
                   encoding="gbk")
    except Exception:
        return None, "error"
    if "pv_none_match" in txt or "=" not in txt:
        return None, "none"
    m = re.search(r'="([^"]+)"', txt)
    if not m:
        return None, "none"
    f = m.group(1).split("~")
    if len(f) < 34:
        return None, "none"
    nm, price, pre = f[1], _f(f, 3), _f(f, 4)
    t_raw = f[30] if len(f) > 30 else ""
    if re.fullmatch(r"\d{14}", t_raw or ""):
        qtime = f"{t_raw[0:4]}-{t_raw[4:6]}-{t_raw[6:8]} {t_raw[8:10]}:{t_raw[10:12]}:{t_raw[12:14]}"
    else:
        qtime = now_cn().strftime("%Y-%m-%d %H:%M:%S")
    close_mode = price <= 0 or not is_trading_time()
    if price <= 0:
        price = pre
    return _normalize(symbol, nm, price, pre, _f(f, 32), qtime, "腾讯", close_mode), "ok"


def _q_sina(symbol: str):
    """var hq_str_sz159516="名称,今开,昨收,现价,最高,最低,...,日期,时间,00";"""
    try:
        txt = _get("https://hq.sinajs.cn/list=" + market_prefix(symbol) + str(symbol),
                   headers=SINA_HEADERS, encoding="gbk")
    except Exception:
        return None, "error"
    if "pv_none_match" in txt or '="' not in txt:
        return None, "none"
    m = re.search(r'="([^"]*)"', txt)
    if not m:
        return None, "none"
    f = m.group(1).split(",")
    if len(f) < 32 or not f[0]:
        return None, "none"
    nm, pre, price = f[0], _f(f, 2), _f(f, 3)
    qtime = f"{f[30]} {f[31]}" if len(f) > 31 and f[30] else now_cn().strftime("%Y-%m-%d %H:%M:%S")
    close_mode = price <= 0 or not is_trading_time()
    if price <= 0:
        price = pre
    pct = (price / pre - 1) * 100 if pre else 0.0
    return _normalize(symbol, nm, price, pre, pct, qtime, "新浪", close_mode), "ok"


def _q_eastmoney(symbol: str):
    """push2 快照；f43 现价、f60 昨收、f59 小数位、f58 名称。"""
    try:
        txt = _get("https://push2.eastmoney.com/api/qt/stock/get",
                   params={"secid": ("1." if market_prefix(symbol) == "sh" else "0.") + str(symbol),
                           "fields": "f43,f57,f58,f59,f60,f169,f170"},
                   headers=EM_HEADERS)
        d = (json.loads(txt) or {}).get("data") or {}
    except Exception:
        return None, "error"
    if not d or not d.get("f58"):
        return None, "none"
    try:
        dec = int(d.get("f59") or 2)
        scale = 10 ** dec if 0 <= dec <= 4 else 100
    except (TypeError, ValueError):
        scale = 100
    price = float(d.get("f43") or 0) / scale
    pre = float(d.get("f60") or 0) / scale
    close_mode = price <= 0 or not is_trading_time()
    if price <= 0:
        price = pre
    pct = float(d.get("f170") or 0) / 100 if d.get("f170") is not None else (price / pre - 1) * 100
    return _normalize(symbol, d.get("f58"), price, pre, pct,
                      now_cn().strftime("%Y-%m-%d %H:%M:%S"), "东方财富", close_mode), "ok"


def _q_akshare(symbol: str):
    """akshare 兜底：单标的五档快照（stock_bid_ask_em）+ 名称（stock_individual_info_em）。"""
    try:
        import akshare as ak
    except Exception:
        return None, "error"
    name, price, pre = "", 0.0, 0.0
    try:
        df = ak.stock_bid_ask_em(symbol=str(symbol))
        if df is not None and not df.empty:
            kv = dict(zip(df.iloc[:, 0].astype(str), df.iloc[:, 1]))
            price = float(kv.get("最新价") or kv.get("f43") or 0)
            pre = float(kv.get("昨收") or kv.get("f60") or 0)
    except Exception:
        pass
    try:
        info = ak.stock_individual_info_em(symbol=str(symbol))
        if info is not None and not info.empty:
            kv = dict(zip(info.iloc[:, 0].astype(str), info.iloc[:, 1].astype(str)))
            name = kv.get("股票简称", "") or kv.get("证券简称", "")
    except Exception:
        pass
    if not name:
        try:
            etf = ak.fund_etf_spot_em()
            hit = etf[etf["代码"].astype(str) == str(symbol)]
            if not hit.empty:
                r = hit.iloc[0]
                name = str(r.get("名称", ""))
                price = float(r.get("最新价") or 0) or price
                pre = float(r.get("昨收价") or r.get("开盘价") or 0) or pre
        except Exception:
            pass
    close_mode = price <= 0 or not is_trading_time()
    if price <= 0:
        price = pre
    pct = (price / pre - 1) * 100 if pre else 0.0
    q = _normalize(symbol, name, price, pre, pct,
                   now_cn().strftime("%Y-%m-%d %H:%M:%S"), "akshare", close_mode)
    return (q, "ok") if q else (None, "none")


_SOURCES = (_q_tencent, _q_sina, _q_eastmoney, _q_akshare)


def get_quote(symbol: str) -> dict:
    """返回统一行情 dict；失败时 ok=False 且 reason 明确。"""
    s = str(symbol or "").strip()
    if not re.fullmatch(r"\d{6}", s):
        return {"ok": False, "reason": "请输入6位代码", "symbol": s}
    none_hits, primary_none = 0, False
    for i, fn in enumerate(_SOURCES):
        try:
            q, status = fn(s)
        except Exception:
            continue
        if q and q.get("ok"):
            return q
        if status == "none":
            none_hits += 1
            if i == 0:      # 主源（腾讯）明确判定无此代码
                primary_none = True
    # 主源确认无匹配，或多个源都确认无匹配 -> 代码不存在；否则算行情链路失败
    reason = "未找到该代码" if (primary_none or none_hits >= 2) else "行情获取失败，无法下单"
    return {"ok": False, "reason": reason, "symbol": s, "name": "", "price": 0.0}


def probe_sources() -> str:
    """启动时探测主/备行情源，返回可写入日志的单行结论（不改数据）。"""
    out = []
    for fn in _SOURCES[:3]:        # HTTP 源实测；akshare 只检查安装，避免拖慢首屏
        try:
            q, status = fn("159516")
            out.append(f"{fn.__name__.replace('_q_', '')}={'可用' if q and q.get('ok') else status}")
        except Exception as exc:
            out.append(f"{fn.__name__.replace('_q_', '')}=异常({str(exc)[:40]})")
    try:
        import akshare  # noqa: F401
        out.append("akshare=已安装(兜底)")
    except Exception:
        out.append("akshare=未安装(兜底不可用)")
    return "行情源探测: " + " / ".join(out) + f" | 交易时段={'是' if is_trading_time() else '否'}"
