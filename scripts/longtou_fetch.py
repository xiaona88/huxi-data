# 取指数日线（含成交额），供龙头启动研究对账用。只取公开行情。
import json, urllib.request, datetime
def get(u, ref):
    r = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0", "Referer": ref})
    return urllib.request.urlopen(r, timeout=30).read().decode("utf-8", "ignore")
idx = {"上证": "1.000001", "深成": "0.399001", "创业板指": "0.399006", "科创50": "1.000688", "沪深300": "1.000300", "上证50": "1.000016", "中证1000": "1.000852"}
sina = {"上证": "sh000001", "深成": "sz399001", "创业板指": "sz399006", "科创50": "sh000688", "沪深300": "sh000300", "上证50": "sh000016", "中证1000": "sh000852"}
out = {"at": datetime.datetime.utcnow().isoformat(), "data": {}, "err": {}}
for k, s in idx.items():
    try:
        u = ("https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=%s&fields1=f1,f2,f3,f4,f5,f6"
             "&fields2=f51,f52,f53,f54,f55,f56,f57&klt=101&fqt=0&beg=20100101&end=20261231" % s)
        j = json.loads(get(u, "https://quote.eastmoney.com/"))
        rows = []
        for line in j["data"]["klines"]:
            d, o, c, h, l, v, a = line.split(",")
            rows.append([d, float(o), float(c), float(h), float(l), float(v), float(a)])
        out["data"][k] = {"src": "eastmoney", "cols": ["day", "open", "close", "high", "low", "vol", "amount"], "rows": rows}
    except Exception as e:
        out["err"][k] = "em:" + repr(e)
        try:
            u = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol=%s&scale=240&datalen=4500" % sina[k]
            j = json.loads(get(u, "https://finance.sina.com.cn/"))
            rows = [[x["day"], float(x["open"]), float(x["close"]), float(x["high"]), float(x["low"]), float(x["volume"]), None] for x in j]
            out["data"][k] = {"src": "sina", "cols": ["day", "open", "close", "high", "low", "vol", "amount"], "rows": rows}
        except Exception as e2:
            out["err"][k] += " | sina:" + repr(e2)
import os; os.makedirs("data/longtou", exist_ok=True)
json.dump(out, open("data/longtou/index_daily.json", "w"), ensure_ascii=False)
