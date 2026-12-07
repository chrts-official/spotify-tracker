"""Balance snapshot work across parallel jobs by song, not by artist.

Two kinds of work:
- finding an artist's songs (one page per artist, so it stays whole), and
- reading one song's play count (~1.1 s), which can go to any job.

Costs come from the 6 Dec 2026 full-catalogue test. Tasks are handed out
longest first, each to the job with the least work so far.

  python -m tracker.plan --shards 12 [--all-songs] --out plan.json
"""
import argparse
import heapq
import json
from collections import Counter
from pathlib import Path

from .snapshot import DATA, FULL_LIMIT, load_artists, load_chart_songs, read_csv

READ_S = 1.12                 # seconds per song read, incl. the pause between songs
DISCOVER_BASE_S = 12.0        # artist page + discography page
DISCOVER_PER_SONG_S = 0.17    # scrolling the discography list


def known_songs(all_songs):
    """track_id -> (artist_id, track_name) for every song we expect to read."""
    songs = {r["track_id"]: (r["artist_id"], r["track_name"]) for r in read_csv(DATA / "tracks.csv")}
    if all_songs:
        latest = sorted((DATA / "full-catalogue").glob("20*.csv"))
        if latest:
            for r in read_csv(latest[-1]):
                if r["artist_id"]:
                    songs.setdefault(r["track_id"], (r["artist_id"], r["track_name"]))
    return songs


def build_plan(shards, all_songs=False):
    artists = load_artists()
    songs = {tid: v for tid, v in known_songs(all_songs).items() if v[0] in artists}
    per_artist = Counter(a for a, _ in songs.values())

    load = [(0.0, s) for s in range(shards)]
    # Chart songs are read by job 0 (see snapshot.run), so start it with that load.
    load[0] = (READ_S * len(load_chart_songs()), 0)
    heapq.heapify(load)

    def assign(cost):
        total, s = heapq.heappop(load)
        heapq.heappush(load, (total + cost, s))
        return s

    discover = {}
    for a in sorted(artists, key=lambda a: -per_artist[a]):
        n = per_artist[a] if (all_songs or artists[a] == "full") else min(per_artist[a], FULL_LIMIT + 1)
        discover[a] = assign(DISCOVER_BASE_S + DISCOVER_PER_SONG_S * n)
    reads = {}
    for tid, (a, name) in sorted(songs.items(), key=lambda kv: (kv[1][0], kv[0])):
        reads[tid] = [assign(READ_S), a, name]
    est = {s: round(t) for t, s in sorted(load, key=lambda x: x[1])}
    return {"shards": shards, "all_songs": all_songs, "discover": discover, "reads": reads,
            "estimated_s": est}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--shards", type=int, required=True)
    p.add_argument("--all-songs", action="store_true")
    p.add_argument("--out", default="plan.json")
    a = p.parse_args(argv)
    plan = build_plan(a.shards, a.all_songs)
    Path(a.out).write_text(json.dumps(plan))
    est = plan["estimated_s"].values()
    print(f"{len(plan['discover'])} artists, {len(plan['reads'])} songs over {a.shards} jobs; "
          f"estimated {min(est) / 60:.1f}-{max(est) / 60:.1f} min per job")


if __name__ == "__main__":
    main()
