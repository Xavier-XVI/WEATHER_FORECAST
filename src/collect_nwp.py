"""Archive every forecast run of several weather models for the Formosa 1 site.

Uses Open-Meteo's Single Runs API (each file = one model run with its true init time),
so the same script does both live collection and backfill. It is idempotent: runs already
saved are skipped, so re-running just fills gaps. Newest runs are fetched first.

  python3 collect_nwp.py                      # last 3 days, all models (scheduled use)
  python3 collect_nwp.py --since 2024-03-14 --models ecmwf_ifs --max-calls 2000   # backfill

Output: $DATA_DIR/raw/nwp/<model>/<YYYY-MM>/<model>_<YYYYMMDDHH>.csv.gz
"""
import argparse, csv, gzip, json, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from config import (RAW, OM_SINGLE_RUNS_URL, OM_MODELS, OM_HOURLY_VARS, RUN_HOURS_UTC,
                    SITE_LAT, SITE_LON, USER_AGENT, ensure_dirs)

NWP = RAW / "nwp"

def run_times(since, until):
    t = since.replace(minute=0, second=0, microsecond=0)
    out = []
    while t <= until:
        if t.hour in RUN_HOURS_UTC:
            out.append(t)
        t += timedelta(hours=1)
    return sorted(out, reverse=True)

def path_for(model, run):
    return NWP / model / run.strftime("%Y-%m") / f"{model}_{run:%Y%m%d%H}.csv.gz"

def load_set(p):
    return set(p.read_text().split()) if p.exists() else set()

def fetch_once(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return 200, json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read())
        except Exception:
            body = {"reason": str(e)}
        return e.code, body
    except (urllib.error.URLError, TimeoutError, OSError) as e:   # offline, DNS, timeout
        return 0, {"reason": f"network error: {e}"}

def fetch(model, run, retries=(5, 20, 60)):
    """One model run. Transient failures (network, 429, 5xx) are retried after 5, 20, 60 s."""
    q = {"latitude": SITE_LAT, "longitude": SITE_LON, "run": run.strftime("%Y-%m-%dT%H:%M"),
         "hourly": ",".join(OM_HOURLY_VARS), "models": model,
         "wind_speed_unit": "ms", "timezone": "GMT"}
    url = OM_SINGLE_RUNS_URL + "?" + urllib.parse.urlencode(q)
    code, body = fetch_once(url)
    for wait in retries:
        if code not in (0, 429, 500, 502, 503, 504):
            break
        print(f"{model} {run:%Y%m%d%H}: {code} {body.get('reason')} - retry in {wait}s", file=sys.stderr)
        time.sleep(wait)
        code, body = fetch_once(url)
    return code, body

def save(model, run, payload, p):
    h = payload["hourly"]
    times = h["time"]
    if all(h.get("wind_speed_100m", [None])[i] is None for i in range(len(times))):
        return False
    p.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(p, "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["model", "run_utc", "valid_utc", "lead_h"] + OM_HOURLY_VARS)
        for i, t in enumerate(times):
            valid = datetime.fromisoformat(t).replace(tzinfo=timezone.utc)
            lead = int((valid - run).total_seconds() // 3600)
            w.writerow([model, run.strftime("%Y-%m-%dT%H:%MZ"), valid.strftime("%Y-%m-%dT%H:%MZ"), lead]
                       + [h.get(v, [None] * len(times))[i] for v in OM_HOURLY_VARS])
    return True

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", help="YYYY-MM-DD (default: 3 days ago)")
    ap.add_argument("--models", help="comma list (default: all in config)")
    ap.add_argument("--max-calls", type=int, default=300)
    ap.add_argument("--sleep", type=float, default=0.6, help="seconds between calls")
    a = ap.parse_args()
    ensure_dirs()
    now = datetime.now(timezone.utc)
    until = now - timedelta(hours=6)          # runs need ~4–6 h before they are published
    default_since = now - timedelta(days=3)
    wanted = a.models.split(",") if a.models else [m for m, _ in OM_MODELS]
    first = dict(OM_MODELS)
    calls, summary = 0, {}
    for model in wanted:
        since = datetime.fromisoformat(a.since).replace(tzinfo=timezone.utc) if a.since else default_since
        if model in first:
            since = max(since, datetime.fromisoformat(first[model]).replace(tzinfo=timezone.utc))
        unavailable_file = NWP / model / "_unavailable.txt"
        unavailable = load_set(unavailable_file)
        saved = skipped = missing = 0
        rejected = 0   # consecutive HTTP 400s; 3 in a row => model id wrong or API changed
        for run in run_times(since, until):
            key = run.strftime("%Y%m%d%H")
            p = path_for(model, run)
            if p.exists() or key in unavailable:
                skipped += 1; continue
            if calls >= a.max_calls:
                break
            code, payload = fetch(model, run); calls += 1
            time.sleep(a.sleep)
            if code == 200:
                rejected = 0
            if code == 200 and save(model, run, payload, p):
                saved += 1
            elif code == 400:
                rejected += 1
                print(f"{model} {key}: HTTP 400: {payload.get('reason')}", file=sys.stderr)
                if rejected >= 3:
                    print(f"{model}: 3 rejections in a row, skipping this model for now", file=sys.stderr)
                    break
                continue
            elif code in (0, 429, 500, 502, 503, 504):
                print(f"{model}: HTTP {code}, stopping for now: {payload.get('reason')}", file=sys.stderr)
                summary[model] = f"saved {saved}, stopped on HTTP {code}"; print(summary); return 1
            else:
                if (now - run) > timedelta(hours=24):       # old run with no data: remember, don't retry
                    unavailable_file.parent.mkdir(parents=True, exist_ok=True)
                    with unavailable_file.open("a") as f: f.write(key + "\n")
                missing += 1
        summary[model] = f"saved {saved}, already had {skipped}, unavailable {missing}" + (f", rejected {rejected}" if rejected else "")
    print(f"{now:%Y-%m-%d %H:%M}Z calls={calls}", json.dumps(summary, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    sys.exit(main())
