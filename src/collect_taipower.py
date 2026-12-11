"""Every 10 min: save wind-unit rows from Taipower's live per-unit feed.

Output: $DATA_DIR/raw/taipower_live/YYYY-MM.csv (times in Taiwan time, UTC+8).
Skips writing if the feed's timestamp has not changed since the last run.
"""
import csv, html, json, re, sys, urllib.request
from datetime import datetime, timezone
from config import RAW, TAIPOWER_LIVE_URL, USER_AGENT, SITE_UNIT_NAME, ensure_dirs

OUT_DIR = RAW / "taipower_live"
STATE = OUT_DIR / "_last_data_time.txt"
FIELDS = ["data_time_tw", "fetched_utc", "fuel", "group", "unit", "capacity_mw", "net_mw"]

def clean(s):
    return html.unescape(re.sub(r"<[^>]+>", "", str(s))).strip()

def to_float(s):
    m = re.match(r"^\s*(-?\d+(?:\.\d+)?)", str(s))
    return float(m.group(1)) if m else None

def parse(payload):
    """Return (data_time, rows) from a genary.json payload."""
    data_time = payload.get("") or payload.get("time") or ""
    rows = []
    for r in payload.get("aaData", []):
        fuel = clean(r[0])
        if "風" not in fuel and "Wind" not in fuel:
            continue
        unit = clean(r[2])
        if "小計" in unit:          # subtotal row
            continue
        rows.append({"fuel": fuel, "group": clean(r[1]), "unit": unit,
                     "capacity_mw": to_float(clean(r[3])), "net_mw": to_float(clean(r[4]))})
    return data_time, rows

def fetch():
    req = urllib.request.Request(TAIPOWER_LIVE_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8-sig"))

def main():
    ensure_dirs(); OUT_DIR.mkdir(parents=True, exist_ok=True)
    data_time, rows = parse(fetch())
    if not data_time or not rows:
        print("ERROR: feed returned no time or no wind rows", file=sys.stderr); return 1
    if STATE.exists() and STATE.read_text().strip() == data_time:
        print(f"unchanged {data_time}"); return 0
    fetched = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = OUT_DIR / f"{data_time[:7]}.csv"
    new = not out.exists()
    with out.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new: w.writeheader()
        for r in rows:
            w.writerow({"data_time_tw": data_time, "fetched_utc": fetched, **r})
    STATE.write_text(data_time)
    site = next((r for r in rows if r["unit"] == SITE_UNIT_NAME), None)
    print(f"saved {data_time}: {len(rows)} wind units; {SITE_UNIT_NAME} = {site['net_mw'] if site else 'NOT FOUND'} MW")
    return 0 if site else 2

if __name__ == "__main__":
    sys.exit(main())
