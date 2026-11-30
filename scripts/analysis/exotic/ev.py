import os
import pandas as pd, numpy as np, glob
pm=pd.read_pickle('pmod.pkl')
f=pd.read_pickle('f.pkl')[['race_id','car_no','p_mkt','period','wet','o','date','place_code']]
f=f.merge(pm,on=['race_id','car_no'])
races=f.groupby('race_id').agg(period=('period','first'),wet=('wet','first'),n=('car_no','count'))
# 結果（1-2-3着の車番）
r=f[f.o<=3].pivot_table(index='race_id',columns='o',values='car_no',aggfunc='first')
r.columns=['w1','w2','w3']; races=races.join(r)
pay=pd.concat([pd.read_csv(x) for x in glob.glob(os.environ['AR_DATA_DIR']+'/data/csv/payouts_*.csv')])
pay['race_id']=pay.date+'_'+pay.place_code.astype(str)+'_'+pay.race_no.astype(str)
P={}
for bt in ['rtw','rt3']:
    q=pay[pay.bet_type==bt].copy(); q['combo']=q.combo.astype(str)
    P[bt]=q.groupby(['race_id','combo']).refund.first()
pmod=f.set_index(['race_id','car_no']).p_mod; pmk=f.set_index(['race_id','car_no']).p_mkt
def build(path,cols):
    d=pd.read_parquet(path)
    d=d[d.race_id.isin(races.index)]
    for c in cols:
        d['pm_'+c]=pmod.reindex(pd.MultiIndex.from_arrays([d.race_id,d[c]])).to_numpy()
        d['pk_'+c]=pmk.reindex(pd.MultiIndex.from_arrays([d.race_id,d[c]])).to_numpy()
    d=d.dropna()
    d['ip']=1/d.odds; d['p_comb_mkt']=d.ip/d.groupby('race_id').ip.transform('sum')
    if len(cols)==2:
        hm=d.pm_a*d.pm_b/(1-d.pm_a); hk=d.pk_a*d.pk_b/(1-d.pk_a)
        d['combo']=d.a.astype(str)+'-'+d.b.astype(str)
    else:
        hm=d.pm_a*d.pm_b/(1-d.pm_a)*d.pm_c/(1-d.pm_a-d.pm_b); hk=d.pk_a*d.pk_b/(1-d.pk_a)*d.pk_c/(1-d.pk_a-d.pk_b)
        d['combo']=d.a.astype(str)+'-'+d.b.astype(str)+'-'+d.c.astype(str)
    d['ratio']=hm/hk
    adj=d.p_comb_mkt*d.ratio; d['p_adj']=adj/adj.groupby(d.race_id).transform('sum')
    d['p_harv']=hm
    rr=races.reindex(d.race_id)
    hit=(d.a.values==rr.w1.values)&(d.b.values==rr.w2.values)
    if len(cols)==3: hit&=(d.c.values==rr.w3.values)
    d['hit']=hit
    key='rtw' if len(cols)==2 else 'rt3'
    ref=P[key].reindex(pd.MultiIndex.from_arrays([d.race_id,d.combo])).to_numpy()
    d['ret']=np.where(hit, np.nan_to_num(ref, nan=0), 0)
    # 的中なのに払戻なし（同着など）→ odds*100
    d.loc[hit & np.isnan(ref),'ret']=d.odds*100
    d['period']=rr.period.values; d['wet']=rr.wet.values
    return d
ex=build('ex.parquet',['a','b']); ex.to_pickle('ex_ev.pkl')
tr=build('tr.parquet',['a','b','c']); tr.to_pickle('tr_ev.pkl')
for nm,d in [('2連単',ex),('3連単',tr)]:
    print(nm, 'races', d.race_id.nunique(), 'hits/race', d.groupby('race_id').hit.sum().mean().round(3))
    print(d.groupby('period').apply(lambda s: round(s.ret.sum()/len(s),1)).to_dict(),'全買い回収率%')
