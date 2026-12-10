# chrts – Spotify play-count tracker

Every day at **00:00 Nepal time**, a GitHub Action reads the public Spotify play count for every track of the artists in `config/artists.txt` and commits the results to `data/`.

The first test runs for one month, until 5 Jan 2027. To extend it, change `END_DATE` in `.github/workflows/daily-snapshot.yml`.

## Data

| File | What's in it |
|---|---|
| `data/snapshots/YYYY-MM-DD.csv` | One row per track per day: total play count and status (`ok`, `hidden` for under ~1,000 plays, or `failed`) |
| `data/daily_streams.csv` | Streams per track per day, calculated from consecutive snapshots. Flags counts that went down or didn't change |
| `data/artists.csv` | Monthly listeners and followers per artist per day |
| `data/artist_cities.csv` | Spotify's top 5 cities per artist per day (rank, city, country code, monthly listeners in that city), from the artist page's About dialog. Smaller artists may have fewer or none |
| `data/tracks.csv` | Every known track. New releases are picked up automatically from the artist's discography |

`2026-12-05` is a manual baseline. Automated snapshots start on 2026-12-06.

The same recording on a single and an album shares one Spotify count, so it appears twice with identical numbers. Remove duplicates before summing an artist's total.

## Add an artist

Add the Spotify artist ID (or link) as a new line in `config/artists.txt`, optionally followed by a mode:

- **`auto`** (the default) tracks every song if the artist has 40 or fewer. Otherwise it tracks Spotify's top 10 popular songs plus the 10 newest.
- **`full`** always tracks every song.

Once a song is tracked it stays tracked, even if it later drops out of the top 10, so its history has no gaps. The `reason` column in `data/tracks.csv` shows why each song is tracked: `all`, `popular` or `latest`.

## Chart songs

`config/chart_songs.csv` matches every song on the chrts charts (Hot 50 and the four genre Top 10s) to its Spotify track. Each song was matched in this order:

1. **Song name + artist** search on Spotify.
2. **The artist's Spotify discography.**
3. **Under another artist's profile.** If the song is on someone else's profile (for example *Bahun baje kina haseko*, which is under Khem Century), it's still tracked under the chrts artist name, with a `Review needed` note.
4. **Not found.** If none of these work, the song is left out and its row explains why.

Chart songs are tracked every day on top of each artist's own songs. In the snapshots they carry `chrts_artist`, `chart_song` and `review_note`. When the charts change, update this file.

## Parallel jobs

The artists are split across 3 parallel jobs (`SHARDS` in the workflow), so a run of about 170 artists finishes well within GitHub's time limit. A final job (`tracker/merge.py`) combines their results into `data/` and commits them.

## Run manually

GitHub → **Actions** → **Daily Spotify snapshot** → **Run workflow**.

Locally:

```bash
pip install -r requirements.txt && python -m playwright install chromium
python -m tracker.snapshot --limit 5     # quick test
python -m tracker.snapshot               # full run
python -m tracker.report
python -m unittest discover -s tests
```

## Notes

- **Schedule delays.** GitHub's scheduled runs can start 5–30 minutes late at busy times. The snapshot date is always the Nepal date when the run starts.
- **Failure emails.** If more than half the tracks fail (for example because Spotify changed its page layout), the job fails and GitHub emails the repo admins. The data that did come through is still committed.
