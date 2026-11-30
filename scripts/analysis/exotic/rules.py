import pandas as pd, numpy as np, itertools
f=pd.read_pickle('f.pkl')
f=f[f.period!='warm']
F=f.set_index(['race_id','car_no'])
ex=pd.read_pickle('ex_ev.pkl'); tr=pd.read_pickle('tr_ev.pkl')
wetr=set(f[f.wet==1].race_id)
print('湿・斑レース数', {p:f[(f.wet==1)&(f.period==p)].race_id.nunique() for p in ['dev','val1','val2']})
def attach(d,cols):
    for c in cols:
        for k in ['rain_skill','wet_n','venue_res','venue_n','fam8','pop_rank','trial_rank','td','trial_dev']:
            if k=='td': continue
            d[f'{k}_{c}']=F[k].reindex(pd.MultiIndex.from_arrays([d.race_id,d[c]])).to_numpy()
    return d
ex=attach(ex[ex.race_id.isin(wetr)].copy(),['a','b'])
tr=attach(tr[tr.race_id.isin(wetr)].copy(),['a','b','c'])
def axis_ok(d,c,rs,fam,ven,trial):
    m=(d[f'rain_skill_{c}']>=rs)&(d[f'wet_n_{c}']>=5)
    if fam: m&=d[f'fam8_{c}']>=fam
    if ven is not None: m&=d[f'venue_res_{c}']>=ven
    if trial: m&=d[f'trial_rank_{c}']<=trial
    return m
def roi(s): return (round(s.ret.sum()/len(s),1) if len(s) else np.nan, len(s), int(s.hit.sum()))
rows=[]
for rs,fam,ven,trial in itertools.product([0.0,0.03,0.06,0.1],[0,0.5,0.75],[None,0.0],[0,3]):
    A=axis_ok(ex,'a',rs,fam,ven,trial)
    for kind,sel in [('2単 軸1着→全', A),
                     ('2単 軸1着→人気3以内', A&(ex.pop_rank_b<=3)),
                     ('2単 軸1着→試走3以内', A&(ex.trial_rank_b<=3)),
                     ('2単 軸2着←人気3以内', axis_ok(ex,'b',rs,fam,ven,trial)&(ex.pop_rank_a<=3))]:
        s=ex[sel]; rows.append((kind,rs,fam,ven,trial)+tuple(x for p in ['dev','val1','val2'] for x in roi(s[s.period==p])[:2]))
    A=axis_ok(tr,'a',rs,fam,ven,trial)
    for kind,sel in [('3単 軸1着→人気4以内-人気4以内', A&(tr.pop_rank_b<=4)&(tr.pop_rank_c<=4)),
                     ('3単 軸1着→全-全', A),
                     ('3単 軸1着→試走3以内-試走3以内', A&(tr.trial_rank_b<=3)&(tr.trial_rank_c<=3))]:
        s=tr[sel]; rows.append((kind,rs,fam,ven,trial)+tuple(x for p in ['dev','val1','val2'] for x in roi(s[s.period==p])[:2]))
R=pd.DataFrame(rows,columns=['kind','rain','fam','venue','trial','dev','dev_n','val1','val1_n','val2','val2_n'])
R.to_csv('rules.csv',index=False)
pd.set_option('display.width',250); pd.set_option('display.max_rows',300)
R2=R[R.dev_n>=150].sort_values('dev',ascending=False)
print(R2.head(25))
print('開発上位10の検証平均', R2.head(10)[['val1','val2']].mean().round(1).to_dict())
print(R.groupby('kind')[['dev','val1','val2']].median().round(1))
print(R2.head(25)[['kind','rain','fam','venue','trial','dev','dev_n','val1','val2','val2_n']].to_string())
# 上位ルールの払戻の偏り
def detail(kind,rs,fam,ven,trial):
    d=ex if kind.startswith('2') else tr
    A=axis_ok(d,'a',rs,fam,ven,trial)
    if kind=='3単 軸1着→人気4以内-人気4以内': sel=A&(d.pop_rank_b<=4)&(d.pop_rank_c<=4)
    elif kind=='2単 軸1着→人気3以内': sel=A&(d.pop_rank_b<=3)
    elif kind=='2単 軸1着→試走3以内': sel=A&(d.trial_rank_b<=3)
    else: sel=A
    s=d[sel]
    for p in ['dev','val1','val2']:
        q=s[s.period==p]; h=q[q.hit].ret.sort_values(ascending=False)
        print(kind,rs,fam,ven,trial,p,'races',q.race_id.nunique(),'回収',round(q.ret.sum()/max(len(q),1),1),'上位3本を除くと',round((q.ret.sum()-h.head(3).sum())/max(len(q),1),1),'最高払戻',h.head(3).tolist())
for _,r in R2.head(3).iterrows(): detail(r.kind,r.rain,r.fam,None if pd.isna(r.venue) else r.venue,r.trial)
