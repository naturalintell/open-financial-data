"""Fetch statcan-tables: Statistics Canada's full-table downloads (Web Data Service), keyless, open licence.

~8,300 data tables (about 5,000 archived, 3,200 current): national accounts (GDP, income and expenditure, supply and use), CPI,
labour force survey, trade, financial and wealth accounts, housing, business counts, population and demography, health,
agriculture, energy, ... Every table is downloadable as a zip holding {pid}.csv (the full table, long format with coordinates and
a status code) and {pid}_MetaData.csv.

Saved files:
  cubes.json            the catalogue (getAllCubesListLite): productId, title (EN/FR), start/end date, frequency, subject, archived flag
  tbl/{pid}-eng.zip     one full-table zip per productId (as served)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N tables, macro-economic headline tables first (CPI, GDP, labour force, trade), then any table
                whose zip is <= 5 MB
  limit=None -> every table (archived included), resumable (existing zips skipped). Most tables are tiny; a handful of
                tables (e.g. 46-10-0054) exceed 500 MB zipped; the full set is on the order of 100+ GB zipped.
"""

import json
from pathlib import Path

from ofd import http

WDS = "https://www150.statcan.gc.ca/t1/wds/rest"
ZIP = "https://www150.statcan.gc.ca/n1/tbl/csv/%d-eng.zip"
HEAD = [18100004, 36100434, 14100287, 12100011, 36100104, 33100036, 10100145]  # CPI, GDP monthly, LFS, trade, GDP expenditure, ...
SAMPLE_MAX = 5_000_000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "tbl").mkdir(parents=True, exist_ok=True)
    cubes = http.get_json(WDS + "/getAllCubesListLite", timeout=180)
    if not cubes:
        raise RuntimeError("empty cube list from Statistics Canada WDS")
    (out_dir / "cubes.json").write_text(json.dumps(cubes, ensure_ascii=False), encoding="utf-8")
    pids = [c["productId"] for c in cubes]
    pids.sort(key=lambda p: (HEAD.index(p) if p in HEAD else len(HEAD), p))
    files, nbytes, done = [str(out_dir / "cubes.json")], 0, 0
    for pid in pids:
        if limit is not None and done >= limit:
            break
        dest = out_dir / "tbl" / ("%d-eng.zip" % pid)
        if not dest.exists():
            if limit is not None:
                size = http.content_length(ZIP % pid) or 0
                if size > SAMPLE_MAX:
                    continue
            try:
                http.download(ZIP % pid, dest, timeout=1800)
            except http.FetchError as e:
                if e.status == 404:  # a few catalogue entries have no CSV
                    continue
                raise
        files.append(str(dest))
        nbytes += dest.stat().st_size
        done += 1
    return {"files": files, "records": done, "notes": "%d of %d tables, %d zip bytes" % (done, len(pids), nbytes)}
