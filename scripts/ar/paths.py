"""データの置き場所。AR_DATA_DIR（非公開リポジトリ ar-data のチェックアウト先）があればそこ、なければこのリポジトリ。"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_REPO = Path(os.environ.get("AR_DATA_DIR") or ROOT).resolve()
DATA = DATA_REPO / "data"
