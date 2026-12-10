"""Read followers + top 5 cities for every artist in config/artists.txt, once.

  python tools/cities_check.py out.csv [--limit N]

Uses the same browser code as the daily run, so it doubles as a test of it.
"""
import csv
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tracker.snapshot import Browser, CITY_FIELDS, NPT, load_artists  # noqa: E402


def main(out, limit=None):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    now = datetime.now(timezone.utc)
    day, captured = now.astimezone(NPT).date().isoformat(), now.strftime("%Y-%m-%dT%H:%M:%SZ")
    artists = list(load_artists())[:limit]
    rows, summary = [], []
    with Browser() as b:
        for i, artist_id in enumerate(artists, 1):
            name, ml, _, about = b.artist_info(artist_id)
            summary.append([artist_id, name or "", ml or "", about["followers"] or "", len(about["cities"])])
            for rank, (city, country, n) in enumerate(about["cities"], 1):
                rows.append({"snapshot_date": day, "captured_at_utc": captured, "artist_id": artist_id,
                             "artist_name": name or "", "rank": rank, "city": city, "country": country,
                             "listeners": n})
            logging.info("[%d/%d] %s: %s", i, len(artists), name,
                         ", ".join(f"{c} {n}" for c, _, n in about["cities"]) or "no cities")
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CITY_FIELDS)
        w.writeheader()
        w.writerows(rows)
    with open(Path(out).with_suffix(".summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["artist_id", "artist_name", "monthly_listeners", "followers", "cities_found"])
        w.writerows(summary)
    got = sum(1 for s in summary if s[4])
    print(f"{got} of {len(artists)} artists have top cities, {len(rows)} city rows")


if __name__ == "__main__":
    lim = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    main(sys.argv[1], lim)
