"""美股最新一笔报价（含盘前/盘后/2026-12-06起的纳斯达克夜盘）。只作参考，不进③级规则的输入。
先试纳斯达克官网接口，失败再试新浪 gb_；两个都把原始字段存下来，首轮上线后核对字段含义。"""
import json, urllib.request

def _get(u, ref, enc="utf-8"):
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                                             "Accept": "application/json, text/plain, */*", "Referer": ref})
    return urllib.request.urlopen(req, timeout=15).read().decode(enc, "ignore")

def _num(s):
    try: return float(str(s).replace("$", "").replace(",", "").replace("%", "").replace("+", ""))
    except Exception: return None

def nasdaq(sym, asset="stocks"):
    j = json.loads(_get(f"https://api.nasdaq.com/api/quote/{sym}/info?assetclass={asset}", "https://www.nasdaq.com/"))
    d = j.get("data") or {}
    p = d.get("primaryData") or {}
    s = d.get("secondaryData") or {}
    return {"src": "nasdaq", "price": _num(p.get("lastSalePrice")), "pct": _num(p.get("percentageChange")),
            "time": p.get("lastTradeTimestamp"), "market_status": d.get("marketStatus"),
            "secondary": {"price": _num(s.get("lastSalePrice")), "pct": _num(s.get("percentageChange")),
                          "time": s.get("lastTradeTimestamp")} if s else None}

def sina(sym):
    t = _get(f"https://hq.sinajs.cn/list=gb_{sym.lower()}", "https://finance.sina.com.cn/", "gbk")
    f = t.split('"')[1].split(",")
    r = {"src": "sina", "price": _num(f[1]), "pct": _num(f[2]), "time": f[3]}
    if len(f) > 24:   # 21~24 一般是盘前盘后价、涨跌幅、涨跌额、时间（待首轮核对）
        r["ext"] = {"price": _num(f[21]), "pct": _num(f[22]), "time": f[24]}
    r["raw"] = f[:30]
    return r

def latest(sym, asset="stocks"):
    errs = []
    for fn in (lambda: nasdaq(sym, asset), lambda: sina(sym)):
        try:
            r = fn()
            if r.get("price"): return r
            errs.append(f"{r.get('src')}:empty")
        except Exception as e:
            errs.append(repr(e)[:80])
    return {"err": "; ".join(errs)}

US_NIGHT = {"NVDA": "stocks", "QQQ": "etf", "SOXX": "etf"}
NOTE = ("纳斯达克夜盘（美东21:00~4:00，冬令时=北京10:00~17:00）自2026-12-06起；"
        "隔夜成交只占全天约1%，价格只当参考，不当信号；③级规则'美股只决定开盘'按旧制度测得，12-07后待重测")
