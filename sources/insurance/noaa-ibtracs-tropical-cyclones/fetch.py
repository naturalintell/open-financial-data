"""Fetch noaa-ibtracs-tropical-cyclones: IBTrACS v04r01 global tropical cyclone best tracks (NOAA NCEI).

One CSV per scope. The fetcher takes ibtracs.ALL.list.v04r01.csv (all basins, all agencies, ~333 MB, 1842-present).
Rows are 6-hourly track points with ~160 columns, two header rows (names, units).

fetch(out_dir, limit=None)
  limit=N    -> sample: first ~N rows of the same CSV via byte range, cut at a whole line
  limit=None -> the full file (resumable via .part)
"""

from pathlib import Path

from ofd import http

BASE = "https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/"
FILES = ["ibtracs.ALL.list.v04r01.csv"]
BYTES_PER_ROW = 1000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for name in FILES:
        dest = out_dir / name
        if limit is None:
            if not dest.exists():
                http.download(BASE + name, dest, timeout=600)
        else:
            http.download(BASE + name, dest, max_bytes=(limit + 2) * BYTES_PER_ROW + 4096, resume=False)
            data = dest.read_bytes()
            dest.write_bytes(data[: data.rfind(b"\n") + 1])
        rows += max(dest.read_bytes().count(b"\n") - 2, 0) if limit is not None else 0
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "all-basin IBTrACS list CSV; two header rows then track points"}
