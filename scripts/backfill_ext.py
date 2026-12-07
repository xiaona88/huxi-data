"""补历史数据（一次性，手动触发）：融资、宽基ETF日线、官方指数日线、30分钟K线、大盘主力资金流、涨停池。
写到 data/ext/。只用公开接口，失败的项写进 data/ext/_log.txt，不影响其他项。
用法：GitHub Actions 里 workflow_dispatch 触发 backfill_ext.yml；本地也可 python3 scripts/backfill_ext.py"""
import json, os, urllib.request, datetime, time, csv

OUT = "data/ext"
os.makedirs(OUT, exist_ok=True)
LOG = open(f"{OUT}/_log.txt", "a", encoding="utf-8")
H = {"User-Agent": "Mozilla/5.0", "Referer": "https://quote.eastmoney.com/"}
BJ = datetime.timezone(datetime.timedelta(hours=8))


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    LOG.write(s + "\n")


def get(u, ref=None, tries=3):
    h = dict(H)
    if ref:
        h["Referer"] = ref
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=30).read().decode("utf-8", "replace")
        except Exception as e:
            err = e
            time.sleep(2 + 2 * i)
    raise err


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    log("wrote", path, len(rows), "rows")


ZT_CODE = '# 5) 涨停池/炸板池/跌停池历史（东方财富 push2ex，按日取；接口能给多久的历史不确定，取不到的日期记日志）\nUT = "7eea3edcaed734bea9cbfc24409ed989"\ndays = []\nsrc = f"{OUT}/idx_000001.csv" if os.path.exists(f"{OUT}/idx_000001.csv") else f"{OUT}/etf_510300.csv"\ntry:\n    with open(src, encoding="utf-8") as f:\n        for r in csv.DictReader(f):\n            if r["date"] >= "2025-09-01":\n                days.append(r["date"])\nexcept Exception:\n    days = []\nrows = []\nfor day in days:\n    D = day.replace("-", "")\n    rec = {"date": day}\n    for kind, sort, key in [("getTopicZTPool", "fbt:asc", "zt"), ("getTopicZBPool", "fbt:asc", "zb"), ("getTopicDTPool", "fund:asc", "dt")]:\n        try:\n            j = json.loads(get_fast(f"https://push2ex.eastmoney.com/{kind}?ut={UT}&dpt=wz.ztzt&Pageindex=0&pagesize=500&sort={sort}&date={D}",\n                               ref="https://quote.eastmoney.com/ztb/"))\n            pool = ((j.get("data") or {}).get("pool")) or []\n            rec[key] = pool\n        except Exception as e:\n            rec[key] = None\n            log("ztpool", day, key, "ERR", repr(e)[:120])\n        time.sleep(0.5)\n    zt = rec.get("zt") or []\n    zb = rec.get("zb") or []\n    dt = rec.get("dt") or []\n    lbc = [p.get("lbc") or 0 for p in zt]\n    rows.append([day, len(zt), len(zb), len(dt), max(lbc or [0]), sum(1 for x in lbc if x >= 2),\n                 round(len(zb) / (len(zt) + len(zb)), 3) if zt or zb else ""])\n    os.makedirs(f"{OUT}/ztpool", exist_ok=True)\n    json.dump(rec, open(f"{OUT}/ztpool/{day}.json", "w"), ensure_ascii=False)\nif rows:\n    write_csv(f"{OUT}/ztpool_summary.csv", ["date", "zt", "zb", "dt", "max_lbc", "n_lianban", "zb_rate"], rows)\n\n'

def get_fast(u, ref=None):
    h = dict(H)
    if ref:
        h["Referer"] = ref
    return urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=10).read().decode("utf-8", "replace")


# 1) 融资融券历史（沪深北合计，东方财富 RPTA_RZRQ_LSHJ）
try:
    if os.path.exists(f"{OUT}/margin.csv"):
        raise StopIteration
    rows = []
    for p in range(1, 6):
        j = json.loads(get("https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPTA_RZRQ_LSHJ&columns=ALL"
                           f"&pageSize=200&pageNumber={p}&sortColumns=DIM_DATE&sortTypes=-1"))
        d = (j.get("result") or {}).get("data") or []
        if not d:
            break
        for x in d:
            rows.append([x["DIM_DATE"][:10], x.get("RZYE"), x.get("RZMRE"), x.get("RZCHE"), x.get("RZJME"), x.get("RQYE"), x.get("RZRQYE")])
        time.sleep(1)
    rows.sort()
    write_csv(f"{OUT}/margin.csv", ["date", "rzye", "rz_buy", "rz_repay", "rz_net_buy", "rqye", "rzrqye"], rows)
