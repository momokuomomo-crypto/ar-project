import pandas as pd, numpy as np
e=pd.read_pickle('e.pkl')
lap=pd.read_parquet('lap.parquet')
e=e[e.win_odds.notna() & e.o.notna()].copy()
e=e[e.groupby('race_id').win.transform('sum')==1]  # 1着が1人のレースのみ
e['ip']=1/e.win_odds
e['p_mkt']=e.ip/e.groupby('race_id').ip.transform('sum')
e['res']=e.win-e.p_mkt
# 周回: 1周目の位置と追い上げ
l1=lap[lap.lap==1][['race_id','car_no','pos']].rename(columns={'pos':'lap1'})
e=e.merge(l1,on=['race_id','car_no'],how='left')
e['lap1_rel']=(e.lap1-1)/(e.field-1)
e['gain']=e.lap1-e.o
e['lead1']=(e.lap1==1).astype(float)
e=e.sort_values(['date','place_code','race_no','car_no']).reset_index(drop=True)
g=e.groupby('player_code')
def prior_shrunk(col,mask,k):
    x=e[col].where(mask)
    s=x.groupby(e.player_code).transform(lambda v: v.shift(1).fillna(0).cumsum()) if False else None
    v=x.fillna(0); c=mask.astype(float)
    cs=v.groupby(e.player_code).cumsum()-v; cn=c.groupby(e.player_code).cumsum()-c
    return cs/(cn+k), cn
wet=e.wet==1
e['wet_res'],e['wet_n']=prior_shrunk('res',wet,10)
e['dry_res'],e['dry_n']=prior_shrunk('res',~wet,30)
e['rain_skill']=e.wet_res-e.dry_res
# 場の相性（残差）
v=e.res; cs=v.groupby([e.player_code,e.place_code]).cumsum()-v; cn=e.groupby(['player_code','place_code']).cumcount()
e['venue_res']=cs/(cn+20); e['venue_n']=cn
# 戦法: 過去の1周目位置・追い上げ
for c in ['lap1_rel','gain','lead1']:
    x=e[c].fillna(0); n=e[c].notna().astype(float)
    cs=x.groupby(e.player_code).cumsum()-x; cn=n.groupby(e.player_code).cumsum()-n
    e['h_'+c]=np.where(cn>=5, cs/cn.clip(lower=1), np.nan)
# 直近8走の残差・勝ち方
e['r8_res']=g.res.transform(lambda s: s.shift(1).rolling(8,min_periods=4).mean())
e['r8_gain']=g.gain.transform(lambda s: s.shift(1).rolling(8,min_periods=4).mean())
# 場慣れ: 直近8走のうち同じ場の割合（既存 r8_same_place）、直近30日の同場出走数
e['dt']=pd.to_datetime(e.date)
e['trial_rel']=(e.trial_rank-1)/(e.field-1)
e['ym']=e.date.str[:7]
def period(d):
    if d<'2024-01': return 'warm'
    if d<'2025-07': return 'dev'
    if d<'2026-03': return 'val1'
    return 'val2'
e['period']=e.date.map(period)
e.to_pickle('f.pkl')
print(e.period.value_counts(), e[['rain_skill','venue_res','h_gain','r8_res','trial_rel','lap1']].describe().T)
