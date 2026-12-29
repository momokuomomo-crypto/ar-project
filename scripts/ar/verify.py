"""ネットで集めた仮説の検証（回を重ねて積み上げる）。

  A. 締切直前のオッズ急落: 締切5分前→1分前（実際に買える 8分前→3分前、代用の10分前→3分前も）に単勝オッズが下がった選手の回収率（払戻は確定オッズ）
  B. 場ごとの雨走路のクセ: 湿・斑走路で 軽ハン／地元／1周目先頭／追い上げ が場ごとにどう効くか
  C. 2番人気×最軽ハンの複勝（2026-12-06 の回収率の検証で残った候補）: 確定オッズの人気では 2024〜2026 で約102〜104%。
     締切3分前の人気で選んでも同じかを、締切前オッズが溜まるほど確かめる

実行するたびに data/verify/ に
  YYYY-MM-DD.md   … その日の結果
  ledger.csv      … 主要な条件の結果を1行ずつ追記（回ごとの推移を見る用）
を書く。A は締切前オッズが溜まるほどサンプルが増える。
"""
import datetime as dt
import glob
import gzip
import json

import numpy as np
import pandas as pd

from .backtest import bootstrap_ci, load
from .paths import DATA

OUT = DATA / "verify"
WET = {1: "湿", 5: "斑"}
PLACES = {2: "川口", 3: "伊勢崎", 4: "浜松", 5: "飯塚", 6: "山陽"}


def stat(sel):
    n = len(sel)
    if n == 0:
        return dict(n=0, win=np.nan, roi=np.nan, lo=np.nan, hi=np.nan)
    lo, hi = bootstrap_ci(sel)
    return dict(n=n, win=round(sel.win.mean() * 100, 1),
                roi=round((sel.win * sel.win_odds).sum() / n * 100, 1), lo=lo, hi=hi)


def fmt(s):
    if s["n"] == 0:
        return "0件"
    ci = "" if np.isnan(s["lo"]) else f"（90%幅 {s['lo']:.0f}〜{s['hi']:.0f}%）"
    return f"{s['n']}件・勝率{s['win']}%・回収率{s['roi']}%{ci}"


# ---------- A. 締切直前のオッズ ----------
def live_win_odds():
    rows = []
    for f in sorted(glob.glob(str(DATA / "odds_live" / "*" / "*" / "*.jsonl.gz"))):
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                tns = (r.get("odds") or {}).get("tnsOddsList") or {}
                for car, o in tns.items():
                    if o in (None, ""):
                        continue
                    rows.append((r["raceDate"], int(r["placeCode"]), int(r["raceNo"]), int(car), int(r["window"]), float(o)))
    d = pd.DataFrame(rows, columns=["date", "place_code", "race_no", "car_no", "window", "odds"])
    d = d[d.odds > 0].drop_duplicates(["date", "place_code", "race_no", "car_no", "window"], keep="last")
    return d.pivot_table(index=["date", "place_code", "race_no", "car_no"], columns="window", values="odds").reset_index()


def place_refunds():
    """複勝の払戻（100円あたり）。8車立ては3着まで、7車以下は2着まで"""
    p = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(str(DATA / "csv" / "payouts_*.csv")))])
    f = p[p.bet_name == "複勝"].copy()
    f["car_no"] = pd.to_numeric(f.combo, errors="coerce")
    return f.groupby(["date", "place_code", "race_no", "car_no"]).refund.max().rename("fuku").reset_index()


def fuku_fmt(sel):
    if len(sel) == 0:
        return "0件"
    return f"{len(sel)}件・的中{int((sel.fuku > 0).sum())}・複勝回収率{sel.fuku.mean():.1f}%"


