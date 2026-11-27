"""年ごとの CSV から、ユーザーの見立て（選手の得意走路・地元・車番・人気上位）を確かめる集計を作る。

出力: data/report/*.csv と data/report/summary.md
"""
from pathlib import Path

import pandas as pd

from .paths import DATA

CSV = DATA / "csv"
OUT = DATA / "report"
MIN_WET = 15     # 湿・斑走路での最少出走数
MIN_HOME = 30    # 地元・地元外それぞれの最少出走数


def load():
    e = pd.concat([pd.read_csv(p, dtype={"player_code": str}) for p in sorted(CSV.glob("entries_*.csv"))])
    e = e[e["order"].notna() & e["absent"].isna()].copy()
    e["order"] = pd.to_numeric(e["order"], errors="coerce")
    e = e[e["order"] > 0]
    e["win"] = (e["order"] == 1).astype(int)
    e["top2"] = (e["order"] <= 2).astype(int)
    e["top3"] = (e["order"] <= 3).astype(int)
    e["wet"] = e["track_code"].isin([1, 5]).astype(int)  # 湿・斑
    return e


def zdiff(p1, n1, p2, n2):
    """2つの率の差の z 値（2 以上ならたまたまでは出にくい差の目安。選手が多いので 3 以上を確実寄りとみる）"""
    p = (p1 * n1 + p2 * n2) / (n1 + n2)
    se = (p * (1 - p) * (1 / n1 + 1 / n2)) ** 0.5
    return ((p1 - p2) / se.where(se > 0)).round(2)


def rates(g):
    return pd.Series({"出走": len(g), "1着率": g["win"].mean(), "2連対率": g["top2"].mean(), "3連対率": g["top3"].mean()})


def fmt(df):
    df = df.copy()
    for c in df.columns:
        if "率" in str(c) or "差" in str(c):
            df[c] = (df[c] * 100).round(1)
    return df


def by_car(e):
    out = {}
    out["car_all"] = e.groupby("car_no").apply(rates)
    out["car_place"] = e.groupby(["place", "car_no"]).apply(rates)
    out["car_handicap"] = e.groupby(["handicap", "car_no"]).apply(rates)
    return out


def track_players(e):
    g = e.groupby(["player_code", "player_name", "wet"]).agg(n=("win", "size"), win=("win", "mean"), top2=("top2", "mean"))
    g = g.unstack("wet")
    g.columns = [f"{a}_{'湿斑' if b else '良'}" for a, b in g.columns]
    g = g.dropna()
    g = g[g["n_湿斑"] >= MIN_WET]
    g["2連対率差(湿斑-良)"] = g["top2_湿斑"] - g["top2_良"]
    g["z"] = zdiff(g["top2_湿斑"], g["n_湿斑"], g["top2_良"], g["n_良"])
    g = g.rename(columns={"n_良": "良出走", "n_湿斑": "湿斑出走", "win_良": "良1着率", "win_湿斑": "湿斑1着率",
                          "top2_良": "良2連対率", "top2_湿斑": "湿斑2連対率"})
    return g.sort_values("z", ascending=False)


def home_players(e):
    g = e.groupby(["player_code", "player_name", "is_home"]).agg(n=("win", "size"), top2=("top2", "mean"))
    g = g.unstack("is_home")
    g.columns = [f"{a}_{'地元' if b else '地元外'}" for a, b in g.columns]
    g = g.dropna()
    g = g[(g["n_地元"] >= MIN_HOME) & (g["n_地元外"] >= MIN_HOME)]
    g["2連対率差(地元-外)"] = g["top2_地元"] - g["top2_地元外"]
    g["z"] = zdiff(g["top2_地元"], g["n_地元"], g["top2_地元外"], g["n_地元外"])
    g = g.rename(columns={"n_地元": "地元出走", "n_地元外": "地元外出走", "top2_地元": "地元2連対率", "top2_地元外": "地元外2連対率"})
    return g.sort_values("z", ascending=False)


def favorites(e):
    e = e.copy()
    e["win_odds"] = pd.to_numeric(e["win_odds"], errors="coerce")
    e = e[e["win_odds"] > 0]
    e["pop"] = e.groupby(["date", "place_code", "race_no"])["win_odds"].rank(method="first")
    top3 = e[e["pop"] <= 3].groupby(["date", "place_code", "race_no"])
    races = pd.DataFrame({"1着が人気上位3人": top3["win"].sum(), "上位3人で1-2着": top3["top2"].sum() == 2,
                          "上位3人で1-2-3着": top3["top3"].sum() == 3})
    pop_rates = e.groupby("pop").apply(rates)
    summary = pd.Series({"レース数": len(races), "1着が人気上位3人の率": races["1着が人気上位3人"].mean(),
                         "1-2着とも上位3人の率": races["上位3人で1-2着"].mean(),
                         "1-2-3着すべて上位3人の率": races["上位3人で1-2-3着"].mean()})
    return pop_rates, summary


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    e = load()
    lines = [f"# 集計（{e['date'].min()}〜{e['date'].max()}、{e.groupby(['date','place_code','race_no']).ngroups}レース）", ""]
    cars = by_car(e)
    for k, v in cars.items():
        fmt(v).to_csv(OUT / f"{k}.csv")
    lines += ["## 車番別（全体）", "", fmt(cars["car_all"]).to_markdown(), ""]
    tp = track_players(e)
    fmt(tp).to_csv(OUT / "players_wet.csv")
    lines += [f"## 湿・斑走路で成績が上がる選手 上位20（湿斑{MIN_WET}走以上、z の大きい順。z≥3 が確実寄り）", "", fmt(tp.head(20)).to_markdown(), ""]
    hp = home_players(e)
    fmt(hp).to_csv(OUT / "players_home.csv")
    lines += [f"## 地元で成績が上がる選手 上位20（地元・地元外とも{MIN_HOME}走以上、z の大きい順）", "", fmt(hp.head(20)).to_markdown(), ""]
    rank = e.groupby("rank_class").apply(rates)
    fmt(rank).to_csv(OUT / "rank_class.csv")
    lines += ["## ランク別", "", fmt(rank).to_markdown(), ""]
    pop_rates, summ = favorites(e)
    fmt(pop_rates).to_csv(OUT / "popularity.csv")
    lines += ["## 単勝人気順別", "", fmt(pop_rates).to_markdown(), "",
              "## 人気上位3人で決まる率", "", fmt(summ.to_frame("値").T).T.to_markdown(), ""]
    (OUT / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:40]))
