import pandas as pd, numpy as np
def roi(s): return (round(s.ret.sum()/len(s),1) if len(s) else np.nan, len(s), int(s.hit.sum()))
for nm,fn in [('2連単','ex_ev.pkl'),('3連単','tr_ev.pkl')]:
    d=pd.read_pickle(fn)
    print('=====',nm)
    bins=[0,5,10,20,50,100,300,1e9] if nm=='2連単' else [0,20,50,100,300,1000,1e9]
    d['ob']=pd.cut(d.odds,bins)
    print('オッズ帯別 回収率'); print(d.groupby(['ob','period'],observed=True).apply(lambda s: roi(s)[0]).unstack())
    for pc in ['p_adj','p_harv']:
        d['ev']=d[pc]*d.odds
        for thr in [1.0,1.1,1.2,1.3,1.5]:
            for omax in [20,50,1e9] if nm=='2連単' else [100,300,1e9]:
                s=d[(d.ev>=thr)&(d.odds<=omax)]
                print(pc,thr,omax,[roi(s[s.period==p]) for p in ['dev','val1','val2']])
