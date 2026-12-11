"""Daily snapshot of Spotify play counts for every track of the tracked artists.

  python -m tracker.snapshot                 # discover + snapshot, date = today in Nepal
  python -m tracker.snapshot --no-discover   # only the tracks already in data/tracks.csv
  python -m tracker.snapshot --limit 5       # quick test

Writes:
  data/tracks.csv                     every known track (grows as new releases appear)
  data/snapshots/YYYY-MM-DD.csv       one row per track for that day
  data/artists.csv                    one row per artist per day (monthly listeners, followers)
  data/artist_cities.csv              one row per artist per day per city (Spotify's top 5 cities)
"""
import argparse
import json
import csv
import logging
import random
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .parse import followers, monthly_listeners, top_cities, track_playcount

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
NPT = timezone(timedelta(hours=5, minutes=45))
log = logging.getLogger("tracker")

TRACK_FIELDS = ["track_id", "track_name", "artist_id", "first_seen", "reason"]
FULL_LIMIT = 40   # "auto" artists with more tracks than this get top 10 popular + 10 latest
TOP_N = 10
SNAP_FIELDS = ["snapshot_date", "captured_at_utc", "artist_id", "track_id", "track_name", "playcount", "status",
               "chrts_artist", "chart_song", "review_note"]
ARTIST_FIELDS = ["snapshot_date", "captured_at_utc", "artist_id", "artist_name", "monthly_listeners", "followers"]
CITY_FIELDS = ["snapshot_date", "captured_at_utc", "artist_id", "artist_name", "rank", "city", "country", "listeners"]

# Open the About dialog (the card that repeats "N monthly listeners" near the
# bottom of the artist page). The dialog adds followers and the top 5 cities.
ABOUT_JS = """
() => {
  const leaves = [...document.querySelectorAll('main *')].filter(e =>
    e.children.length === 0 && /^[\\d,.\\s]+ monthly listeners$/i.test(e.textContent.trim()));
  // The header line isn't clickable; the About card is a button.
  const card = leaves.map(e => e.closest('button,[role=button]')).filter(Boolean).pop();
  if (!card) return false;
  card.click();
  return true;
}
"""

POPULAR_JS = """
async () => {
  const leaf = [...document.querySelectorAll('main *')].find(e => e.children.length === 0 && /^(see more|show more)$/i.test(e.textContent.trim()));
  if (leaf) { (leaf.closest('button,[role=button]') || leaf).click(); await new Promise(r => setTimeout(r, 1500)); }
  const seen = new Map();
  document.querySelectorAll('main a[href*="/track/"]').forEach(a => {
    const id = a.getAttribute('href').split('?')[0].split('/track/')[1];
    const name = a.innerText.trim();
    if (id && name && !seen.has(id)) seen.set(id, name.slice(0, 120));
  });
  return [...seen].slice(0, 10);
}
"""

COLLECT_LINKS_JS = """
async ([kind, max]) => {
  const seen = new Map();
  const nodes = [...document.querySelectorAll('[data-overlayscrollbars-viewport], .main-view-container__scroll-node')];
  nodes.forEach(e => e.scrollTop = 0);
  await new Promise(r => setTimeout(r, 800));
  let still = 0, last = -1;
  // Scroll until nothing new loads for ~3 s, or until more than `max` links
  // are known. The old fixed 300-scroll cap cut off the biggest catalogues.
  for (let i = 0; i < 2000 && still < 12 && !(max && seen.size > max); i++) {
    document.querySelectorAll(`main a[href*="/${kind}/"]`).forEach(a => {
      const id = a.getAttribute('href').split('?')[0].split(`/${kind}/`)[1];
      const name = a.innerText.trim();
      if (id && name && !seen.has(id)) seen.set(id, name.slice(0, 120));
    });
    nodes.forEach(e => e.scrollBy(0, 350));
    await new Promise(r => setTimeout(r, 250));
    still = seen.size === last ? still + 1 : 0;
    last = seen.size;
  }
  return [...seen];
}
"""


def read_csv(path):
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def load_chart_songs():
    """Songs on chrts charts, matched to Spotify tracks: {track_id: row}."""
    rows = read_csv(ROOT / "config" / "chart_songs.csv")
    return {r["spotify_track_id"]: r for r in rows if r.get("spotify_track_id")}


CHRTS_ARTISTS_CSV = "https://raw.githubusercontent.com/chrts-official/chrts-enrichment/main/data/spotify_artists.csv"


