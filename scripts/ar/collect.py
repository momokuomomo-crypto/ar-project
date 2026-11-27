"""開催日ごとに 4 種類の JSON（天候/出走表/オッズ/結果）を取り、生データとして保存する。

保存先: data/raw/YYYY/MM/YYYY-MM-DD_{placeCode}.jsonl.gz （1行 = 1レース）
既に保存済みの日は飛ばすので、途中で止まっても再実行で続きから取れる。
"""
import datetime as dt
import gzip
import json
import subprocess
import time
from pathlib import Path

from .client import Client

from .paths import DATA, DATA_REPO, ROOT  # noqa: F401

RAW = DATA / "raw"
ENDPOINTS = ["OtherRaceInfo", "Program", "Odds", "RaceResult"]
JST = dt.timezone(dt.timedelta(hours=9))


def today_jst():
    return dt.datetime.now(JST).date()


def raw_path(date, place_code):
    return RAW / date[:4] / date[5:7] / f"{date}_{place_code}.jsonl.gz"


def held_days(client, ym):
    """その月の開催 (placeCode, date, 最終レース番号) の一覧。
    当日・直近は暦の finalRaceNo が空のことがあるので、その場合は 1R の OtherRaceInfo から取る。"""
    cal = client.calendar(ym)
    out = []
    for p in cal.get("body") or []:
        for c in p.get("calendar") or []:
            race = c.get("race") or {}
            d = c.get("date", "")
            if not race or not race.get("liveStartTime") or not d.startswith(ym) or d > today_jst().isoformat():
                continue
            n = race.get("finalRaceNo")
            if not n:
                info = client.post("OtherRaceInfo", p["placeCode"], d, 1).get("body") or {}
                n = info.get("finalRaceNo")
            if n:
                out.append((p["placeCode"], d, int(n)))
    return sorted(set(out))


def collect_day(client, place_code, date, n_races):
    lines = []
    for no in range(1, n_races + 1):
        rec = {"placeCode": place_code, "raceDate": date, "raceNo": no}
        for ep in ENDPOINTS:
            rec[ep] = client.post(ep, place_code, date, no)
        lines.append(json.dumps(rec, ensure_ascii=False, separators=(",", ":")))
    path = raw_path(date, place_code)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    tmp.replace(path)
    return path


def months_between(d_from, d_to):
    """新しい月から古い月へ"""
    y, m = d_to.year, d_to.month
    while (y, m) >= (d_from.year, d_from.month):
        yield f"{y:04d}-{m:02d}"
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)


def git_commit_push(message):
    if not DATA.exists():
        return
    subprocess.run(["git", "add", "data"], cwd=DATA_REPO, check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=DATA_REPO).returncode == 0:
        return
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=DATA_REPO, check=True)
    for i in range(4):
        subprocess.run(["git", "pull", "-q", "--rebase", "origin", "main"], cwd=DATA_REPO)
        if subprocess.run(["git", "push", "-q", "origin", "HEAD:main"], cwd=DATA_REPO).returncode == 0:
            return
        time.sleep(5 * (i + 1))
    raise RuntimeError("push に失敗しました")


def run(d_from, d_to, budget_min=None, push=False, interval=1.0, after_month=None):
    """d_from〜d_to の開催を取る。budget_min を超えそうなら途中で止めて False を返す（全部取れたら True）。"""
    start = time.time()
    client = Client(interval=interval)
    last = min(d_to, today_jst() - dt.timedelta(days=1))
    for ym in months_between(d_from, last):
        days = [(p, d, n) for p, d, n in held_days(client, ym)
                if d_from.isoformat() <= d <= last.isoformat() and not raw_path(d, p).exists()]
        got = 0
        for p, d, n in days:
            if budget_min and (time.time() - start) / 60 > budget_min:
                if push:
                    git_commit_push(f"data: {ym} 途中まで収集")
                print(f"時間切れ: {ym} の途中で停止")
                return False
            try:
                collect_day(client, p, d, n)
                got += 1
                print(f"{d} place={p} {n}R 保存", flush=True)
            except Exception as e:  # 1日失敗しても他は続ける（次回再取得される）
                print(f"失敗 {d} place={p}: {e}", flush=True)
        if push and got:
            git_commit_push(f"data: {ym} 収集（{got}開催日）")
        if after_month:
            after_month(ym)
    return True
