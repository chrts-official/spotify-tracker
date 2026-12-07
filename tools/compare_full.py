"""Weekly growth between two full-catalogue snapshots.

  python tools/compare_full.py data/full-catalogue/PREV.csv data/full-catalogue/CUR.csv OUT.csv

Growth is per week (scaled by the days between the two snapshots), for songs
with a play count in both. Prints a JSON summary.
"""
import csv
import json
import sys
from datetime import date

prev_p, cur_p, out_p = sys.argv[1:4]
prev = {r["track_id"]: r for r in csv.DictReader(open(prev_p, encoding="utf-8"))}
cur = list(csv.DictReader(open(cur_p, encoding="utf-8")))
d0 = date.fromisoformat(next(iter(prev.values()))["snapshot_date"])
d1 = date.fromisoformat(cur[0]["snapshot_date"])
weeks = max((d1 - d0).days, 1) / 7
rows, summ = [], {"from": str(d0), "to": str(d1), "days": (d1 - d0).days, "songs_now": len(cur),
                  "both_counted": 0, "new_songs": 0, "became_visible": 0, "went_down": 0}
for r in cur:
    p = prev.get(r["track_id"])
    a, b = (p or {}).get("playcount", ""), r["playcount"]
    growth = per_week = ""
    if p is None:
        change = "new song"
        summ["new_songs"] += 1
    elif a and b:
        growth = int(b) - int(a)
        per_week = round(growth / weeks)
        change = "counted both" if growth >= 0 else "count went down"
        summ["both_counted"] += 1
        summ["went_down"] += growth < 0
    elif b and not a:
        change = "became visible (passed 1,000)"
        summ["became_visible"] += 1
    else:
        change = "hidden"
    rows.append({"track_id": r["track_id"], "artist_id": r["artist_id"], "track_name": r["track_name"],
                 "prev_playcount": a, "playcount": b, "growth": growth, "growth_per_week": per_week,
                 "change": change})
rows.sort(key=lambda x: (0, -x["growth_per_week"]) if x["growth_per_week"] != "" else (1, 0))
with open(out_p, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print(json.dumps(summ))
