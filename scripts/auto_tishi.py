"""自动出提示（盘中 live / 收盘后 night）。不是投资建议。
输入：
  --pool  提名池文件（每行：股票 代码｜谁提过｜末次｜篮子），私有，不放仓库
  --stance 态度文件（按 ## ★★★★★ / ## ★ 分段，每行 "- 股票 代码｜..."），私有，不放仓库
  行情：live 用 data/intraday/当天最新的 *_q.csv.gz 和 .json（含 zt_list）；night 用 data/snapshot 最新一天 + data/ztpool
规则（标准 v3）：某细分 10:30 前有涨停 → 看同细分当前涨幅 -3%~+4%、离20日线 ≤+25%、非科创/北交/ST 的票；
  打分（12-23 改，回放 12-01~12-23 共 16 天）：只按"近5日换手从低到高"排，≥4 位高手提过的扣分；
  原来的 呼吸哥力推 +3、高手人数、龙哥、细分涨停只数 加分全部去掉——回放里前2名次日比同时买任意一只少 1.7%/3.2%（前/后段）。
  力推、谁提过只保留作标注。他明确不看好的仍剔除。
  买：现价不超过昨收×1.04；离场：收盘跌破买入价5%；冲高5%以上可先卖一半。
"""
import argparse, glob, gzip, json, os, re, datetime, collections
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--mode", choices=["live", "night"], default="live")
ap.add_argument("--pool", required=True)
ap.add_argument("--stance", required=True)
ap.add_argument("--out", default="/tmp/auto_tishi.md")
ap.add_argument("--cutoff", default="10:30")
a = ap.parse_args()
D = "data"
GAO = ["呼吸哥", "男人哥", "取名姐", "日照", "柠檬", "龙头启动", "晨栋", "锦沣", "阿左", "薛雪", "球球", "向阳而生", "ywz"]

def sym6(c): return re.sub(r"^\D+", "", str(c))[-6:]

# ---------- 私有输入 ----------
pool = {}
for L in open(a.pool, encoding="utf-8"):
    m = re.match(r"^(\S+)\s+(\d{6})｜([^｜]*)｜([^｜]*)｜?(.*)$", L.strip())
    if not m: continue
    n, c, who, last, bk = m.groups()
    ws = [w for w in who.split("、") if w]
    pool[c] = dict(n=n, who=ws, gao=[w for w in ws if w in GAO], long=("龙哥" in ws), last=last,
                   bk=[b for b in bk.split("、") if b])
stance = {}
cur = None
for L in open(a.stance, encoding="utf-8"):
    if L.startswith("## "):
        k = L.count("★"); cur = k if k else None; continue
    m = re.match(r"^- (\S+)\s+(\d{6})｜", L)
    if m and cur: stance[m.group(2)] = cur

# ---------- 行情 ----------
today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d")
snaps = sorted(glob.glob(f"{D}/snapshot/*.csv.gz"))
closes = {}
turn = {}
for f in snaps[-25:]:
    s = pd.read_csv(f, dtype={"symbol": str})
    for r in s.itertuples():
        closes.setdefault(sym6(r.symbol), []).append(r.trade)
        turn.setdefault(sym6(r.symbol), []).append(getattr(r, "turnoverratio", None))
def p20(c, px):
    v = [x for x in closes.get(c, []) if x and x > 0][-20:]
    return None if len(v) < 10 or not px else (px / (sum(v) / len(v)) - 1) * 100

_t5 = pd.Series({c: pd.Series(v[-5:], dtype=float).mean() for c, v in turn.items() if c[0] in "036" and not c.startswith(("688", "689"))}).dropna()
TR = _t5.rank(pct=True)  # 近5日换手分位，越低越冷

# 东财细分成员（历史涨停/炸板池里出现过的）
ind = collections.defaultdict(set)
for f in glob.glob(f"{D}/ztpool/*.json"):
    j = json.load(open(f))
    for x in j.get("zt", []) + j.get("zb", []):
        if x.get("ind"): ind["东财:" + x["ind"]].add(x["code"])
for c, p in pool.items():
    for b in p["bk"]:
        ind[("东财:" + b) if ("东财:" + b) in ind else b].add(c)
mem = collections.defaultdict(set)
for k, v in ind.items():
    for c in v: mem[c].add(k)

if a.mode == "live":
    js = sorted(f for f in glob.glob(f"{D}/intraday/{today}_*.json"))
    if not js: raise SystemExit("今天还没有盘中数据")
    J = json.load(open(js[-1])); tm = J["time"]
    qf = js[-1].replace(".json", "_q.csv.gz")
    if not os.path.exists(qf) or "zt_list" not in J: raise SystemExit(f"{js[-1]} 没有全市场行情或涨停明细（intraday.py 旧版）")
    Q = pd.read_csv(qf, dtype={"symbol": str})
    zt = [x for x in J["zt_list"] if x["fbt"] <= a.cutoff or a.cutoff == "all"]
    for x in J["zt_list"]: ind["东财:" + x["ind"]].add(x["c"]); mem[x["c"]].add("东财:" + x["ind"])
    title = f"盘中自动提示 {today} {tm}（北京）"
