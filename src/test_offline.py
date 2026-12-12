import gzip, sys
from datetime import datetime, timezone, timedelta
import collect_taipower as ct, collect_nwp as cn, config
payload = {"": "2026-12-07 15:00", "aaData": [
  ["<b>風力(Wind)</b>","離岸風力購電(註13)","海洋竹南","128.0","19.7","15.4%",""],
  ["風力(Wind)","陸域風力購電(註13)","觀威觀音&amp;桃威新屋","48.3","1.1","",""],
  ["風力(Wind)","離岸風力台電自有(註13)","離岸二期(註10)","-","16.3","",""],
  ["風力(Wind)","","小計(註5)","4187.1(6.813%)","1460.1(4.198%)","",""],
  ["燃氣(LNG)","","大潭#1","700","650","",""]]}
t, rows, tot = ct.parse(payload)
assert t == "2026-12-07 15:00" and len(rows) == 3, rows
td = {x["fuel"]: x for x in tot}
assert td["風力(Wind)"]["net_mw"] == 37.1 and td["風力(Wind)"]["units"] == 3 and td["燃氣(LNG)"]["net_mw"] == 650.0, tot
assert td["ALL"]["net_mw"] == 687.1 and td["ALL"]["units"] == 4, tot
assert rows[0]["unit"] == "海洋竹南" and rows[0]["net_mw"] == 19.7
assert rows[1]["unit"] == "觀威觀音&桃威新屋" and rows[2]["capacity_mw"] is None
official = {"DateTime": "2026-12-11T09:30:00", "aaData": [
  {"機組類型":"燃氣","機組名稱":"大潭CC#1","裝置容量(MW)":"742.7","淨發電量(MW)":"566.9"},
  {"機組類型":"風力","機組名稱":"海洋竹南","裝置容量(MW)":"128.0","淨發電量(MW)":"92.4","備註":" 2部機組檢修 "},
  {"機組類型":"風力","機組名稱":"小計(註5)","裝置容量(MW)":"4187.1(6.813%)","淨發電量(MW)":"4310.5(13.975%)"}]}
t2, rows2, tot2 = ct.parse(official)
assert t2 == "2026-12-11 09:30" and len(rows2) == 1 and rows2[0]["net_mw"] == 92.4, rows2
assert rows2[0]["remark"] == "2部機組檢修" and {x["fuel"] for x in tot2} == {"燃氣", "風力", "ALL"}, (rows2, tot2)
# a month file written by the old collector (no remark column) is upgraded in place
old = config.RAW / "taipower_live" / "2026-11.csv"; old.parent.mkdir(parents=True, exist_ok=True)
old.write_text("data_time_tw,fetched_utc,fuel,group,unit,capacity_mw,net_mw\n2026-11-30 23:50,x,風力,,海洋竹南,128.0,50.0\n", encoding="utf-8")
ct.append(old, ct.FIELDS, [{"data_time_tw": "2026-11-30 23:59", "unit": "海洋竹南", "remark": "r"}])
ol = old.read_text(encoding="utf-8").splitlines()
assert ol[0].endswith(",remark") and ol[1].endswith("50.0,") and ol[2].endswith(",r") and len(ol) == 3, ol
ct.fetch = lambda: payload
assert ct.main() == 0 and ct.main() == 0
lines = open(config.RAW / "taipower_live/2026-12.csv").read().splitlines()
assert len(lines) == 4, lines; print("taipower OK:", lines[1])
tl = open(config.RAW / "taipower_totals/2026-12.csv").read().splitlines()
assert len(tl) == 4 and tl[0] == "data_time_tw,fetched_utc,fuel,units,capacity_mw,net_mw", tl; print("totals OK:", tl[-1])
run = datetime(2026,12,6,0,tzinfo=timezone.utc)
times = [(run+timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(3)]
om = {"hourly": {"time": times, **{v:[1.0,2.0,None] for v in config.OM_HOURLY_VARS}}}
p = cn.path_for("ecmwf_ifs", run); assert cn.save("ecmwf_ifs", run, om, p)
print(gzip.open(p,"rt").read())
assert not cn.save("x", run, {"hourly": {"time": times, "wind_speed_100m":[None]*3}}, cn.path_for("x", run))
rt = cn.run_times(datetime(2026,12,6,1,tzinfo=timezone.utc), datetime(2026,12,6,13,tzinfo=timezone.utc))
assert [r.hour for r in rt] == [12, 6], rt
def fake(model, run):
    if model == "gfs_global": return 400, {"reason": "Invalid model 'gfs_global'"}
    tt=[(run+timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(2)]
    return 200, {"hourly": {"time": tt, **{v:[5.0,6.0] for v in config.OM_HOURLY_VARS}}}
cn.fetch = fake; cn.time.sleep = lambda s: None
sys.argv=["x","--max-calls","50"]; cn.main()
sys.argv=["x","--max-calls","50"]; cn.main()
import os
assert not any(f.endswith(".csv.gz") for _,_,fs in os.walk(config.RAW/"nwp"/"gfs_global") for f in fs)
cn.fetch = lambda m, r: (0, {"reason": "network error: offline"})
sys.argv=["x","--models","ecmwf_ifs","--since","2026-11-01"]; assert cn.main() == 1
assert not (config.RAW/"nwp"/"ecmwf_ifs"/"_unavailable.txt").exists()
# Taipower unreachable: soft-pass while the last reading is fresh, hard-fail once it is stale
def down(): raise RuntimeError("all Taipower URLs failed")
ct.fetch = down
now_tw = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=8)
ct.STATE.write_text((now_tw - timedelta(minutes=12)).strftime("%Y-%m-%d %H:%M"))
assert ct.main() == 0
ct.STATE.write_text((now_tw - timedelta(minutes=45)).strftime("%Y-%m-%d %H:%M"))
try:
    ct.main(); raise AssertionError("stale data must fail")
except RuntimeError:
    pass
print("ALL TESTS PASSED")
