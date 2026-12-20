"""Fetch asic-short-position-reports: ASIC daily aggregated short positions in Australian securities.

ASIC publishes, for every ASX product with reported short positions, the aggregate reported short position,
total product in issue and percent shorted, one CSV per reporting day (T+4 business days delay).
Older files are UTF-16 tab separated, recent ones UTF-8 comma separated; files are saved as published.

The index of available files is https://download.asic.gov.au/short-selling/short-selling-data.json
(a list of {"date": YYYYMMDD, "version": "001"}); the file for each entry is RR{date}-{version}-SSDailyAggShortPos.csv.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent daily files
  limit=None -> every file in the index (about 4,170; resumable: existing files are skipped)
"""

from pathlib import Path

from ofd import http

BASE = "https://download.asic.gov.au/short-selling/"
INDEX = BASE + "short-selling-data.json"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = sorted(http.get_json(INDEX), key=lambda e: e["date"], reverse=True)
    files, n, nbytes = [], 0, 0
    for e in entries:
        if limit is not None and n >= limit:
            break
        name = "RR%s-%s-SSDailyAggShortPos.csv" % (e["date"], e.get("version") or "001")
        dest = out_dir / str(e["date"])[:4] / name
        if not dest.exists():
            try:
                r = http.get(BASE + name, retries=2)
            except http.FetchError as err:
                if err.status in (403, 404):
                    continue
                raise
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(r.content)
            nbytes += len(r.content)
        files.append(str(dest))
        n += 1
    return {"files": files[:30], "records": n, "notes": "%d daily files of %d indexed (%d bytes new)" % (n, len(entries), nbytes)}
