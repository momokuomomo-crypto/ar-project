import pandas as pd, numpy as np
from scipy.optimize import minimize
e=pd.read_pickle('f.pkl')
e=e[e.period!='warm'].copy(); e=e[e.groupby('race_id').win_odds.transform('min')>0]
e['lmkt']=np.log(e.p_mkt)
e['wet_x_rain']=e.wet*e.rain_skill
e['dry_x_rain']=(1-e.wet)*e.rain_skill
e['wet_x_gain']=e.wet*e.h_gain
e['td']=e.trial_dev.clip(-0.2,0.2)
e['fam_x_venue']=e.r8_same_place*e.venue_res
FEATS=['lmkt','wet_x_rain','dry_x_rain','venue_res','r8_same_place','fam_x_venue','trial_rel','td','r8_res','h_gain','wet_x_gain','h_lead1']
X=e[FEATS].fillna(0).to_numpy()
mu=X[e.period=='dev'].mean(0); sd=X[e.period=='dev'].std(0); sd[0]=1; mu[0]=0
X=(X-mu)/sd
e=e.reset_index(drop=True)
codes,uniq=pd.factorize(e.race_id)
y=e.win.to_numpy()
def nll(b,idx,cols):
    s=X[idx][:,cols]@b
    c=codes[idx]
    m=pd.Series(s).groupby(c).transform('max').to_numpy()
    ex=np.exp(s-m)
    den=np.bincount(c,ex,minlength=codes.max()+1)[c]
    lp=s-m-np.log(den)
    return -(lp*y[idx]).sum()
def fit(cols):
    idx=np.where(e.period=='dev')[0]
    b0=np.zeros(len(cols)); b0[0]=1 if cols[0]==0 else 0
    r=minimize(nll,b0,args=(idx,cols),method='L-BFGS-B')
    return r.x
def ll(b,cols,p):
    idx=np.where(e.period==p)[0]; return -nll(b,idx,cols)/y[idx].sum()
base=[0]; full=list(range(len(FEATS)))
bb=fit(base); bf=fit(full)
for p in ['dev','val1','val2']:
    print(p,'market',round(ll(bb,base,p),4),'full',round(ll(bf,full,p),4))
print(dict(zip(FEATS,np.round(bf,3))))
# 1変数ずつ
for j in range(1,len(FEATS)):
    b=fit([0,j]); print(FEATS[j], np.round(b,3), [round(ll(b,[0,j],p)-ll(bb,base,p),4) for p in ['dev','val1','val2']])
s=X@bf
e['score']=s
e['p_mod']=np.exp(s)/e.groupby('race_id').score.transform(lambda v: np.exp(v).sum())
e[['race_id','car_no','p_mod']].to_pickle('pmod.pkl')
