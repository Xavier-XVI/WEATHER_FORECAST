# Formosa 1 wind power forecast

Personal project: forecast the net output of the **Formosa 1 / 海洋竹南** offshore wind farm (128 MW, Miaoli, Taiwan) from weather forecasts.

## What runs here (GitHub Actions, free on public repos)
| Workflow | Schedule | Saves to |
|---|---|---|
| `collect_taipower.yml` | every 5 min | `data/raw/taipower_live/YYYY-MM.csv` – 10-min net MW of every Taiwan wind unit from Taipower's live feed (Taiwan time) |
| `collect_nwp.yml` | every 6 h (+ manual backfill) | `data/raw/nwp/<model>/<YYYY-MM>/<model>_<YYYYMMDDHH>.csv.gz` – one file per forecast run, hourly, lead time in hours |

Get the data any time: `git pull`, or download from GitHub.

## Data sources & licences
- Taipower per-unit generation, Open Government Data License v1 (data.gov.tw 8931).
- Open-Meteo Single Runs API (ECMWF IFS/AIFS, NOAA GFS, DWD ICON, JMA), free tier for non-commercial use; underlying ECMWF data CC-BY-4.0.

## Code
`src/config.py` site & settings · `src/collect_taipower.py` · `src/collect_nwp.py` · `src/test_offline.py` (offline tests: `cd src && FORMOSA_DATA_DIR=/tmp/t python3 test_offline.py`).
