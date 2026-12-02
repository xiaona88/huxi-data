# 龙头启动 纸面账户 LT（规则见 data/longtou/rules.md，2026-12-02 写死，12-03 起跑）
# 用法：python3 scripts/longtou_paper.py            每日收盘后跑，补齐未处理的交易日
#       python3 scripts/longtou_paper.py backtest A B  用历史数据从 A 跑到 B（只打印，不写状态）
import os, sys, json, glob
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("HUXI_ROOT", ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from rizhao_score_lib import C, O, H, L, V, names  # 日线（hist+snapshot）

START = "2026-12-03"
CAP0 = 100000.0
FEE, MINFEE, STAMP = 0.00025, 5.0, 0.0005
SLOT, CAP_SHORT, MAXNEW = 0.10, 0.30, 3

cols = [s for s in C.columns if (s.startswith("sh60") or s.startswith("sz00") or s.startswith("sz30"))]
cols = [s for s in cols if "ST" not in str(names.get(s, ""))]
Cc, Oc, Hc, Lc, Vc = [X[cols] for X in (C, O, H, L, V)]
lim = pd.Series({s: (0.2 if s.startswith("sz30") else 0.1) for s in cols})
P = Cc.shift(1)
up_lim = (P * (1 + lim)).round(2)
dn_lim = (P * (1 - lim)).round(2)
zt = (Cc >= up_lim - 0.005) & P.notna()
touch = (Hc >= up_lim - 0.005) & P.notna()
yizi = zt & (Lc >= up_lim - 0.005)
dt = (Cc <= dn_lim + 0.005) & P.notna()
R = Cc / P - 1
had = sum(zt.shift(k, fill_value=False) for k in range(2, 6)) > 0
lastzc = Cc.where(zt).shift(2).ffill(limit=3)
B1 = had & ~zt.shift(1, fill_value=False) & (Cc.shift(1) < lastzc) & touch        # N字第二板，按涨停价
B2 = zt.shift(1, fill_value=False) & ~yizi.shift(1, fill_value=False) & (R < 0) & ~dt  # 涨停次日收跌，收盘买
lo60 = Lc.rolling(60).min(); vmax = Vc.rolling(60).max()
S1 = (Cc / lo60 - 1 >= 0.5) & (Vc >= vmax) & (Vc > 0)                              # 高位高量
AMTV = (Cc * Vc)
DAYS = list(Cc.index)

def market_amount():
    a = {}
    f = os.path.join(ROOT, "data/longtou/index_daily.json")
    if os.path.exists(f):
        d = json.load(open(f))["data"]
        sh = {r[0]: r[6] for r in d["上证"]["rows"] if r[6]}
        sz = {r[0]: r[6] for r in d["深成"]["rows"] if r[6]}
        for k in sh:
            if k in sz: a[k] = (sh[k] + sz[k]) / 1e8
    for f in glob.glob(os.path.join(ROOT, "data/daily/*.json")):
        try:
            j = json.load(open(f)); v = j.get("breadth", {}).get("amount_yi")
            if v: a.setdefault(j["date"], float(v))
        except Exception: pass
    return pd.Series(a).sort_index()
AMT = market_amount()

def gate(d):
    s = AMT[AMT.index <= d]
    if len(s) < 21 or s.index[-1] != d: return None   # 没有当天成交额：不判断，不开新仓
    return bool(s.iloc[-1] >= s.iloc[-21:-1].mean())

def eq(acc, d):
    return acc["cash"] + sum(p["sh"] * float(Cc.at[d, s]) for s, p in acc["pos"].items() if pd.notna(Cc.at[d, s]))

def step(acc, d, log):
    i = DAYS.index(d)
    # 1) 卖（持仓不含当天买的）
    for s, p in list(acc["pos"].items()):
        c = Cc.at[d, s]
        if pd.isna(c): continue
        held = i - DAYS.index(p["day"])
        if held <= 0: continue
        why, frac = None, 0
        if S1.at[d, s]: why, frac = "高位高量", 1
        elif c < p["half"]: why, frac = "收盘破买入日K线1/2位", 1
        elif held >= 3: why, frac = "第3天清仓", 1
        elif zt.at[d, s] and not p.get("cut"): why, frac = "涨停先走一半", 0.5
        elif held == 2 and not p.get("cut"): why, frac = "第2天减半", 0.5
        if why:
            sh = p["sh"] if frac == 1 else int(p["sh"] / 2 / 100) * 100
            if sh <= 0: sh = p["sh"]
            amt = sh * float(c)
            acc["cash"] += amt - max(MINFEE, amt * FEE) - amt * STAMP
            p["sh"] -= sh; p["cut"] = True
            log.append(f"{d} {why} 卖 {s}{names.get(s,'')} {sh}股 @{c:.2f}（成本{p['cost']:.2f}）")
            if p["sh"] <= 0: acc["pos"].pop(s)
    # 2) 买
    g = gate(d)
    if g:
        e = eq(acc, d); held_v = e - acc["cash"]
        cand = []
        for sig, pricef, tag in ((B1, up_lim, "N字第二板@涨停价"), (B2, Cc, "涨停次日收跌低吸")):
            row = sig.loc[d]
            for s in row[row].index:
                if s in acc["pos"]: continue
                cand.append((float(AMTV.at[d, s]), s, float(pricef.at[d, s]), tag))
        cand.sort(reverse=True)
        for _, s, px, tag in cand[:MAXNEW]:
            if held_v + SLOT * e > CAP_SHORT * e + 1: break
            sh = int(SLOT * e / px / 100) * 100
            cost = sh * px + max(MINFEE, sh * px * FEE)
            if sh <= 0 or cost > acc["cash"]: continue
            acc["cash"] -= cost; held_v += sh * px
            acc["pos"][s] = {"sh": sh, "cost": px, "day": d, "half": (float(Hc.at[d, s]) + float(Lc.at[d, s])) / 2}
            log.append(f"{d} {tag} 买 {s}{names.get(s,'')} {sh}股 @{px:.2f}")
    elif g is None:
        log.append(f"{d} 缺当天两市成交额，不开新仓")
    e = eq(acc, d); acc["peak"] = max(acc["peak"], e); acc["mdd"] = min(acc["mdd"], e / acc["peak"] - 1)
    acc["days"].append([d, round(e, 2)])

def new_acc(): return {"cash": CAP0, "pos": {}, "peak": CAP0, "mdd": 0.0, "days": []}

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "backtest":
        a, b = sys.argv[2], sys.argv[3]
        acc, log = new_acc(), []
        for d in [x for x in DAYS if a <= x <= b]: step(acc, d, log)
        e = pd.Series(dict(acc["days"]))
        ew = (Cc.pct_change(fill_method=None).clip(-0.25, 0.25).mean(axis=1) + 1).loc[e.index].cumprod()
        nb = sum(1 for x in log if " 买 " in x)
        print(f"{a}~{b} 期末 {e.iloc[-1]:.0f}（{e.iloc[-1]/CAP0*100-100:+.1f}%），最大回撤 {acc['mdd']*100:.1f}%，买入 {nb} 笔；同期全A等权 {ew.iloc[-1]/ew.iloc[0]*100-100:+.1f}%")
        sys.exit()
    SP = os.path.join(ROOT, "data/longtou/paper_state.json")
    LG = os.path.join(ROOT, "data/longtou/paper_ledger.md")
    st = json.load(open(SP)) if os.path.exists(SP) else {"LT": new_acc(), "last": ""}
    todo = [d for d in DAYS if d >= START and d > st["last"]]
    if not todo: print("LT: 没有新的交易日"); sys.exit()
    log = []
    for d in todo:
        step(st["LT"], d, log); st["last"] = d
    json.dump(st, open(SP, "w"), ensure_ascii=False, indent=1)
    acc = st["LT"]; e = acc["days"][-1][1]
    with open(LG, "a") as f:
        f.write(f"\n## {st['last']}\nLT：净值{e:,.0f}（{e/CAP0*100-100:+.2f}%），持仓{len(acc['pos'])}只，最大回撤{acc['mdd']*100:.2f}%\n")
        for x in log: f.write(x + "\n")
    print("\n".join(log[-20:]))