def load_chrts_artists(url=CHRTS_ARTISTS_CSV):
    """Artists on chrts charts that config/artists.txt doesn't list yet.

    chrts-enrichment finds their Spotify ids every night. Fails soft: if the
    file can't be read, the run just uses artists.txt.
    """
    import io
    import urllib.request
    try:
        with urllib.request.urlopen(url, timeout=20) as resp:
            text = resp.read().decode("utf-8")
    except Exception as e:
        log.warning("could not read chrts artists (%s); using artists.txt only", e)
        return {}
    return {row["spotify_id"]: "auto" for row in csv.DictReader(io.StringIO(text)) if row.get("spotify_id")}


def load_artists(include_chrts=True):
    """{artist_id: mode}. Line format: `<id or link> [full|auto]  # comment`.

    Also adds new chrts artists (mode auto) unless artists.txt already lists them.
    """
    out = {}
    for line in (ROOT / "config" / "artists.txt").read_text(encoding="utf-8").splitlines():
        parts = line.split("#", 1)[0].split()
        if not parts:
            continue
        artist_id = parts[0].split("/artist/")[-1].split("?")[0]
        out[artist_id] = parts[1].lower() if len(parts) > 1 else "auto"
    if include_chrts:
        for artist_id, mode in load_chrts_artists().items():
            out.setdefault(artist_id, mode)
    return out


def select_tracks(mode, popular, discography, limit=FULL_LIMIT, top_n=TOP_N):
    """Which (track_id, name, reason) to track for one artist.

    discography is newest-first (Spotify's default order on discography/all).
    """
    if mode == "full" or len(discography) <= limit:
        return [(tid, name, "all") for tid, name in discography]
    picked, out = set(), []
    for reason, items in (("popular", popular[:top_n]), ("latest", discography[:top_n])):
        for tid, name in items:
            if tid not in picked:
                picked.add(tid)
                out.append((tid, name, reason))
    return out


