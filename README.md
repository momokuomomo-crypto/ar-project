# ar-project

> 収集したデータは非公開リポジトリ **ar-data** に保存する（このリポジトリはコードのみ）。autorace.jp の利用規約で無許可の公開・頒布が禁止されているため。
> Actions は Secret `AR_DATA_TOKEN`（ar-data の Contents: Read and write を持つトークン）で ar-data をチェックアウトして書き込む。

オートレース（autorace.jp）の出走表・オッズ・結果・天候を自動で集め、
選手の得意走路・地元・車番などを集計し、予想・検証につなげるためのリポジトリ。
競艇版 br-project / 競馬版 kb-project と同じ方式（GitHub Actions で収集し、このリポジトリへ保存）。

## データ（ar-data 側）

| 場所 | 中身 |
|---|---|
| `data/raw/YYYY/MM/YYYY-MM-DD_{場コード}.jsonl.gz` | 生データ。1行＝1レースで、公式APIの4種類（OtherRaceInfo＝天候・走路／Program＝出走表／Odds＝確定オッズ全賭式／RaceResult＝結果・払戻・周回順位）をそのまま保存 |
| `data/csv/races_YYYY.csv` | 1行＝1レース（天候・気温・湿度・走路温度・走路状況・距離・グレード） |
| `data/csv/entries_YYYY.csv` | 1行＝1選手×1レース（選手コード・所属場・地元か・ランク・ハンデ・試走T・競走T・ST・着順・単勝オッズ・車名） |
| `data/csv/payouts_YYYY.csv` | 1行＝1払戻（賭式・組番・払戻金・人気・的中票数） |
| `data/odds_live/YYYY/MM/YYYY-MM-DD_{場コード}.jsonl.gz` | 締切前オッズ。各レースの締切 30/15/10/8/5/3/1 分前に全賭式のオッズを保存（過去分はサイトに残らないので、2026-11-28 以降のみ） |
| `data/verify/` | ネット由来の仮説の検証（`main.py verify`）。日付ごとの結果 `YYYY-MM-DD.md` と、回ごとの推移を追う `ledger.csv`。毎朝の収集のあとに自動で更新 |
| `data/report/` | 集計（車番別、湿・斑走路に強い選手、地元に強い選手、ランク別、人気順別、人気上位3人で決まる率） |

場コード: 2 川口 / 3 伊勢崎 / 4 浜松 / 5 飯塚 / 6 山陽 / 12 川口（2回目開催）。走路状況: 0 良 / 1 湿 / 5 斑 ほか。

## 自動実行

- `10 Daily collect`：毎朝6時（日本時間）に直近30日分の取りこぼしを取り直し、CSVと集計を更新
- `11 Live odds`：開催時間帯（9:30〜翌0:30）に締切前オッズを記録
- `12 Backfill`：`.github/backfill.json` の期間を新しい月から取る。5時間半ごとに区切って自動で続きを再開する

サイトへの負荷に配慮し、1秒に1件だけ取得する。

## 手元で動かす

```
pip install -r scripts/requirements.txt
export AR_DATA_DIR=../ar-data   # ar-data のチェックアウト先（省略時はこのリポジトリ内の data/）
python scripts/main.py collect --from 2025-11-01 --to 2025-11-07
python scripts/main.py parse
python scripts/main.py report
```