def test_a(e, a=5, b=1):
    """締切 a 分前 → b 分前 の単勝オッズの動き別の回収率。b は実際に買える時刻に合わせる（買うのに約3分かかる）"""
    lv = live_win_odds()
    if lv.empty or a not in lv or b not in lv:
        return [f"締切{a}分前と{b}分前の両方の記録がまだありません"], []
    m = e.merge(lv, on=["date", "place_code", "race_no", "car_no"], how="inner")
    m = m.merge(place_refunds(), on=["date", "place_code", "race_no", "car_no"], how="left")
    m["fuku"] = m.fuku.fillna(0)
    m = m[m.win_odds.notna() & m[a].notna() & m[b].notna()].copy()
    m["r51"] = m[b] / m[a]
    m["r1f"] = m.win_odds / m[b]
    races = m.race_id.nunique()
    L = [f"対象: {m.date.min()}〜{m.date.max()}、{races}レース・{len(m)}人（締切{a}分前と{b}分前の両方が記録できたもの）", ""]
    L.append(f"- 全員を単勝で買った場合: {fmt(stat(m))}")
    L += ["", f"**締切{a}分前→{b}分前の単勝オッズの動き**（買う時点で分かる）", ""]
    groups = [("20%以上下がった", m.r51 <= 0.8), ("5〜20%下がった", (m.r51 > 0.8) & (m.r51 <= 0.95)),
              ("ほぼ変わらず", (m.r51 > 0.95) & (m.r51 < 1.05)), ("5%以上上がった", m.r51 >= 1.05)]
    led = []
    for name, mask in groups:
        s = stat(m[mask])
        L.append(f"- {name}: {fmt(s)}")
        led.append(("A", f"{a}分前→{b}分前 {name}", s))
    for name, mask in [(f"20%以上下がった かつ {b}分前で10倍未満", (m.r51 <= 0.8) & (m[b] < 10)),
                       (f"20%以上下がった かつ {b}分前で10倍以上", (m.r51 <= 0.8) & (m[b] >= 10))]:
        s = stat(m[mask])
        L.append(f"- {name}: {fmt(s)}")
        led.append(("A", f"{a}分前→{b}分前 {name}", s))
    # moto の仮説: 急落するのは「前人気は無かったが試走が良い／天気が合う」選手では？
    early = m[30].fillna(m.get(15)).fillna(m.get(10)) if 30 in m else m[a]
    m["pre_pop"] = early.groupby(m.race_id).rank(method="min")
    rain_fit = (m.wet == 1) & (m.r8_wet_top2 >= 0.4)
    drop = m.r51 <= 0.8
    L += ["", "**同じ選手を複勝で買った場合**", ""]
    for name, mask in [("全員", m.r51 > 0), ("20%以上下がった", m.r51 <= 0.8),
                       (f"20%以上下がった かつ {b}分前で10倍未満", (m.r51 <= 0.8) & (m[b] < 10)),
                       (f"20%以上下がった かつ {b}分前で10倍以上", (m.r51 <= 0.8) & (m[b] >= 10))]:
        x = m[mask]
        L.append(f"- {name}: {fuku_fmt(x)}")
        if len(x):
            led.append(("A3", f"複勝 {a}分前→{b}分前 {name}", dict(n=len(x), win=round((x.fuku > 0).mean() * 100, 1), roi=round(x.fuku.mean(), 1), lo=np.nan, hi=np.nan)))
    L += ["", "**急落の中身（moto の仮説: 前人気は無いが試走が良い・天気が合う選手を拾っている？）**", "",
          "| 条件 | 20%以上下がった選手 | 参考: 下がらなかった選手 |", "|---|---|---|"]
    for name, mask in [("試走1〜3位", m.trial_rank <= 3), ("試走4位以下", m.trial_rank > 3),
                       ("良走路", m.wet == 0), ("湿・斑走路", m.wet == 1),
                       ("湿・斑で直近の雨2連対率40%以上（雨が合う）", rain_fit),
                       ("前人気4番手以下（締切30分前）", m.pre_pop >= 4),
                       ("前人気4番手以下 かつ 試走1〜3位", (m.pre_pop >= 4) & (m.trial_rank <= 3)),
                       ("前人気4番手以下 かつ 試走4位以下", (m.pre_pop >= 4) & (m.trial_rank > 3))]:
        s1, s0 = stat(m[drop & mask]), stat(m[~drop & mask])
        L.append(f"| {name} | {fmt(s1)} | {fmt(s0)} |")
        led.append(("A2", f"急落 {name}" if (a, b) == (5, 1) else f"急落{a}→{b} {name}", s1))
    L += ["", f"**参考: {b}分前→確定オッズの動き**（買う時点では分からない。最後の{b}分にどれだけ票が動くかの目安）", ""]
    for name, mask in [("20%以上下がった", m.r1f <= 0.8), ("ほぼ変わらず", (m.r1f > 0.95) & (m.r1f < 1.05)), ("20%以上上がった", m.r1f >= 1.2)]:
        L.append(f"- {name}: {fmt(stat(m[mask]))}")
    return L, led


# ---------- B. 場ごとの雨走路 ----------
def lap1_positions():
    rows = []
    for f in sorted(glob.glob(str(DATA / "raw" / "*" / "*" / "*.jsonl.gz"))):
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                b = ((r.get("RaceResult") or {}).get("body")) or {}
                laps = [x for x in (b.get("grandNoteList") or []) if x.get("rankList")]
                if not laps:
                    continue
                first = min(laps, key=lambda x: x["lapNo"])
                for x in first["rankList"]:
                    try:
                        rows.append((r["raceDate"], int(r["placeCode"]), int(r["raceNo"]), int(x["carNo"]), int(x["rank"])))
                    except (TypeError, ValueError, KeyError):
                        pass
    return pd.DataFrame(rows, columns=["date", "place_code", "race_no", "car_no", "lap1"])


