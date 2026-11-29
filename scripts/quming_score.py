"""取名姐事前点名对账：读 data/quming/calls.csv，按说话当天收盘起算，
5个交易日后相对同行业（data/ref/industry.json 新浪行业等权，无行业用同板块）超额。
输出 data/quming/calls_scored.csv。只用公开行情，不含群聊原话。复用 rizhao_score_lib。"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import pandas as pd
os.environ.setdefault('HUXI_ROOT', os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rizhao_score_lib import ev
root = os.environ['HUXI_ROOT']
calls = pd.read_csv(f'{root}/data/quming/calls.csv')
out = []
for r in calls.itertuples():
    e = ev(r.date[5:], r.symbol); e.update(time_bj=r.time_bj, type=r.type, conf=r.conf); out.append(e)
pd.DataFrame(out).round(3).to_csv(f'{root}/data/quming/calls_scored.csv', index=False)
print(len(out))
