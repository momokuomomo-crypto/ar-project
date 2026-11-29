"""回収率の検証（単勝）。特徴量はすべて「そのレースより前」のデータだけで作る。

期間の使い分け（多数の検証で偶然の当たりを拾わないため）:
  開発期間  … ルールを探す・調整する
  検証期間  … 開発期間で決めたルールを1回だけ当てる（ここで調整しない）
"""
import glob

import numpy as np
import pandas as pd

from .paths import DATA

WET = {1, 5}


def load():
    e = pd.concat([pd.read_csv(f, dtype={"player_code": str}, low_memory=False) for f in sorted(glob.glob(str(DATA / "csv" / "entries_*.csv")))])
    e = e[e.absent != 1].copy()
    for c in ["trial_time", "win_odds", "handicap", "race_time", "st", "track_code"]:
        e[c] = pd.to_numeric(e[c], errors="coerce")
    e["o"] = pd.to_numeric(e["order"], errors="coerce")
    e["win"] = (e.o == 1).astype(int)
    e["top2"] = (e.o <= 2).astype(int)
    e["wet"] = e.track_code.isin(WET).astype(int)
    e["race_id"] = e.date + "_" + e.place_code.astype(str) + "_" + e.race_no.astype(str)
    e = e.sort_values(["date", "place_code", "race_no", "car_no"]).reset_index(drop=True)
    # 試走: レース内順位（小さいほど速い）と、本人の過去平均との差
    e["trial_rank"] = e.groupby("race_id").trial_time.rank(method="min")
    e["field"] = e.groupby("race_id").car_no.transform("count")
    e["pop_rank"] = e.groupby("race_id").win_odds.rank(method="min")
    g = e.groupby("player_code")
    # 直近8走（そのレースより前）
    for col in ["win", "top2"]:
        e[f"r8_{col}"] = g[col].transform(lambda s: s.shift(1).rolling(8, min_periods=4).mean())
    e["r8_n"] = g.win.transform(lambda s: s.shift(1).rolling(8, min_periods=1).count())
    e["wet_top2_x"] = e.top2.where(e.wet == 1)
    e["r8_wet_top2"] = g.wet_top2_x.transform(lambda s: s.shift(1).rolling(8, min_periods=1).mean())  # 直近8回の湿・斑走路
    e["dry_top2_x"] = e.top2.where(e.wet == 0)
    e["r8_dry_top2"] = g.dry_top2_x.transform(lambda s: s.shift(1).rolling(8, min_periods=1).mean())
    e["trial_dev"] = e.trial_time - g.trial_time.transform(lambda s: s.shift(1).rolling(8, min_periods=3).mean())
    # 場の相性: その場でのこれまでの2着内率 − 全場でのこれまでの2着内率
    gp = e.groupby(["player_code", "place_code"])
    e["pl_n"] = gp.top2.cumcount()
    e["pl_top2"] = gp.top2.transform(lambda s: s.shift(1).expanding().mean())
    e["all_top2"] = g.top2.transform(lambda s: s.shift(1).expanding().mean())
    e["venue_fit"] = e.pl_top2 - e.all_top2
    e["r8_same_place"] = gp.top2.transform(lambda s: s.shift(1).rolling(8, min_periods=1).count()) / e.r8_n.clip(lower=1)
    return e


def roi(sel):
    n = len(sel)
    if n == 0:
        return dict(n=0, hit=0, hit_rate=np.nan, roi=np.nan)
    pay = (sel.win * sel.win_odds).sum()
    return dict(n=n, hit=int(sel.win.sum()), hit_rate=round(sel.win.mean() * 100, 1), roi=round(pay / n * 100, 1))


def bootstrap_ci(sel, reps=2000, seed=0):
    if len(sel) < 20:
        return (np.nan, np.nan)
    r = np.random.default_rng(seed)
    v = np.nan_to_num((sel.win * sel.win_odds).to_numpy())
    m = [v[r.integers(0, len(v), len(v))].mean() * 100 for _ in range(reps)]
    return tuple(np.round(np.percentile(m, [5, 95]), 1))
