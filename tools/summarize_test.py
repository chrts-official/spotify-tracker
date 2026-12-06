"""Combine full-catalogue test parts into test-results/<run>/summary.json.

Usage: python tools/summarize_test.py parts/ test-results/<run-id> [job-timings.json]
"""
import csv
import json
import sys
from pathlib import Path

parts, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
shards, rows = [], []
for d in sorted(parts.glob("part-*")):
    mf = d / "metrics.json"
    if mf.exists():
        shards.append(json.loads(mf.read_text()))
    sf = d / "snapshot.csv"
    if sf.exists():
        rows += list(csv.DictReader(sf.open(encoding="utf-8")))

seen, uniq = set(), []
for r in rows:
    if r["track_id"] not in seen:
        seen.add(r["track_id"])
        uniq.append(r)
if uniq:
    with (out / "snapshot.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(uniq[0].keys()))
        w.writeheader()
        w.writerows(uniq)

for s in shards:
    s.pop("per_artist_full", None)
summary = {
    "shards": len(shards),
    "artists": sum(s["artists"] for s in shards),
    "tracks_found": sum(s["tracks_found"] for s in shards),
    "snapshots": len(uniq),
    "ok": sum(1 for r in uniq if r["status"] == "ok"),
    "hidden": sum(1 for r in uniq if r["status"] == "hidden"),
    "failed": sum(1 for r in uniq if r["status"] == "failed"),
    "per_shard": shards,
}
if len(sys.argv) > 3 and Path(sys.argv[3]).exists():
    summary["jobs"] = json.loads(Path(sys.argv[3]).read_text())
(out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
print(json.dumps({k: v for k, v in summary.items() if k not in ("per_shard", "jobs")}))
