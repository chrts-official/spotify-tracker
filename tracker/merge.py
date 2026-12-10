"""Combine the parts written by sharded snapshot runs into data/.

  python -m tracker.merge parts/part-0 parts/part-1 parts/part-2
"""
import sys
from pathlib import Path

from .snapshot import ARTIST_FIELDS, CITY_FIELDS, DATA, SNAP_FIELDS, TRACK_FIELDS, read_csv, write_csv


def merge(part_dirs):
    parts = [Path(d) for d in part_dirs if (Path(d) / "snapshot.csv").exists()]
    if not parts:
        print("No parts found, nothing to merge")
        return 1
    snap, seen = [], set()
    for d in parts:
        for r in read_csv(d / "snapshot.csv"):
            if r["track_id"] not in seen:
                seen.add(r["track_id"])
                snap.append(r)
    day = snap[0]["snapshot_date"]
    tracks = [r for d in parts for r in read_csv(d / "tracks.csv")]
    today = [r for d in parts for r in read_csv(d / "artists.csv")]
    shard_artists = {r["artist_id"] for r in today}
    # keep tracks of artists whose shard didn't report (e.g. a shard job failed)
    kept = [r for r in read_csv(DATA / "tracks.csv") if r["artist_id"] not in shard_artists]
    history = [r for r in read_csv(DATA / "artists.csv") if r["snapshot_date"] != day]
    city_today = [r for d in parts for r in read_csv(d / "artist_cities.csv")]
    city_history = [r for r in read_csv(DATA / "artist_cities.csv") if r["snapshot_date"] != day]

    write_csv(DATA / "snapshots" / f"{day}.csv", SNAP_FIELDS, snap)
    write_csv(DATA / "tracks.csv", TRACK_FIELDS,
              sorted(kept + tracks, key=lambda r: (r["artist_id"], r["first_seen"], r["track_name"])))
    write_csv(DATA / "artists.csv", ARTIST_FIELDS, history + today)
    write_csv(DATA / "artist_cities.csv", CITY_FIELDS, city_history + city_today)
    ok = sum(1 for r in snap if r["status"] == "ok")
    failed = sum(1 for r in snap if r["status"] == "failed")
    print(f"{day}: merged {len(parts)} parts, {len(snap)} tracks ({ok} ok, {failed} failed), "
          f"{len(today)} artists")
    return 0


if __name__ == "__main__":
    sys.exit(merge(sys.argv[1:]))
