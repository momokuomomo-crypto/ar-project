"""締切前オッズの記録。開催中にループし、各レースの締切 30/15/10/8/5/3/1 分前ごとに Odds を1回ずつ保存する。

保存先: data/odds_live/YYYY/MM/YYYY-MM-DD_{placeCode}.jsonl.gz
（1行 = 1スナップショット。gzip のメンバーを追記していくので、そのまま gzip として読める）
過去分はサイトに残らないため、この記録だけが検証用の締切前オッズになる。
"""
import datetime as dt
import gzip
import json
import time
from pathlib import Path

from .client import Client
from .collect import JST, git_commit_push, held_days
from .paths import DATA

LIVE = DATA / "odds_live"
WINDOWS = [30, 15, 10, 8, 5, 3, 1]  # 締切の何分前に撮るか
KEEP = ["statusCode", "rtwOddsList", "rfwOddsList", "rt3OddsList", "rf3OddsList", "widOddsList",
        "tnsOddsList", "fnsOddsList", "salesInfo"]


def now_jst():
    return dt.datetime.now(JST)


def live_path(date, place_code):
    return LIVE / date[:4] / date[5:7] / f"{date}_{place_code}.jsonl.gz"


def todays_races(client, today, infos=None):
    """今日の開催の (placeCode, raceNo) → 締切時刻。infos を渡すと OtherRaceInfo を入れて返す"""
    out = {}
    for pc, d, n in held_days(client, today.strftime("%Y-%m")):
        if d != today.isoformat():
            continue
        for no in range(1, n + 1):
            info = (client.post("OtherRaceInfo", pc, d, no).get("body") or {})
            if infos is not None:
                infos[(pc, no)] = info
            t = info.get("telvoteTime")
            if t:
                hh, mm = map(int, t.split(":"))
                out[(pc, no)] = dt.datetime.combine(today, dt.time(hh % 24, mm), JST) + dt.timedelta(days=hh // 24)
    return out


def snapshot(client, pc, date, no, window, close):
    j = client.post("Odds", pc, date, no)
    b = j.get("body") or {}
    rec = {"placeCode": pc, "raceDate": date, "raceNo": no, "window": window,
           "fetchedAt": now_jst().isoformat(timespec="seconds"), "telvoteTime": close.strftime("%H:%M"),
           "result": j.get("result"), "odds": {k: b.get(k) for k in KEEP}}
    path = live_path(date, pc)
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "at", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")


WET = {1: "湿", 5: "斑"}
WATCH = DATA / "watch.json"  # {"players": [{"code": "1908", "name": "岡部 聡", "when": "wet"}]}


def watch_alerts(client, today, closes, infos, programs, sent):
    """注目選手が湿・斑走路（または雨）のレースに出るとき data/alerts/YYYY-MM-DD.jsonl に書く"""
    if not WATCH.exists():
        return 0
    players = {p["code"]: p for p in json.loads(WATCH.read_text(encoding="utf-8")).get("players", [])}
    n = 0
    for (pc, no), close in sorted(closes.items(), key=lambda x: x[1]):
        if close < now_jst():
            continue
        info = infos.get((pc, no)) or {}
        code = info.get("situationCode")
        wet = code in WET or "雨" in (info.get("weather") or "")
        if not wet:
            continue
        if (pc, no) not in programs:
            programs[(pc, no)] = (client.post("Program", pc, today.isoformat(), no).get("body") or {}).get("playerList") or []
        for pl in programs[(pc, no)]:
            c = str(pl.get("playerCode"))
            if c not in players or (today, pc, no, c) in sent or pl.get("absent"):
                continue
            rec = {"date": today.isoformat(), "placeCode": pc, "placeName": info.get("placeName"), "raceNo": no,
                   "close": close.strftime("%H:%M"), "player": players[c].get("name") or pl.get("playerName"),
                   "playerCode": c, "carNo": pl.get("carNo"), "handicap": pl.get("handicap"),
                   "track": WET.get(code, "良"), "weather": info.get("weather"),
                   "notedAt": now_jst().isoformat(timespec="seconds")}
            path = DATA / "alerts" / f"{today.isoformat()}.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print("注目:", rec, flush=True)
            sent.add((today, pc, no, c))
            n += 1
    return n


def run(minutes, push=False, commit_every_min=30):
    client = Client(interval=1.0)
    end = time.time() + minutes * 60
    today = now_jst().date()
    closes, refreshed = {}, 0.0
    taken = set()
    infos, programs, sent = {}, {}, set()
    last_commit = time.time()
    while time.time() < end:
        if now_jst().date() != today:
            today = now_jst().date()
            closes, refreshed, taken = {}, 0.0, set()
            infos, programs = {}, {}
        if time.time() - refreshed > 600:  # 締切時刻の変更に備えて10分ごとに取り直す
            try:
                closes = todays_races(client, today, infos)
            except Exception as e:
                print(f"日程の取得に失敗: {e}", flush=True)
            try:
                if watch_alerts(client, today, closes, infos, programs, sent) and push:
                    git_commit_push("data: 注目選手のお知らせ")
            except Exception as e:
                print(f"注目選手の確認に失敗: {e}", flush=True)
            refreshed = time.time()
            if not closes:
                print("本日の開催なし（または終了）", flush=True)
        now = now_jst()
        for (pc, no), close in sorted(closes.items(), key=lambda x: x[1]):
            left = (close - now).total_seconds() / 60
            for w in WINDOWS:
                key = (today, pc, no, w)
                if key in taken or not (0 <= left <= w) or left < w - 2.5:
                    continue
                try:
                    snapshot(client, pc, today.isoformat(), no, w, close)
                    print(f"{today} place={pc} {no}R 締切{w}分前 保存（残り{left:.1f}分）", flush=True)
                except Exception as e:
                    print(f"失敗 place={pc} {no}R {w}分前: {e}", flush=True)
                taken.add(key)
                break  # 1回のループで1レースは1枚だけ
        if push and time.time() - last_commit > commit_every_min * 60:
            git_commit_push("data: 締切前オッズを記録")
            last_commit = time.time()
        idle = not closes or all((c - now_jst()).total_seconds() < -60 for c in closes.values())
        time.sleep(60 if idle else 20)
    if push:
        git_commit_push("data: 締切前オッズを記録")


def check(date):
    """前日の締切前オッズの記録漏れを数える。結果（raw）にあるレースごとに、記録できた時点の数を見る。"""
    from .collect import raw_path  # noqa: WPS433
    from .paths import DATA as _DATA
    missing = []
    for path in sorted((_DATA / "raw" / date[:4] / date[5:7]).glob(f"{date}_*.jsonl.gz")):
        pc = int(path.name.split("_")[1].split(".")[0])
        races = [json.loads(l)["raceNo"] for l in gzip.open(path, "rt", encoding="utf-8") if l.strip()]
        got = {}
        lp = live_path(date, pc)
        if lp.exists():
            for l in gzip.open(lp, "rt", encoding="utf-8"):
                if l.strip():
                    r = json.loads(l)
                    got.setdefault(r["raceNo"], set()).add(r["window"])
        for no in races:
            n = len(got.get(no, ()))
            if n < 3:
                missing.append((pc, no, n))
    for pc, no, n in missing:
        print(f"記録漏れ {date} place={pc} {no}R（{n}/{len(WINDOWS)}時点）")
    return missing