else:
    Q = pd.read_csv(snaps[-1], dtype={"symbol": str}); tm = os.path.basename(snaps[-1])[:10]
    zts = sorted(glob.glob(f"{D}/ztpool/*.json"))[-3:]
    zt = []
    for f in zts:
        for x in json.load(open(f))["zt"]: zt.append({"c": x["code"], "n": x["name"], "ind": x["ind"], "fbt": x["fbt"], "d": os.path.basename(f)[5:10]})
    title = f"收盘后自动提示（供下一交易日）{tm}"
    lastd = os.path.basename(zts[-1])[5:10]
Q["c"] = Q.symbol.map(sym6); Q = Q.set_index("c")

# ---------- 热细分 ----------
hot = collections.defaultdict(list)
for x in zt:
    for g in mem.get(x["c"], set()) | {"东财:" + x["ind"]}:
        hot[g].append(x)
ztset = {x["c"] for x in zt}
lastd = globals().get("lastd")

def tradable(c, name):
    return not (c.startswith("688") or c.startswith("689") or c.startswith(("4", "8", "92")) or "ST" in str(name))

cands = {}
for g, xs in hot.items():
    lead = sorted({x["n"] for x in xs})
    for c in ind.get(g, set()):
        if c in ztset or c not in Q.index: continue
        r = Q.loc[c]
        if isinstance(r, pd.DataFrame): r = r.iloc[0]
        name = r["name"]; pct = float(r["changepercent"] or 0); px = float(r["trade"] or 0); pc = float(r["settlement"] or 0)
        if not tradable(c, name) or px <= 0: continue
        if a.mode == "live" and not (-3 <= pct < 4): continue
        if a.mode == "night" and (pct >= 9.5 or pct <= -7): continue
        if a.mode == "night" and not any(x.get("d") == lastd for x in xs) and len({x['c'] for x in xs}) < 2: continue
        pos = p20(c, px)
        if pos is not None and pos > 25: continue
        st = stance.get(c)
        if st == 1: continue
        p = pool.get(c, {})
        tr = float(TR.get(c, 0.5))
        sc = 3 * (1 - tr) - (1.5 if len(p.get("gao", [])) >= 4 else 0)
        k = (c)
        if k not in cands or cands[k]["sc"] < sc:
            cands[k] = dict(c=c, n=name, g=g.replace("东财:", ""), lead=lead, pct=pct, px=px, pc=pc, pos=pos, st=st,
                            gao=p.get("gao", []), long=p.get("long", False), sc=sc, tr=tr,
                            cap=round(pc * 1.04, 2) if a.mode == "live" else round(px * 1.04, 2))

C = sorted(cands.values(), key=lambda x: -x["sc"])
def tag(x):
    t = []
    if x["st"] == 5: t.append("★呼吸哥力推")
    if x["gao"]: t.append("提过：" + "、".join(x["gao"]))
    if x["long"]: t.append("龙哥点过")
    if not t: t.append("没人提过（同细分）")
    return "；".join(t)
L = [f"# {title}", "", f"热细分（{'截至 ' + a.cutoff + ' 的涨停' if a.mode=='live' else '近3个交易日涨停'}）："]
for g, xs in sorted(hot.items(), key=lambda kv: -len(kv[1]))[:10]:
    L.append(f"- {g.replace('东财:','')}：{'、'.join(sorted({x['n'] for x in xs}))}")
L += ["", "## 排在最前的 2 只（纸面观察，不是买入建议；这套触发平均不赚钱，见规则）"]
for x in C[:2]:
    L.append(f"- **{x['n']} {x['c']}**（{x['g']}；跟 {('、'.join(x['lead'][:3]))}）现 {x['px']} {x['pct']:+.1f}%，离20日线 {('%+.0f%%' % x['pos']) if x['pos'] is not None else '?'}。"
             f"近5日换手分位 {x['tr']*100:.0f}%。{tag(x)}。买：不超过 {x['cap']}；离场：收盘跌破买入价 5%；冲高 5% 可先卖一半。")
L += ["", "## 其余候选（按分数）", "| 票 | 细分/跟谁 | 现价 涨幅 | 离20线 | 谁提过 | 买不超过 |", "|---|---|---|---|---|---|"]
for x in C[2:25]:
    L.append(f"| {x['n']} {x['c']} | {x['g']}（{'、'.join(x['lead'][:2])}） | {x['px']} {x['pct']:+.1f}% | {('%+.0f%%' % x['pos']) if x['pos'] is not None else '?'} | {tag(x)} | {x['cap']} |")
L += ["", "规则：同细分 10:30 前有涨停才算触发；跟班当前涨幅 -3%~+4%；离20日线 >+25% 不追；呼吸哥说过不看的剔除；科创、北交、ST 不列（账户买不了或不做）。排序：近5日换手低的在前，4 位以上高手提过的往后排。等级 ①；回放 16 天，全部跟班次日平均跑输同时段任意一只约 0.4%～0.5%，新排序的前 2 名略好，样本小。不是投资建议。"]
open(a.out, "w").write("\n".join(L))
print("\n".join(L))