class Browser:
    def __enter__(self):
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch(headless=True)
        self.ctx = self.browser.new_context(locale="en-US", viewport={"width": 1400, "height": 1000})
        self.page = self.ctx.new_page()
        # Timing and counters for test runs (tracker.snapshot --metrics).
        self.stats = {"spa_nav": 0, "full_load": 0, "album_pages": 0}
        self.track_secs = []
        return self

    def __exit__(self, *exc):
        for f in (self.ctx.close, self.browser.close, self.pw.stop):
            try:
                f()
            except Exception:
                pass

    def text(self):
        try:
            return self.page.locator("main").inner_text(timeout=2000)
        except Exception:
            return ""

    def goto(self, url):
        self.page.goto(url, wait_until="domcontentloaded", timeout=45000)

    def track_count(self, track_id, wait_s=15):
        """(playcount, status). status: ok | hidden | failed

        Once a Spotify page is open, switch tracks inside the web app (about
        3x faster than a full page load); fall back to a full load if that
        doesn't produce the new page.
        """
        t0 = time.time()
        try:
            return self._track_count(track_id, wait_s)
        finally:
            self.track_secs.append(time.time() - t0)

    def _track_count(self, track_id, wait_s):
        if "open.spotify.com" in self.page.url:
            prev = self.page.title()
            self.page.evaluate("""(id) => {
                history.pushState({}, '', '/track/' + id);
                dispatchEvent(new PopStateEvent('popstate'));
            }""", track_id)
            deadline = time.time() + 6
            while time.time() < deadline:
                self.page.wait_for_timeout(250)
                if self.page.title() != prev and track_id in self.page.url:
                    self.stats["spa_nav"] += 1
                    break
            else:
                self.stats["full_load"] += 1
                self.goto(f"https://open.spotify.com/track/{track_id}")
        else:
            self.stats["full_load"] += 1
            self.goto(f"https://open.spotify.com/track/{track_id}")
        deadline = time.time() + wait_s
        while time.time() < deadline:
            self.page.wait_for_timeout(300)
            txt = self.text()
            count = track_playcount(txt)
            if count is not None:
                return count, "ok"
            # page fully rendered but no count -> Spotify hides it (very low plays)
            if "Recommended" in txt or "Popular Tracks by" in txt:
                return None, "hidden"
        return None, "failed"

    def artist_info(self, artist_id):
        self.goto(f"https://open.spotify.com/artist/{artist_id}")
        for _ in range(30):
            self.page.wait_for_timeout(500)
            txt = self.text()
            ml = monthly_listeners(txt)
            if ml is not None:
                name = txt.strip().split("\n", 1)[0].strip()
                try:
                    popular = self.page.evaluate(POPULAR_JS)
                except Exception:
                    popular = []
                about = self.about(name)
                return name, ml, popular, about
        return None, None, [], {"followers": None, "cities": []}

    def about(self, name):
        """{"followers": int|None, "cities": [(city, country, listeners), ...]}

        Spotify only lists cities for artists with enough listeners; smaller
        artists get an empty list.
        """
        out = {"followers": None, "cities": []}
        try:
            # The About card renders a little after the header.
            for _ in range(10):
                if self.page.evaluate(ABOUT_JS):
                    break
                self.page.wait_for_timeout(500)
            else:
                return out
            for _ in range(12):
                self.page.wait_for_timeout(500)
                txt = self.page.locator("body").inner_text(timeout=2000)
                out["followers"] = followers(txt)
                out["cities"] = top_cities(txt)
                if out["followers"] is not None and out["cities"]:
                    break
            self.page.keyboard.press("Escape")
        except Exception as e:
            log.warning("about dialog failed for %s: %s", name, e)
        return out

    def album_tracks(self, album_id):
        self.stats["album_pages"] += 1
        self.goto(f"https://open.spotify.com/album/{album_id}")
        for _ in range(24):
            self.page.wait_for_timeout(500)
            found = self.page.evaluate("""() => {
              const seen = new Map();
              document.querySelectorAll('main a[href*="/track/"]').forEach(a => {
                const id = a.getAttribute('href').split('?')[0].split('/track/')[1];
                const name = a.innerText.trim();
                if (id && name && !seen.has(id)) seen.set(id, name.slice(0, 120));
              });
              return [...seen];
            }""")
            if found:
                return found
        return []

    def discography_tracks(self, artist_id, max_tracks=None):
        """Artist's own tracks, newest release first.

        Spotify shows the discography either as tracklists (has track links) or
        as release cards (album links only). Handle both; with cards, open each
        release. Stops early once more than max_tracks are known.
        """
        # Loading /discography/all directly returns "Page not found" for
        # logged-out visitors, so open the artist page and navigate in-app.
        if f"/artist/{artist_id}" not in self.page.url:
            self.goto(f"https://open.spotify.com/artist/{artist_id}")
            self.page.wait_for_timeout(4000)
        self.page.evaluate("""(id) => {
            history.pushState({}, '', '/artist/' + id + '/discography/all');
            dispatchEvent(new PopStateEvent('popstate'));
        }""", artist_id)
        self.page.wait_for_timeout(5000)
        tracks = self.page.evaluate(COLLECT_LINKS_JS, ["track", max_tracks])
        if tracks:
            return tracks
        albums = self.page.evaluate(COLLECT_LINKS_JS, ["album", None])
        log.info("discography shows %d releases", len(albums))
        seen, out = set(), []
        for album_id, _ in albums:
            for tid, name in self.album_tracks(album_id):
                if tid not in seen:
                    seen.add(tid)
                    out.append([tid, name])
            if max_tracks and len(out) > max_tracks:
                break
            time.sleep(random.uniform(0.3, 0.9))
        return out


def _pct(xs, q):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(q * len(xs)))], 2) if xs else None


