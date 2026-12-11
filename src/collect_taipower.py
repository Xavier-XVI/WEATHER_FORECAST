"""Every 10 min: save wind-unit rows from Taipower's live per-unit feed.

Output: $DATA_DIR/raw/taipower_live/YYYY-MM.csv (times in Taiwan time, UTC+8).
Skips writing if the feed's timestamp has not changed since the last run.
"""
import csv, html, json, re, sys, urllib.request
from datetime import datetime, timezone
from config import RAW, TAIPOWER_LIVE_URLS, USER_AGENT, SITE_UNIT_NAME, ensure_dirs

OUT_DIR = RAW / "taipower_live"
STATE = OUT_DIR / "_last_data_time.txt"
FIELDS = ["data_time_tw", "fetched_utc", "fuel", "group", "unit", "capacity_mw", "net_mw"]

def clean(s):
    return html.unescape(re.sub(r"<[^>]+>", "", str(s))).strip()

def to_float(s):
    m = re.match(r"^\s*(-?\d+(?:\.\d+)?)", str(s))
    return float(m.group(1)) if m else None

def parse(payload):
    """Return (data_time 'YYYY-MM-DD HH:MM', rows). Handles both feed formats:
    official open data: {"DateTime": "...T09:30:00", "aaData": [{"機組類型":..., "機組名稱":..., ...}]}
    website genary.json: {"": "2026-12-07 15:00", "aaData": [[type, group, name, cap, net, ...]]}"""
    raw_time = payload.get("DateTime") or payload.get("") or payload.get("time") or ""
    data_time = raw_time.replace("T", " ")[:16]
    rows = []
    for r in payload.get("aaData", []):
        if isinstance(r, dict):
            fuel, group, unit = r.get("機組類型", ""), "", r.get("機組名稱", "")
            cap, net = r.get("裝置容量(MW)", ""), r.get("淨發電量(MW)", "")
        else:
            fuel, group, unit, cap, net = r[0], r[1], r[2], r[3], r[4]
        fuel, unit = clean(fuel), clean(unit)
        if "風" not in fuel and "Wind" not in fuel:
            continue
        if "小計" in unit:          # subtotal row
            continue
        rows.append({"fuel": fuel, "group": clean(group), "unit": unit,
                     "capacity_mw": to_float(clean(cap)), "net_mw": to_float(clean(net))})
    return data_time, rows

def fetch():
    """Try each live URL in turn; return the first JSON payload. Raise if all fail."""
    errors = []
    for url in TAIPOWER_LIVE_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8-sig"))
        except Exception as e:      # HTTP 403, timeout, bad JSON...
            errors.append(f"{url} -> {e}")
            print(f"WARN {url} -> {e}", file=sys.stderr)
    raise RuntimeError("all Taipower URLs failed: " + " | ".join(errors))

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
