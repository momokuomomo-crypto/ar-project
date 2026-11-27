"""生データ (data/raw) から年ごとの CSV を作る。

data/csv/races_YYYY.csv    1行 = 1レース（天候・走路状況など）
data/csv/entries_YYYY.csv  1行 = 1選手×1レース（選手コード・所属場・地元か・ランク・ハンデ・試走・着順・単勝オッズ）
data/csv/payouts_YYYY.csv  1行 = 1払戻（賭式・組番・払戻金・人気）
"""
import csv
import gzip
import json
from pathlib import Path

from .paths import DATA

RAW = DATA / "raw"
OUT = DATA / "csv"

PLACE_NAMES = {1: "船橋", 2: "川口", 3: "伊勢崎", 4: "浜松", 5: "飯塚", 6: "山陽", 12: "川口"}
TRACK_NAMES = {0: "良", 1: "湿", 2: "風", 3: "オイル", 4: "荒", 5: "斑"}
BET_NAMES = {"tns": "単勝", "fns": "複勝", "rtw": "2連単", "rfw": "2連複", "wid": "ワイド", "rt3": "3連単", "rf3": "3連複"}

RACE_COLS = ["date", "place_code", "place", "race_no", "grade_code", "grade_name", "race_name", "distance",
             "weather", "temp", "humid", "road_temp", "track_code", "track", "start_time", "n_entries", "title"]
ENTRY_COLS = ["date", "place_code", "place", "race_no", "track_code", "track", "weather", "car_no",
              "player_code", "player_name", "belong_place_code", "belong_place", "is_home", "rank", "rank_class",
              "rank_num", "age", "graduation", "bike_name", "bike_class", "handicap", "rate2", "rate3",
              "trial_time", "trial_retry", "race_time", "st", "order", "accident", "foul", "absent", "win_odds"]
PAY_COLS = ["date", "place_code", "race_no", "bet_type", "bet_name", "combo", "refund", "pop", "votes"]


def home_code(code):
    return 2 if code == 12 else code


def body(rec, ep):
    j = rec.get(ep) or {}
    return j.get("body") if j.get("result") == "Success" else None


def parse_race(rec):
    pc, date, no = rec["placeCode"], rec["raceDate"], rec["raceNo"]
    info = body(rec, "OtherRaceInfo") or {}
    prog = body(rec, "Program") or {}
    odds = body(rec, "Odds") or {}
    res = body(rec, "RaceResult") or {}
    track_code = info.get("raceSituationCode", info.get("situationCode"))
    weather = info.get("raceWeather") or info.get("weather")
    players = prog.get("playerList") or []
    race = {
        "date": date, "place_code": pc, "place": PLACE_NAMES.get(pc, pc), "race_no": no,
        "grade_code": info.get("gradeCode"), "grade_name": info.get("gradeName"), "race_name": info.get("raceName"),
        "distance": info.get("distance"), "weather": weather,
        "temp": info.get("raceTemp") or info.get("temp"), "humid": info.get("raceHumid") or info.get("humid"),
        "road_temp": info.get("raceRoadtemp") or info.get("roadtemp"),
        "track_code": track_code, "track": TRACK_NAMES.get(track_code, track_code),
        "start_time": info.get("raceStartTime"), "n_entries": len(players), "title": info.get("title"),
    }
    result_by_car = {r["carNo"]: r for r in res.get("raceResult") or []}
    win_odds = odds.get("tnsOddsList") or {}
    entries = []
    for p in players:
        car = p.get("carNo")
        r = result_by_car.get(car, {})
        rank = p.get("rank") or ""
        cls, _, num = rank.partition("-")
        bpc = p.get("placeCode")
        entries.append({
            "date": date, "place_code": pc, "place": race["place"], "race_no": no,
            "track_code": track_code, "track": race["track"], "weather": weather, "car_no": car,
            "player_code": p.get("playerCode"), "player_name": " ".join((p.get("playerName") or "").split()),
            "belong_place_code": bpc, "belong_place": PLACE_NAMES.get(bpc, bpc),
            "is_home": int(bpc is not None and home_code(bpc) == home_code(pc)),
            "rank": rank, "rank_class": cls, "rank_num": num, "age": p.get("age"),
            "graduation": p.get("graduationCode"), "bike_name": p.get("bikeName"), "bike_class": p.get("bikeClass"),
            "handicap": p.get("handicap"), "rate2": p.get("rate2"), "rate3": p.get("rate3"),
            "trial_time": r.get("traialTime") or p.get("trialRunTime"),
            "trial_retry": r.get("traialRetryCode") or p.get("trialRetryCode"),
            "race_time": r.get("raceTime"), "st": r.get("st"), "order": r.get("order"),
            "accident": r.get("accidentName"), "foul": r.get("foulCode"), "absent": p.get("absent"),
            "win_odds": win_odds.get(str(car)),
        })
    pays = []
    for key, v in (res.get("refundInfo") or {}).items():
        if key not in BET_NAMES or not isinstance(v, dict):
            continue
        for item in v.get("list") or []:
            cars = [str(item[k]) for k in ("1thCarNo", "2thCarNo", "3thCarNo") if item.get(k) is not None]
            if not cars and item.get("carNo") is not None:
                cars = [str(item["carNo"])]
            pays.append({"date": date, "place_code": pc, "race_no": no, "bet_type": key, "bet_name": BET_NAMES[key],
                         "combo": "-".join(cars), "refund": item.get("refund"), "pop": item.get("pop"),
                         "votes": item.get("refundVotes")})
    return race, entries, pays


def iter_raw(year):
    for path in sorted((RAW / str(year)).glob("*/*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)


def build_year(year):
    OUT.mkdir(parents=True, exist_ok=True)
    races, entries, pays = [], [], []
    for rec in iter_raw(year):
        r, e, p = parse_race(rec)
        races.append(r); entries.extend(e); pays.extend(p)
    for name, cols, rows in (("races", RACE_COLS, races), ("entries", ENTRY_COLS, entries), ("payouts", PAY_COLS, pays)):
        with open(OUT / f"{name}_{year}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
    return len(races)


def build_all():
    years = sorted(int(p.name) for p in RAW.glob("[0-9][0-9][0-9][0-9]") if p.is_dir())
    for y in years:
        print(f"{y}: {build_year(y)} レース")
