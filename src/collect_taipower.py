"""Every 5-10 min: save Taipower's live per-unit feed.

Outputs (times in Taiwan time, UTC+8):
  $DATA_DIR/raw/taipower_live/YYYY-MM.csv    every wind unit, with Taipower's remark (備註)
  $DATA_DIR/raw/taipower_totals/YYYY-MM.csv  per fuel type: unit count, capacity, net MW
                                             (solar, gas, ... and their sum ~ system demand:
                                              curtailment-risk features for the model)
Skips writing if the feed's timestamp has not changed since the last run.
"""
import csv, html, json, re, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
from config import RAW, TAIPOWER_LIVE_URLS, USER_AGENT, SITE_UNIT_NAME, ensure_dirs

OUT_DIR = RAW / "taipower_live"
TOT_DIR = RAW / "taipower_totals"
STATE = OUT_DIR / "_last_data_time.txt"
FIELDS = ["data_time_tw", "fetched_utc", "fuel", "group", "unit", "capacity_mw", "net_mw", "remark"]
TOT_FIELDS = ["data_time_tw", "fetched_utc", "fuel", "units", "capacity_mw", "net_mw"]

def clean(s):
    return html.unescape(re.sub(r"<[^>]+>", "", str(s))).strip()

def to_float(s):
    m = re.match(r"^\s*(-?\d+(?:\.\d+)?)", str(s))
    return float(m.group(1)) if m else None

def parse(payload):
    """Return (data_time 'YYYY-MM-DD HH:MM', wind_rows, totals). Handles both feed formats:
    official open data: {"DateTime": "...T09:30:00", "aaData": [{"機組類型":..., "機組名稱":..., ...}]}
    website genary.json: {"": "2026-12-07 15:00", "aaData": [[type, group, name, cap, net, %, remark]]}"""
    raw_time = payload.get("DateTime") or payload.get("") or payload.get("time") or ""
    data_time = raw_time.replace("T", " ")[:16]
    rows, totals = [], {}
    for r in payload.get("aaData", []):
        if isinstance(r, dict):
            fuel, group, unit = r.get("機組類型", ""), "", r.get("機組名稱", "")
            cap, net, remark = r.get("裝置容量(MW)", ""), r.get("淨發電量(MW)", ""), r.get("備註", "")
        else:
            fuel, group, unit, cap, net = r[0], r[1], r[2], r[3], r[4]
            remark = r[6] if len(r) > 6 else ""
        fuel, unit = clean(fuel), clean(unit)
        if not fuel or "小計" in unit:          # subtotal rows: we sum units ourselves
            continue
        cap_f, net_f = to_float(clean(cap)), to_float(clean(net))
        t = totals.setdefault(fuel, {"fuel": fuel, "units": 0, "capacity_mw": 0.0, "net_mw": 0.0})
        t["units"] += 1
        t["capacity_mw"] += cap_f or 0.0
        t["net_mw"] += net_f or 0.0
        if "風" in fuel or "Wind" in fuel:
            rows.append({"fuel": fuel, "group": clean(group), "unit": unit,
                         "capacity_mw": cap_f, "net_mw": net_f, "remark": clean(remark)})
    tot = [{**t, "capacity_mw": round(t["capacity_mw"], 1), "net_mw": round(t["net_mw"], 1)}
           for t in totals.values()]
    if tot:
        tot.append({"fuel": "ALL", "units": sum(t["units"] for t in tot),
                    "capacity_mw": round(sum(t["capacity_mw"] for t in tot), 1),
                    "net_mw": round(sum(t["net_mw"] for t in tot), 1)})
    return data_time, rows, tot

def fetch(waits=(10, 20, 40), timeout=25):
    """Try each live URL in turn; the official one up to 4 times (waits 10/20/40 s, spread
    over ~3 min, because Taipower sometimes stalls TLS handshakes from GitHub's servers).
    Return the first JSON payload. Raise if all fail."""
    errors = []
    for url in TAIPOWER_LIVE_URLS:
        for i in range(len(waits) + 1):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    return json.loads(resp.read().decode("utf-8-sig"))
            except Exception as e:      # HTTP 403, timeout, bad JSON...
                errors.append(f"{url} -> {e}")
                print(f"WARN try {i + 1} {url} -> {e}", file=sys.stderr)
                if "403" in str(e) or i == len(waits):
                    break               # refused: retrying won't help
                time.sleep(waits[i])
    raise RuntimeError("all Taipower URLs failed: " + " | ".join(errors))

STALE_AFTER = timedelta(minutes=30)     # feed is 10-min + a few minutes' lag

def last_saved_age():
    """Age of the newest saved reading (Taiwan time), or None if nothing saved yet."""
    if not STATE.exists():
        return None
    try:
        last = datetime.strptime(STATE.read_text().strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        return None
    now_tw = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=8)
    return now_tw - last

def append(path, fields, records):
    """Append records; if the file has an older header, rewrite it with the new columns first."""
    if path.exists():
        with path.open(newline="", encoding="utf-8") as f:
            old = list(csv.DictReader(f))
            f.seek(0)
            header = next(csv.reader(f), [])
        if header != fields:
            with path.open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
                w.writeheader(); w.writerows(old)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if new: w.writeheader()
        w.writerows(records)

def main():
    ensure_dirs(); OUT_DIR.mkdir(parents=True, exist_ok=True); TOT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        payload = fetch()
    except RuntimeError as e:
        age = last_saved_age()
        if age is not None and age <= STALE_AFTER:
            # a missed run is covered by the next one (runs every 5 min, feed every 10 min)
            print(f"::warning::Taipower unreachable this run; last reading {int(age.total_seconds() // 60)} min old, so no data lost yet")
            return 0
        print(f"::error::No Taipower reading saved for {age} - data is being lost", file=sys.stderr)
        raise
    data_time, rows, totals = parse(payload)
    if not data_time or not rows:
        print("ERROR: feed returned no time or no wind rows", file=sys.stderr); return 1
    if STATE.exists() and STATE.read_text().strip() == data_time:
        print(f"unchanged {data_time}"); return 0
    fetched = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    stamp = {"data_time_tw": data_time, "fetched_utc": fetched}
    append(OUT_DIR / f"{data_time[:7]}.csv", FIELDS, [{**stamp, **r} for r in rows])
    append(TOT_DIR / f"{data_time[:7]}.csv", TOT_FIELDS, [{**stamp, **t} for t in totals])
    STATE.write_text(data_time)
    site = next((r for r in rows if r["unit"] == SITE_UNIT_NAME), None)
    allrow = next((t for t in totals if t["fuel"] == "ALL"), {})
    print(f"saved {data_time}: {len(rows)} wind units; {SITE_UNIT_NAME} = {site['net_mw'] if site else 'NOT FOUND'} MW"
          f" (remark: {site['remark'] if site else '-'}); all units = {allrow.get('net_mw')} MW")
    return 0 if site else 2

if __name__ == "__main__":
    sys.exit(main())
