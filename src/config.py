"""Shared settings for the Formosa 1 forecast project. Python 3.9+ standard library only."""
import os
from pathlib import Path

# --- Site: Formosa 1 / 海洋竹南 (Global Energy Monitor, WGS84, "exact") ---
SITE_NAME = "Formosa 1"
SITE_UNIT_NAME = "海洋竹南"          # unit name in Taipower feeds
SITE_LAT = 24.709718
SITE_LON = 120.815198
CAPACITY_MW = 128.0

# --- Where data goes (outside iCloud by default; override with FORMOSA_DATA_DIR) ---
DATA_DIR = Path(os.environ.get("FORMOSA_DATA_DIR", Path.home() / "FormosaForecastData"))
RAW = DATA_DIR / "raw"
LOG_DIR = DATA_DIR / "logs"

# --- Taipower endpoints (live feed: tried in order) ---
TAIPOWER_LIVE_URLS = [
    "https://service.taipower.com.tw/data/opendata/apply/file/d006001/001.json",  # official open data (data.gov.tw 8931)
    "https://www.taipower.com.tw/d006/loadGraph/loadGraph/data/genary.json",       # website feed (same numbers)
]
TAIPOWER_ARCHIVE_URL = "https://service.taipower.com.tw/data/opendata/apply/file/d006010/001.json"

# --- Open-Meteo Single Runs API (free tier = non-commercial use only) ---
OM_SINGLE_RUNS_URL = "https://single-runs-api.open-meteo.com/v1/forecast"
# (model id, first run available). Unknown ids are rejected by the API and logged, not fatal.
OM_MODELS = [
    ("ecmwf_ifs", "2024-03-14"),             # ECMWF IFS HRES 9 km (confirmed id)
    ("ecmwf_aifs025_single", "2026-04-02"),  # ECMWF AI model   [id unverified]
    ("gfs_global", "2026-04-02"),            # NOAA GFS         [id unverified]
    ("icon_global", "2026-04-02"),           # DWD ICON         [id unverified]
    ("jma_gsm", "2026-04-02"),               # JMA GSM, covers East Asia [id unverified]
]
OM_HOURLY_VARS = [
    "wind_speed_10m", "wind_direction_10m",
    "wind_speed_100m", "wind_direction_100m",
    "wind_gusts_10m", "temperature_2m", "pressure_msl",
]
RUN_HOURS_UTC = (0, 6, 12, 18)
USER_AGENT = "Mozilla/5.0 (personal research; formosa-forecast)"

def ensure_dirs():
    for d in (RAW, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)