def test_b(e):
    races = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(str(DATA / "csv" / "races_*.csv")))])
    races = races[["date", "place_code", "race_no", "start_time"]]
    e = e.merge(races, on=["date", "place_code", "race_no"], how="left").merge(lap1_positions(), on=["date", "place_code", "race_no", "car_no"], how="left")
    e = e[e.track_code.isin([0, 1, 5]) & e.win_odds.notna() & (e.win_odds > 0)].copy()
    e["cond"] = np.where(e.track_code == 0, "良", "湿・斑")
    hmin = e.groupby("race_id").handicap.transform("min")
    hmax = e.groupby("race_id").handicap.transform("max")
    e["light"] = (e.handicap == hmin) & (hmin < hmax)
    e["heavy"] = (e.handicap == hmax) & (hmin < hmax)
    e["gain"] = e.lap1 - e.o
    e["year"] = e.date.str[:4]
    hh = pd.to_numeric(e.start_time.astype(str).str[:2], errors="coerce")
    e["midnight"] = (e.place_code == 6) & (hh >= 20)
    e["place_code"] = e.place_code.replace({12: 2})

    led = []
    L = [f"対象: {e.date.min()}〜{e.date.max()}、良 {e[e.cond=='良'].race_id.nunique()}レース・湿/斑 {e[e.cond!='良'].race_id.nunique()}レース", ""]
    L += ["### B1. 最軽ハンデ（そのレースで一番前から出る組）を単勝で買う", ""]
    L += ["| 場 | 良 | 湿・斑 |", "|---|---|---|"]
    for pc, pn in PLACES.items():
        cells = []
        for c in ["良", "湿・斑"]:
            s = stat(e[(e.place_code == pc) & (e.cond == c) & e.light])
            cells.append(fmt(s))
            led.append(("B1", f"{pn} {c} 最軽ハン", s))
        L.append(f"| {pn} | {cells[0]} | {cells[1]} |")
    L += ["", "### B2. 地元選手を単勝で買う", "", "| 場 | 良 | 湿・斑 |", "|---|---|---|"]
    for pc, pn in PLACES.items():
        cells = []
        for c in ["良", "湿・斑"]:
            s = stat(e[(e.place_code == pc) & (e.cond == c) & (e.is_home == 1)])
            cells.append(fmt(s))
            led.append(("B2", f"{pn} {c} 地元", s))
        L.append(f"| {pn} | {cells[0]} | {cells[1]} |")
    L += ["", "### B3. 前残りか追い込みか（レース後に分かる指標。場のクセの確認用）", "",
          "1周目先頭の勝率＝前残りの強さ。最重ハンデ組の平均追い上げ（1周目の順位−着順）＝追い込みの効き。", "",
          "| 場 | 1周目先頭の勝率 良 | 同 湿・斑 | 最重ハン平均追い上げ 良 | 同 湿・斑 |", "|---|---|---|---|---|"]
    rows_b3 = [(pn, e.place_code == pc) for pc, pn in PLACES.items()] + [("山陽ミッドナイト", e.midnight)]
    for pn, pm in rows_b3:
        cells = []
        for c in ["良", "湿・斑"]:
            x = e[pm & (e.cond == c) & (e.lap1 == 1)]
            cells.append(f"{x.win.mean()*100:.0f}%（{len(x)}）" if len(x) else "-")
        for c in ["良", "湿・斑"]:
            x = e[pm & (e.cond == c) & e.heavy & e.gain.notna()]
            cells.append(f"{x.gain.mean():+.2f}人（{len(x)}）" if len(x) else "-")
        L.append(f"| {pn} | " + " | ".join(cells) + " |")
    L += ["", "### B4. 年ごとの安定性（湿・斑での回収率。年によって逆転するなら偶然の可能性が高い）", "",
          "| 条件 | " + " | ".join(sorted(e.year.unique())) + " |", "|---|" + "---|" * e.year.nunique()]
    for pc, pn in PLACES.items():
        for lab, mk in [("最軽ハン", e.light), ("地元", e.is_home == 1)]:
            cells = []
            for y in sorted(e.year.unique()):
                s = stat(e[(e.place_code == pc) & (e.cond == "湿・斑") & mk & (e.year == y)])
                cells.append(f"{s['roi']}%（{s['n']}）" if s["n"] else "-")
            L.append(f"| {pn} {lab} | " + " | ".join(cells) + " |")
    return L, led


