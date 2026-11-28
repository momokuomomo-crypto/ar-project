"""選手プロフィール（身長・体重・血液型・生年月日・出身など）を data/profiles/players.csv に保存。

出走表に出た選手のうち、未取得か90日以上前に取得した選手だけ取り直す（体重は変わるので履歴も残す）。
"""
import csv
import datetime as dt
import gzip
import json

from .client import Client
from .paths import DATA

OUT = DATA / "profiles"
FIELDS = ["player_code", "player_name", "height", "weight", "blood", "birthday", "hometown",
          "graduation", "place_code", "current_rank", "fetched_at"]
REFRESH_DAYS = 90


def _known_codes():
    codes = set()
    for f in sorted((DATA / "csv").glob("entries_*.csv")):
        with open(f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r.get("player_code"):
                    codes.add(r["player_code"])
    return codes


def run(limit=400):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "players.csv"
    rows = {}
    if path.exists():
        with open(path, encoding="utf-8") as fh:
            rows = {r["player_code"]: r for r in csv.DictReader(fh)}
    today = dt.date.today()
    todo = [c for c in sorted(_known_codes())
            if c not in rows or (today - dt.date.fromisoformat(rows[c]["fetched_at"][:10])).days >= REFRESH_DAYS]
    todo = todo[:limit]
    print(f"プロフィール取得: {len(todo)} 人")
    client = Client()
    with gzip.open(OUT / "history.jsonl.gz", "at", encoding="utf-8") as hist:
        for c in todo:
            try:
                b = client.post_json("Profile", {"playerCode": c}).get("body") or {}
            except Exception as e:  # 1人失敗しても続ける
                print("失敗", c, e)
                continue
            p = b.get("profile") or b
            if not p.get("playerCode"):
                continue
            now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            hist.write(json.dumps({"fetchedAt": now, "profile": p}, ensure_ascii=False) + "\n")
            rows[c] = {
                "player_code": c, "player_name": " ".join((p.get("playerName") or "").split()),
                "height": p.get("height"), "weight": p.get("weight"), "blood": p.get("blood"),
                "birthday": p.get("birthday"), "hometown": p.get("hometown"),
                "graduation": p.get("graduationCode"), "place_code": p.get("placeCode"),
                "current_rank": p.get("currentRank"), "fetched_at": now,
            }
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, FIELDS)
        w.writeheader()
        for c in sorted(rows):
            w.writerow(rows[c])
    print(f"保存: {path} ({len(rows)} 人)")
