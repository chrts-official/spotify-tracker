"""Turn the daily snapshot files into daily streams per track.

  python -m tracker.report     -> data/daily_streams.csv

Note: the same recording on two releases (single + album) shares one Spotify
count, so it appears twice with identical numbers. De-duplicate before summing
an artist's total.
"""
import csv
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAPS = ROOT / "data" / "snapshots"
OUT = ROOT / "data" / "daily_streams.csv"
FIELDS = ["date", "artist_id", "track_id", "track_name", "playcount", "prev_date", "streams_since_prev", "streams_per_day", "flag"]


def build():
    series = {}  # track_id -> list of (date, count, name, artist)
    for f in sorted(SNAPS.glob("*.csv")):
        with f.open(newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["playcount"]:
                    series.setdefault(r["track_id"], []).append(
                        (r["snapshot_date"], int(r["playcount"]), r["track_name"], r["artist_id"]))
    rows = []
    for tid, pts in series.items():
        pts.sort()
        for (d0, c0, *_), (d1, c1, name, artist) in zip(pts, pts[1:]):
            gap = (date.fromisoformat(d1) - date.fromisoformat(d0)).days or 1
            delta = c1 - c0
            flag = "count_went_down" if delta < 0 else ("no_change" if delta == 0 else "")
            rows.append({"date": d1, "artist_id": artist, "track_id": tid, "track_name": name,
                         "playcount": c1, "prev_date": d0, "streams_since_prev": delta,
                         "streams_per_day": round(delta / gap), "flag": flag})
    rows.sort(key=lambda r: (r["date"], -r["streams_per_day"]))
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    build()