except StopIteration:
    pass
except Exception as e:
    log("margin ERR", repr(e)[:300])

# 2) 宽基/行业ETF 与 官方指数 日线：先东方财富（含成交额），失败再用新浪（无成交额）；已有文件跳过
SEC = {
    "etf_510050": ("1.510050", "sh510050"), "etf_510300": ("1.510300", "sh510300"), "etf_510500": ("1.510500", "sh510500"),
    "etf_512100": ("1.512100", "sh512100"), "etf_588000": ("1.588000", "sh588000"), "etf_159915": ("0.159915", "sz159915"),
    "etf_588170": ("1.588170", "sh588170"), "etf_159995": ("0.159995", "sz159995"), "etf_515880": ("1.515880", "sh515880"),
    "etf_512480": ("1.512480", "sh512480"),
    "idx_000001": ("1.000001", "sh000001"), "idx_399001": ("0.399001", "sz399001"), "idx_399006": ("0.399006", "sz399006"),
    "idx_000688": ("1.000688", "sh000688"), "idx_000300": ("1.000300", "sh000300"), "idx_000016": ("1.000016", "sh000016"),
    "idx_000852": ("1.000852", "sh000852"), "idx_932000": ("2.932000", None),
}
for name, (secid, sina) in SEC.items():
    path = f"{OUT}/{name}.csv"
    if os.path.exists(path):
        continue
    try:
        j = json.loads(get(f"https://push2his.eastmoney.com/api/qt/stock/kline/get?secid={secid}&fields1=f1,f2,f3"
                           "&fields2=f51,f52,f53,f54,f55,f56,f57&klt=101&fqt=0&end=20500101&lmt=600"))
        kl = (j.get("data") or {}).get("klines") or []
        if not kl:
            raise ValueError("empty")
        write_csv(path, ["date", "open", "close", "high", "low", "volume", "amount"], [k.split(",") for k in kl])
    except Exception as e:
        log(name, "eastmoney ERR", repr(e)[:120])
        if sina:
            try:
                j = json.loads(get(f"https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol={sina}&scale=240&ma=no&datalen=600",
                                   ref="https://finance.sina.com.cn"))
                write_csv(path, ["date", "open", "close", "high", "low", "volume", "amount"],
                          [[x["day"], x["open"], x["close"], x["high"], x["low"], x["volume"], ""] for x in j])
            except Exception as e2:
                log(name, "sina ERR", repr(e2)[:120])
    time.sleep(3)

# 3) 30分钟K线（新浪，最多约1000根≈4个月）
for sym in ["sh000001", "sz399006", "sh000688", "sh000300", "sz399001"]:
    if os.path.exists(f"{OUT}/k30_{sym}.csv"):
        continue
    try:
        j = json.loads(get(f"https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol={sym}&scale=30&ma=no&datalen=1023",
                           ref="https://finance.sina.com.cn"))
        write_csv(f"{OUT}/k30_{sym}.csv", ["time", "open", "high", "low", "close", "volume"],
                  [[x["day"], x["open"], x["high"], x["low"], x["close"], x["volume"]] for x in j])
        time.sleep(0.8)
    except Exception as e:
        log("k30", sym, "ERR", repr(e)[:200])

# 4) 大盘主力资金流（东方财富，沪市1.000001+深市0.399001；接口通常只给最近约120个交易日）
for name, secid in {"fflow_sh": "1.000001", "fflow_sz": "0.399001"}.items():
    if os.path.exists(f"{OUT}/{name}.csv"):
        continue
    try:
        j = json.loads(get(f"https://push2his.eastmoney.com/api/qt/stock/fflow/daykline/get?lmt=0&klt=101&secid={secid}"
                           "&fields1=f1,f2,f3,f7&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62,f63,f64,f65"))
        kl = (j.get("data") or {}).get("klines") or []
        write_csv(f"{OUT}/{name}.csv", ["date", "main", "small", "mid", "big", "super", "main_pct", "small_pct", "mid_pct", "big_pct", "super_pct", "close", "chg", "x1", "x2"],
                  [k.split(",") for k in kl])
        time.sleep(0.8)
    except Exception as e:
        log(name, "ERR", repr(e)[:200])

if os.environ.get('ZTPOOL')=='1':
    exec(compile(ZT_CODE,'ztpool','exec'))
# 北向资金：2024-08起交易所不再公布每日净买入，只有成交额；不补。
log("done", datetime.datetime.now(BJ).isoformat())
