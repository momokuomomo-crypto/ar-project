import pandas as pd, numpy as np
f=pd.read_pickle('f.pkl')
f=f.sort_values(['date','place_code','race_no','car_no']).reset_index(drop=True)
fam=np.full(len(f),np.nan); days=np.full(len(f),np.nan)
for pc,idx in f.groupby('player_code').indices.items():
    pl=f.place_code.values[idx]; dt=f.dt.values[idx]
    for j in range(len(idx)):
        if j>=4:
            prev=pl[max(0,j-8):j]; fam[idx[j]]=(prev==pl[j]).mean()
f['fam8']=fam
print(f.fam8.describe()); print(f.groupby(pd.cut(f.fam8,[-.01,.25,.5,.75,1])).apply(lambda s: pd.Series({'n':len(s),'win':s.win.mean(),'mkt':s.p_mkt.mean(),'単勝回収':(s.win*s.win_odds).mean()*100})))
f.to_pickle('f.pkl')