# ---------- C. 2番人気×最軽ハンの複勝 ----------
def test_c(e):
    e = e[e.win_odds.notna() & (e.win_odds > 0)].merge(place_refunds(), on=["date", "place_code", "race_no", "car_no"], how="left")
    e["fuku"] = e.fuku.fillna(0)
    e["light"] = e.handicap == e.groupby("race_id").handicap.transform("min")
    e["year"] = e.date.str[:4]
    led = []
    L = ["2番人気で、そのレースで一番前（最軽ハンデ）から出る選手の複勝を100円ずつ買った場合。", "",
         "**確定オッズの人気で選んだ場合**（買う時点の人気とはずれる）", "", "| 年 | 件数 | 的中率 | 複勝回収率 |", "|---|---|---|---|"]
    fin = e[e.light & (e.pop_rank == 2)]
    for y, x in fin.groupby("year"):
        L.append(f"| {y} | {len(x)} | {(x.fuku > 0).mean()*100:.0f}% | {x.fuku.mean():.1f}% |")
    # 2026-12-28 の探索で3年とも100%超だった2つ。40条件から選んだ未確認の仮説として分けて追う
    L += ["", "**分割（未確認の仮説。確定オッズ2023-12〜2026-12の探索で3年とも100%超: 飯塚・地元選手）**", "",
          "| 条件 | 年 | 件数 | 的中率 | 複勝回収率 |", "|---|---|---|---|---|"]
    for nm, mk in [("飯塚", fin.place_code == 5), ("地元選手", fin.is_home == 1)]:
        for y, x in fin[mk].groupby("year"):
            L.append(f"| {nm} | {y} | {len(x)} | {(x.fuku > 0).mean()*100:.0f}% | {x.fuku.mean():.1f}% |")
    lv = live_win_odds()
    L += ["", "**締切前オッズの人気で選んだ場合**（実際に買える形。記録がある日だけ）", ""]
    for w in (8, 5, 3, 1):
        if w not in lv:
            continue
        x = lv[["date", "place_code", "race_no", "car_no", w]].dropna()
        x = x[x[w] > 0].copy()
        x["lr"] = x.groupby(["date", "place_code", "race_no"])[w].rank(method="min")
        m = x.merge(e, on=["date", "place_code", "race_no", "car_no"])
        sel = m[m.light & (m.lr == 2)]
        same = int((sel.pop_rank == 2).sum())
        L.append(f"- 締切{w}分前の2番人気: {fuku_fmt(sel)}（確定でも2番人気だったのは{same}件）")
        if len(sel):
            led.append(("C", f"2番人気×最軽ハン 複勝 {w}分前の人気", dict(n=len(sel), win=round((sel.fuku > 0).mean() * 100, 1), roi=round(sel.fuku.mean(), 1), lo=np.nan, hi=np.nan)))
        for nm, mk in [("飯塚", sel.place_code == 5), ("地元選手", sel.is_home == 1)]:
            x = sel[mk]
            L.append(f"  - うち{nm}: {fuku_fmt(x)}")
            if len(x):
                led.append(("C", f"2番人気×最軽ハン 複勝 {w}分前の人気 {nm}", dict(n=len(x), win=round((x.fuku > 0).mean() * 100, 1), roi=round(x.fuku.mean(), 1), lo=np.nan, hi=np.nan)))
    return L, led


def run():
    e = load()
    today = dt.date.today().isoformat()
    a, led_a = [], []
    for wa, wb, note in [(5, 1, "（締切1分前に見る）"), (8, 3, "（買うのに3分かかる前提。8分前は2026-12-05から記録）"),
                         (10, 3, "（8分前が溜まるまでの代用）"), (5, 3, "（3分前に見て買う、短い間隔の版）")]:
        la, ld = test_a(e, wa, wb)
        a += [f"### A-{wa}→{wb} {note}", ""] + la + [""]
        led_a += ld
    b, led_b = test_b(e)
    c, led_c = test_c(e)
    led_b = led_b + led_c
    base = stat(e[e.win_odds.notna() & (e.win_odds > 0)])
    md = [f"# 仮説の検証 {today}", "", f"基準: 全選手を単勝で買った回収率 {fmt(base)}", "",
          "## A. 締切直前のオッズ急落", ""] + a + ["", "## B. 場ごとの雨走路のクセ", ""] + b + ["", "## C. 2番人気×最軽ハンの複勝", ""] + c
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{today}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    rows = [dict(run_date=today, test=t, condition=c, **s) for t, c, s in led_a + led_b]
    path = OUT / "ledger.csv"
    df = pd.DataFrame(rows)
    if path.exists():
        old = pd.read_csv(path)
        df = pd.concat([old[old.run_date != today], df])
    df.to_csv(path, index=False)
    print("\n".join(md))
