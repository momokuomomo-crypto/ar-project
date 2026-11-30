import os
import gzip, json, glob, sys
import pandas as pd
from multiprocessing import Pool
RAW=os.environ["AR_DATA_DIR"]+"/data/raw"
def proc(f):
    ex=[]; tr=[]; lap=[]
    with gzip.open(f,'rt') as fh:
        for line in fh:
            d=json.loads(line)
            rid=f"{d['raceDate']}_{d['placeCode']}_{d['raceNo']}"
            o=(d.get('Odds') or {}).get('body') or {}
            for a,m in (o.get('rtwOddsList') or {}).items():
                for b,v in m.items():
                    try: ex.append((rid,int(a),int(b),float(v)))
                    except: pass
            for a,m in (o.get('rt3OddsList') or {}).items():
                for b,m2 in m.items():
                    for c,v in m2.items():
                        try: tr.append((rid,int(a),int(b),int(c),float(v)))
                        except: pass
            r=(d.get('RaceResult') or {}).get('body') or {}
            for L in (r.get('grandNoteList') or []):
                for x in L.get('rankList') or []:
                    try: lap.append((rid,int(L['lapNo']),int(x['carNo']),int(x['rank'])))
                    except: pass
    return ex,tr,lap
fs=sorted(glob.glob(RAW+"/*/*/*.jsonl.gz"))
with Pool(4) as p: res=p.map(proc,fs,chunksize=20)
ex=[x for r in res for x in r[0]]; tr=[x for r in res for x in r[1]]; lap=[x for r in res for x in r[2]]
pd.DataFrame(ex,columns=['race_id','a','b','odds']).to_parquet('ex.parquet')
pd.DataFrame(tr,columns=['race_id','a','b','c','odds']).to_parquet('tr.parquet')
pd.DataFrame(lap,columns=['race_id','lap','car_no','pos']).to_parquet('lap.parquet')
print(len(fs),len(ex),len(tr),len(lap))
