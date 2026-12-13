"""东方财富龙虎榜（公开接口，无需登录）。按交易日补齐，已有的日期跳过。
写 data/lhb/list/YYYY-MM.csv.gz（每只上榜股一行：原因、净买、成交占比等）
   data/lhb/seat/YYYY-MM.csv.gz（买卖前五席位：营业部名称、买入额、卖出额、方向）
   data/lhb/done.json（已完成的日期，含空榜日）
环境变量：LHB_START（默认2025-06-01）、LHB_END（默认今天北京）、LHB_BUDGET_MIN（默认80分钟，到时就停，下次接着补）。
"""
import json, os, time, gzip, csv, io, datetime, urllib.request, urllib.parse
BJ = datetime.timezone(datetime.timedelta(hours=8))
START = os.environ.get("LHB_START", "2025-06-01")
END = os.environ.get("LHB_END") or datetime.datetime.now(BJ).strftime("%Y-%m-%d")
BUDGET = float(os.environ.get("LHB_BUDGET_MIN", "80")) * 60
T0 = time.time()
OUT = "data/lhb"
os.makedirs(f"{OUT}/list", exist_ok=True); os.makedirs(f"{OUT}/seat", exist_ok=True)
DONE_F = f"{OUT}/done.json"
done = set(json.load(open(DONE_F))) if os.path.exists(DONE_F) else set()
URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
H = {"User-Agent": "Mozilla/5.0", "Referer": "https://data.eastmoney.com/stock/lhb.html"}
LIST_COLS = ["TRADE_DATE", "SECURITY_CODE", "SECURITY_NAME_ABBR", "EXPLAIN", "EXPLANATION", "CLOSE_PRICE", "CHANGE_RATE",
             "BILLBOARD_NET_AMT", "BILLBOARD_BUY_AMT", "BILLBOARD_SELL_AMT", "BILLBOARD_DEAL_AMT", "ACCUM_AMOUNT",
             "DEAL_NET_RATIO", "DEAL_AMOUNT_RATIO", "TURNOVERRATE", "FREE_MARKET_CAP"]
SEAT_COLS = ["TRADE_DATE", "SECURITY_CODE", "SIDE", "OPERATEDEPT_CODE", "OPERATEDEPT_NAME", "BUY", "SELL", "NET",
             "TOTAL_BUYRIO", "TOTAL_SELLRIO", "EXPLANATION"]

def get(report, flt, sort="SECURITY_CODE", page=1):
    q = {"reportName": report, "columns": "ALL", "filter": flt, "pageSize": 500, "pageNumber": page,
         "sortColumns": sort, "sortTypes": "1", "source": "WEB", "client": "WEB"}
    u = URL + "?" + urllib.parse.urlencode(q)
    for k in range(3):
        try:
            j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=30).read().decode("utf8"))
            r = j.get("result") or {}
            return r.get("data") or [], r.get("pages") or 1
        except Exception as e:
            err = e; time.sleep(2 + 3 * k)
    raise err

def get_all(report, flt, sort="SECURITY_CODE"):
    rows, pages = get(report, flt, sort)
    for p in range(2, pages + 1):
        rows += get(report, flt, sort, p)[0]; time.sleep(0.3)
    return rows

def append(path, cols, rows):
    old = []
    if os.path.exists(path):
        with gzip.open(path, "rt", encoding="utf8") as f:
            old = list(csv.DictReader(f))
    with gzip.open(path, "wt", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader()
        for r in old + rows: w.writerow(r)

def trading_days():
    d = datetime.date.fromisoformat(START); e = datetime.date.fromisoformat(END)
    while d <= e:
        if d.weekday() < 5: yield d.isoformat()
        d += datetime.timedelta(days=1)

n_new = 0
for day in trading_days():
    if day in done: continue
    if time.time() - T0 > BUDGET: print("到时间预算，下次接着补"); break
    flt = f"(TRADE_DATE='{day}')"
    try:
        lst = get_all("RPT_DAILYBILLBOARD_DETAILSNEW", flt)
    except Exception as e:
        print(day, "list失败", repr(e)[:150]); continue
    if not lst and day == END:
        print(day, "今天榜单还没出，不记done"); continue
    for r in lst: r["TRADE_DATE"] = str(r.get("TRADE_DATE", ""))[:10]
    seats = []
    if lst:
        for rep, side in (("RPT_BILLBOARD_DAILYDETAILSBUY", "B"), ("RPT_BILLBOARD_DAILYDETAILSSELL", "S")):
            try:
                rows = get_all(rep, flt)
            except Exception as e:
                rows = []; print(day, rep, "日期整批失败", repr(e)[:120])
            if not rows:  # 有些接口必须带代码：逐只补
                for code in sorted({r["SECURITY_CODE"] for r in lst}):
                    try: rows += get_all(rep, f"(TRADE_DATE='{day}')(SECURITY_CODE=\"{code}\")")
                    except Exception as e: print(day, code, rep, repr(e)[:80])
                    time.sleep(0.2)
            for r in rows:
                r["TRADE_DATE"] = str(r.get("TRADE_DATE", ""))[:10]; r["SIDE"] = side
                b = float(r.get("BUY") or 0); s = float(r.get("SELL") or 0); r["NET"] = round(b - s, 2)
            seats += rows
        if not seats:
            print(day, "席位为空，不记done，下次重试"); continue
    m = day[:7]
    if lst: append(f"{OUT}/list/{m}.csv.gz", LIST_COLS, lst)
    if seats: append(f"{OUT}/seat/{m}.csv.gz", SEAT_COLS, seats)
    done.add(day); n_new += 1
    json.dump(sorted(done), open(DONE_F, "w"))
    print(day, "上榜", len(lst), "席位行", len(seats))
    time.sleep(0.5)
print("本次新增天数", n_new, "累计", len(done))
