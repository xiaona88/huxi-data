import os,sys,pandas as pd,numpy as np,json
os.environ.setdefault('HUXI_ROOT',os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from rizhao_score_lib import *
cols=[s for s in C.columns if (s.startswith('sh60') or s.startswith('sz00') or s.startswith('sz30'))]
nm=names.reindex(cols).fillna('')
cols=[s for s in cols if 'ST' not in str(nm.get(s,''))]
Cc,Oc,Hc,Lc,Vc=[X[cols] for X in (C,O,H,L,V)]
Rr=Cc.pct_change(fill_method=None)
bad=(Rr.abs()>0.25)
lim=pd.Series({s:(0.2 if s.startswith('sz30') else 0.1) for s in cols})
P=Cc.shift(1)
up_lim=(P*(1+lim)).round(2)
zt=(Cc>=up_lim-0.005)&P.notna()          # 封板
touch=(Hc>=up_lim-0.005)&P.notna()       # 触板
yizi=zt&(Lc>=up_lim-0.005)
dt=(Cc<=(P*(1-lim)).round(2)+0.005)&P.notna()
Gc=G.reindex(cols)
D=list(Cc.index); idx={d:i for i,d in enumerate(D)}
def fwd(entry,N=5,start='close'):
    # entry: bool DataFrame signals at t. returns DataFrame of excess for signals
    if start=='close':
        base=Cc; end=Cc.shift(-N)
    else:  # next open to close t+N
        base=Oc.shift(-1); end=Cc.shift(-N)
    r=end/base-1
    r=r.where(~bad.rolling(N+1).max().shift(-N).fillna(0).astype(bool))
    r=r.where(r.abs()<1.5)
    gm=r.T.groupby(Gc).transform('mean').T
    x=(r-gm)-0.001
    return x.where(entry)
def summarize(x,name):
    s=x.stack().dropna()
    s.index.names=['day','sym']
    df=s.reset_index(name='ex')
    out={}
    for lab,(a,b) in {'发现':('2025-05-01','2026-04-30'),'检验':('2026-05-01','2026-11-24')}.items():
        dd=df[(df.day>=a)&(df.day<=b)]
        daily=dd.groupby('day').ex.mean()
        n=len(daily); m=daily.mean()*100; t=daily.mean()/(daily.std(ddof=1)/np.sqrt(n)) if n>2 else np.nan
        out[lab]=dict(sig=len(dd),days=n,ex=round(m,2),t=round(t,1))
    a,b=out['发现'],out['检验']
    surv=(np.sign(a['ex'])==np.sign(b['ex'])) and abs(b['ex'])>=0.5 and abs(b['t'])>=2
    print(f"{name}: 发现 {a['sig']}/{a['days']}天 {a['ex']:+.2f}% t={a['t']} | 检验 {b['sig']}/{b['days']}天 {b['ex']:+.2f}% t={b['t']} | {'存活' if surv else '不过'}")
    return dict(rule=name,**{f'发现_{k}':v for k,v in a.items()},**{f'检验_{k}':v for k,v in b.items()},survive=bool(surv))
res=[]
# LT1 N字第二板，按涨停价买
prev_zt_close=None
z=zt.astype(int)
had=sum(zt.shift(k).fillna(False).astype(bool) for k in range(2,6))>0
# 那次涨停日收盘：取 t-5..t-2 里最近一次涨停的收盘
lastzc=Cc.where(zt).shift(2).ffill(limit=3)
cond=had & (~zt.shift(1).fillna(False).astype(bool)) & (Cc.shift(1)<lastzc) & touch
r=(Cc.shift(-5)/up_lim-1); r=r.where(r.abs()<1.5)
gm=(Cc.shift(-5)/Cc-1).T.groupby(Gc).transform('mean').T  # 近似：同行业用 t收盘起
x1=(r-gm-0.001).where(cond)
res.append(summarize(x1,'LT1 N字第二板(涨停价买)'))
res.append(summarize(x1.where(zt),'LT1a 其中封住的'))
res.append(summarize(x1.where(~zt),'LT1b 其中炸板的'))
# LT2
lb=zt&zt.shift(1).fillna(False).astype(bool)
had2=lb.rolling(30).max().shift(1).fillna(0).astype(bool)
ma20=Cc.rolling(20).mean()
near=((Lc>=ma20*0.97)&(Lc<=ma20*1.03)).rolling(5).max().shift(1).fillna(0).astype(bool)
cond2=had2&near&zt&~yizi
res.append(summarize(fwd(cond2,5,'open'),'LT2 连板回踩20日线再涨停(次日开盘买)'))
# LT3
cond3=zt.shift(1).fillna(False).astype(bool)&~yizi.shift(1).fillna(False).astype(bool)&(Rr<0)&~dt
res.append(summarize(fwd(cond3),'LT3 涨停次日收跌低吸'))
ind_r5=(Cc/Cc.shift(5)-1).T.groupby(Gc).transform('mean').T
rank=ind_r5.T.groupby(Gc).first().T.rank(axis=1,pct=True)
top=pd.DataFrame({s:rank[Gc[s]] if Gc[s] in rank.columns else np.nan for s in cols})[cols]>=0.8
res.append(summarize(fwd(cond3&top),'LT3b +行业5日前20%'))
# LT4
lo60=Lc.rolling(60).min(); vmax=Vc.rolling(60).max()
cond4=(Cc/lo60-1>=0.5)&(Vc>=vmax)&(Vc>0)
res.append(summarize(fwd(cond4),'LT4 高位高量(预期负)'))
hi60=Cc.rolling(60).max().shift(1); v20=Vc.rolling(20).mean().shift(1)
h4=(Cc>=hi60)&(Vc>=2*v20)
ov=(cond4&h4).sum().sum()/max(cond4.sum().sum(),1)
print('LT4与H4重合比例',round(ov,2))
# LT5
hi15=Hc.rolling(16).max(); lo_pre=Lc.rolling(60).min().shift(15)
cond5=(hi15/lo_pre-1>=0.3)&(Cc.shift(1)<=hi15.shift(1)*0.9)&(Rr>=0.05)
res.append(summarize(fwd(cond5),'LT5 主升后回流日买(预期负)'))
# LT6
c3=zt.shift(1).fillna(False).astype(bool)&zt.shift(2).fillna(False).astype(bool)&zt.shift(3).fillna(False).astype(bool)
cond6=c3&touch&~zt
res.append(summarize(fwd(cond6),'LT6 三板以上炸板收盘买(预期负)'))
# LT7
leg=(np.minimum(Oc,Cc)-Lc)/Cc.shift(1)>=0.03
fl=Lc[::-1].rolling(10,min_periods=10).min()[::-1].shift(-1)
hit=(fl<=Lc)
for lab,(a,b) in {'发现':('2025-05-01','2026-04-30'),'检验':('2026-05-01','2026-11-10')}.items():
    m=(Cc.index>=a)&(Cc.index<=b)
    h=hit[m]; l=leg[m]; ok=fl[m].notna()
    print(f'LT7 有腿必摸 {lab}: 长下影 10日内回到低点 {h[l&ok].sum().sum()/(l&ok).sum().sum():.0%} (n={(l&ok).sum().sum()}) vs 全部 {h[ok].sum().sum()/ok.sum().sum():.0%}')
json.dump(res,open(os.path.join(os.environ['HUXI_ROOT'],'data/longtou/bt_res.json'),'w'),ensure_ascii=False,indent=1)
# LT13 行业首次启动
ir=Rr.T.groupby(Gc).mean().T  # 行业等权日收益
ew=Rr.mean(axis=1)
start=(ir>=0.03)&((ir>=0.03).rolling(20).max().shift(1)==0)
f5=(1+ir).rolling(5).apply(np.prod,raw=True).shift(-5)-1
e5=((1+ew).rolling(5).apply(np.prod,raw=True).shift(-5)-1)
x13=(f5.sub(e5,axis=0)-0.001).where(start)
s=x13.stack().dropna().reset_index(); s.columns=['day','g','ex']
for lab,(a,b) in {'发现':('2025-05-01','2026-04-30'),'检验':('2026-05-01','2026-11-24')}.items():
    dd=s[(s.day>=a)&(s.day<=b)]; dl=dd.groupby('day').ex.mean()
    print(f'LT13 行业首次启动 {lab}: {len(dd)}次/{len(dl)}天 5日超额 {dl.mean()*100:+.2f}% t={dl.mean()/(dl.std(ddof=1)/np.sqrt(len(dl))):.1f}')
# LT4 去掉和H4重合的部分
res.append(summarize(fwd(cond4&~h4),'LT4c 高位高量但不是H4'))