def run(discover=True, limit=None, pace=1.0, shard=0, shards=1, out_dir=None, all_songs=False,
        plan=None):
    """Snapshot all artists, or one shard of them (artist i goes to shard i % shards).

    With a plan (tracker.plan), work is balanced by song instead: this job finds
    the songs of the artists the plan gives it, and reads the play counts of the
    songs the plan gives it, whoever's they are. Songs that are new since the
    plan was made are read by the job that found them.

    With out_dir, write this run's parts there (snapshot.csv, tracks.csv,
    artists.csv) for tracker.merge to combine; otherwise write data/ directly.
    """
    now = datetime.now(timezone.utc)
    day = now.astimezone(NPT).date().isoformat()
    captured = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    all_artists = load_artists()
    if plan:
        artists = {k: v for k, v in all_artists.items() if plan["discover"].get(k) == shard}
        reads = plan["reads"]
        mine = {tid for tid, r in reads.items() if r[0] == shard}
        log.info("shard %d/%d (by song): %d of %d artists to find, %d songs planned",
                 shard + 1, shards, len(artists), len(all_artists), len(mine))
    else:
        artists = {k: v for i, (k, v) in enumerate(all_artists.items()) if i % shards == shard}
        log.info("shard %d/%d: %d of %d artists", shard + 1, shards, len(artists), len(all_artists))

    if all_songs:
        # Test mode: every artist's whole catalogue, whatever artists.txt says.
        artists = {k: "full" for k in artists}
    m = {"shard": shard, "shards": shards, "artists": len(artists), "all_songs": all_songs,
         "balance": "song" if plan else "artist",
         "pace": pace, "artist_page_s": 0.0, "discovery_s": 0.0, "tracks_found": 0,
         "discovery_failed": 0, "per_artist": []}
    t_start = time.time()
    tracks_path = DATA / "tracks.csv"
    tracks = {r["track_id"]: r for r in read_csv(tracks_path)}
    if plan:
        # Songs planned for this job that tracks.csv doesn't know yet (e.g. a
        # full-catalogue run planned from the last full-catalogue snapshot).
        for tid in mine:
            if tid not in tracks:
                _, a, name = reads[tid]
                tracks[tid] = {"track_id": tid, "track_name": name, "artist_id": a,
                               "first_seen": day, "reason": "all"}
    artist_rows = [r for r in read_csv(DATA / "artists.csv") if r["snapshot_date"] != day]
    city_rows = [r for r in read_csv(DATA / "artist_cities.csv") if r["snapshot_date"] != day]

    with Browser() as b:
        m["browser_start_s"] = round(time.time() - t_start, 1)
        for artist_id, mode in artists.items():
            ta = time.time()
            name, ml, popular, about = b.artist_info(artist_id)
            m["artist_page_s"] += time.time() - ta
            td, found = time.time(), []
            fol = about["followers"]
            artist_rows.append({"snapshot_date": day, "captured_at_utc": captured, "artist_id": artist_id,
                                "artist_name": name or "", "monthly_listeners": ml if ml is not None else "",
                                "followers": fol if fol is not None else ""})
            for rank, (city, country, n) in enumerate(about["cities"], 1):
                city_rows.append({"snapshot_date": day, "captured_at_utc": captured, "artist_id": artist_id,
                                  "artist_name": name or "", "rank": rank, "city": city,
                                  "country": country, "listeners": n})
            log.info("artist %s (%s): %s monthly listeners, %s followers, %d popular, cities: %s",
                     artist_id, name, ml, fol, len(popular),
                     ", ".join(f"{c} {n}" for c, _, n in about["cities"]) or "none")
            if discover:
                try:
                    found = b.discography_tracks(artist_id, None if mode == "full" else FULL_LIMIT)
                    chosen = select_tracks(mode, popular, found)
                    if found and any(r != "all" for _, _, r in chosen):
                        # Catalogue is capped: stop tracking songs that were only
                        # tracked because the artist used to be tracked in full.
                        keep = {tid for tid, _, _ in chosen}
                        dropped = [tid for tid, t in tracks.items()
                                   if t["artist_id"] == artist_id and t.get("reason") == "all" and tid not in keep]
                        for tid in dropped:
                            del tracks[tid]
                        if dropped:
                            log.info("dropped %d songs no longer in top 10 / latest 10", len(dropped))
                    new = 0
                    for tid, tname, reason in chosen:
                        if tid in tracks and tracks[tid].get("reason") == "all" and reason != "all":
                            tracks[tid]["reason"] = reason
                        if tid not in tracks:          # tracks stay tracked once added
                            tracks[tid] = {"track_id": tid, "track_name": tname, "artist_id": artist_id,
                                           "first_seen": day, "reason": reason}
                            new += 1
                    log.info("discography: %d tracks seen, mode=%s, %d selected, %d new",
                             len(found), mode, len(chosen), new)
                except Exception as e:
                    m["discovery_failed"] += 1
                    log.warning("discovery failed for %s: %s", artist_id, e)
            m["discovery_s"] += time.time() - td
            m["tracks_found"] += len(found)
            m["per_artist"].append({"artist_id": artist_id, "name": name, "found": len(found),
                                    "discovery_s": round(time.time() - td, 1)})
        m["discovery_phase_s"] = round(time.time() - t_start - m["browser_start_s"], 1)

        if plan:
            todo = [t for t in tracks.values()
                    if t["track_id"] in mine or (t["track_id"] not in reads and t["artist_id"] in artists)]
            m["planned_reads"], m["new_reads"] = len(mine), len(todo) - len(mine)
        else:
            todo = [t for t in tracks.values() if t["artist_id"] in artists]
        # Chart songs are always tracked, even when Spotify has them on another
        # artist's profile (labelled with the chrts artist + a review note).
        chart = load_chart_songs() if shard == 0 else {}
        have = {t["track_id"] for t in tracks.values() if t["artist_id"] in all_artists}
        for tid, c in chart.items():
            if tid not in have:
                todo.append({"track_id": tid, "track_name": c["spotify_title"], "artist_id": ""})
        if limit:
            todo = todo[:limit]
        results = {}
        t_tracks = time.time()
        m["retried"] = 0
        for attempt in (1, 2):
            pending = [t for t in todo if results.get(t["track_id"], (None, "failed"))[1] == "failed"]
            if attempt == 2:
                m["retried"] = len(pending)
            for i, t in enumerate(pending, 1):
                try:
                    results[t["track_id"]] = b.track_count(t["track_id"])
                except Exception as e:
                    log.warning("track %s error: %s", t["track_id"], e)
                    results[t["track_id"]] = (None, "failed")
                log.info("[%d/%d] %s -> %s", i, len(pending), t["track_name"], results[t["track_id"]])
                time.sleep(pace * random.uniform(0.5, 1.5))

        m["track_phase_s"] = round(time.time() - t_tracks, 1)
        m.update(b.stats)
        m["track_reads"] = len(b.track_secs)
        m["track_read_s"] = {"mean": round(sum(b.track_secs) / len(b.track_secs), 2) if b.track_secs else None,
                             "p50": _pct(b.track_secs, 0.5), "p90": _pct(b.track_secs, 0.9),
                             "max": _pct(b.track_secs, 1.0)}
    m["total_s"] = round(time.time() - t_start, 1)
    m["artist_page_s"] = round(m["artist_page_s"], 1)
    m["discovery_s"] = round(m["discovery_s"], 1)

    snap = [{"snapshot_date": day, "captured_at_utc": captured, "artist_id": t["artist_id"],
             "track_id": t["track_id"], "track_name": t["track_name"],
             "playcount": "" if results[t["track_id"]][0] is None else results[t["track_id"]][0],
             "status": results[t["track_id"]][1],
             "chrts_artist": chart.get(t["track_id"], {}).get("chrts_artist", ""),
             "chart_song": chart.get(t["track_id"], {}).get("chart_song", ""),
             "review_note": chart.get(t["track_id"], {}).get("review_note", "")} for t in todo]
    order = lambda r: (r["artist_id"], r["first_seen"], r["track_name"])
    if out_dir:
        out = Path(out_dir)
        write_csv(out / "snapshot.csv", SNAP_FIELDS, snap)
        # Each artist's tracks are written by the job that found its songs, so
        # tracker.merge sees exactly one owner per artist.
        write_csv(out / "tracks.csv", TRACK_FIELDS,
                  sorted((t for t in tracks.values() if t["artist_id"] in artists), key=order))
        write_csv(out / "artists.csv", ARTIST_FIELDS, [r for r in artist_rows if r["snapshot_date"] == day])
        write_csv(out / "artist_cities.csv", CITY_FIELDS, [r for r in city_rows if r["snapshot_date"] == day])
    else:
        write_csv(tracks_path, TRACK_FIELDS, sorted(tracks.values(), key=order))
        write_csv(DATA / "snapshots" / f"{day}.csv", SNAP_FIELDS, snap)
        write_csv(DATA / "artists.csv", ARTIST_FIELDS, artist_rows)
        write_csv(DATA / "artist_cities.csv", CITY_FIELDS, city_rows)

    ok = sum(1 for r in snap if r["status"] == "ok")
    failed = sum(1 for r in snap if r["status"] == "failed")
    m.update(snapshots=len(snap), ok=ok, failed=failed, hidden=len(snap) - ok - failed)
    if out_dir:
        (Path(out_dir) / "metrics.json").write_text(json.dumps(m, indent=1))
    print(f"{day}: {ok} ok, {len(snap) - ok - failed} hidden, {failed} failed, {len(snap)} tracks")
    # Fail the job if most tracks failed, so GitHub emails you.
    return 1 if snap and failed > len(snap) / 2 else 0


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--no-discover", action="store_true")
    p.add_argument("--limit", type=int)
    p.add_argument("--pace", type=float, default=0.4)
    p.add_argument("--shard", type=int, default=0, help="this shard, counted from 0")
    p.add_argument("--shards", type=int, default=1)
    p.add_argument("--out", help="write parts here for tracker.merge")
    p.add_argument("--all-songs", action="store_true", help="test: track every artist's whole catalogue")
    p.add_argument("--plan", help="plan.json from tracker.plan: balance jobs by song")
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    return run(discover=not a.no_discover, limit=a.limit, pace=a.pace,
               shard=a.shard, shards=a.shards, out_dir=a.out, all_songs=a.all_songs,
               plan=json.loads(Path(a.plan).read_text()) if a.plan else None)


if __name__ == "__main__":
    sys.exit(main())
