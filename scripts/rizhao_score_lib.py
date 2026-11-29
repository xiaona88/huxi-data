import pandas as pd, numpy as np, json, glob, os
ROOT=os.environ.get('HUXI_ROOT', os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
def _load():
    h=pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f'{ROOT}/data/hist/part_*.csv.gz'))])[['symbol','day','open','close','high','low','volume']]
    snaps=[]
    for f in sorted(glob.glob(f'{ROOT}/data/snapshot/*.csv.gz')):
        s=pd.read_csv(f).rename(columns={'trade':'close'})[['symbol','open','close','high','low','volume','name']]
        s['day']=os.path.basename(f)[:10]; snaps.append(s)
    s=pd.concat(snaps); nm=s.drop_duplicates('symbol',keep='last').set_index('symbol')['name']
    s=s[s.close>0]; h=h[~h.day.isin(s.day.unique())]
    return pd.concat([h,s.drop(columns='name')]).sort_values(['symbol','day']), nm
p,names=_load()
ind=json.load(open(f'{ROOT}/data/ref/industry.json'))
p=p[p.close>0]
C=p.pivot(index='day',columns='symbol',values='close').sort_index()
O=p.pivot(index='day',columns='symbol',values='open').reindex(C.index)
H=p.pivot(index='day',columns='symbol',values='high').reindex(C.index)
L=p.pivot(index='day',columns='symbol',values='low').reindex(C.index)
V=p.pivot(index='day',columns='symbol',values='volume').reindex(C.index)
R=C.pct_change(fill_method=None).clip(-0.35,0.35)
days=list(C.index)
def board(s):
    if s.startswith('sh688'):return 'kcb'
    if s.startswith('sz30'):return 'cyb'
    if s.startswith('bj'):return 'bj'
    return s[:2]+'main'
grp={s:ind.get(s,board(s)) for s in C.columns}
G=pd.Series(grp)
def grp_ret(g,d0,d1):
    cols=G[G==g].index
    a=C.loc[d1,cols]/C.loc[d0,cols]-1
    return a.replace([np.inf,-np.inf],np.nan).dropna().clip(-0.6,1.5).mean()
def nth(d,k):
    i=days.index(d)
    return days[min(i+k,len(days)-1)], min(i+k,len(days)-1)-i
def ev(date,sym,N=5):
    d='2026-'+date
    if d not in days: d=[x for x in days if x>=d][0]
    d1,k=nth(d,N); dm5,_=nth(d,-5)
    c0=C.loc[d,sym]; c1=C.loc[d1,sym]
    r=c1/c0-1; g=grp_ret(G[sym],d,d1)
    pre=C.loc[d,sym]/C.loc[dm5,sym]-1-grp_ret(G[sym],dm5,d)
    i=days.index(d); hi3=H[sym].iloc[i+1:i+4].max()/c0-1 if i+1<len(days) else np.nan
    return dict(day=d,sym=sym,name=names.get(sym,sym),grp=G[sym],chg=R.loc[d,sym]*100,pre5x=pre*100,N=k,ret=r*100,grp_r=g*100,ex=(r-g)*100,hi3=hi3*100,close=c0)
