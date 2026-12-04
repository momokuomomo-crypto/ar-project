"""使い方:
  python scripts/main.py collect --from 2023-12-01 --to 2026-11-30 [--budget-min 320] [--push]
  python scripts/main.py parse
  python scripts/main.py report
  python scripts/main.py live --minutes 300 [--push]   # 締切前オッズの記録
  python scripts/main.py profiles   # 選手の身長・体重など
  python scripts/main.py verify     # ネット由来の仮説の検証（data/verify/ に積み上げ）
"""
import argparse
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ar import collect, parse  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["collect", "parse", "report", "live", "check-live", "profiles", "verify"])
    ap.add_argument("--from", dest="d_from")
    ap.add_argument("--to", dest="d_to")
    ap.add_argument("--budget-min", type=float)
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--minutes", type=float, default=300)
    a = ap.parse_args()
    if a.cmd == "collect":
        today = collect.today_jst()
        d_to = dt.date.fromisoformat(a.d_to) if a.d_to else today - dt.timedelta(days=1)
        d_from = dt.date.fromisoformat(a.d_from) if a.d_from else d_to - dt.timedelta(days=30)
        done = collect.run(d_from, d_to, a.budget_min, a.push, a.interval)
        print("DONE" if done else "PARTIAL")
        Path("collect_status.txt").write_text("done" if done else "partial")
    elif a.cmd == "live":
        from ar import live_odds
        live_odds.run(a.minutes, a.push)
    elif a.cmd == "check-live":
        from ar import collect as c, live_odds
        d = a.d_to or (c.today_jst() - dt.timedelta(days=1)).isoformat()
        if live_odds.check(d):
            sys.exit("締切前オッズの記録漏れがあります（上の一覧）。後からは取り直せません。")
        print(f"{d} の締切前オッズは記録漏れなし")
    elif a.cmd == "verify":
        from ar import verify
        verify.run()
    elif a.cmd == "profiles":
        from ar import profiles
        profiles.run()
    elif a.cmd == "parse":
        parse.build_all()
    else:
        from ar import report
        report.main()


if __name__ == "__main__":
    main()
