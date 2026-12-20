"""Fetch epa-tri: EPA Toxics Release Inventory "basic data files", one CSV per reporting year.

Each row is one chemical released/transferred by one facility in one year (100+ columns incl.
parent company, NAICS, FRS id, release quantities by medium). 1987 to latest reported year.
The server generates each file on the fly (~60-70 MB, ~30 s) and ignores Range requests.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest years, each cut after 2 MB (complete CSV rows from the top)
  limit=None -> every year 1987..latest as complete CSVs (resumable: finished years are skipped)
"""

import datetime as dt
from pathlib import Path

from ofd import http

URL = "https://data.epa.gov/efservice/downloads/tri/mv_tri_basic_download/%d_US/csv"
FIRST = 1987
SAMPLE_BYTES = 2 * 1024 * 1024


def _has_data(year):
    try:
        r = http.get(URL % year, max_bytes=4096, retries=1)
        return r.content.count(b"\n") > 1
    except http.FetchError:
        return False


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    year = dt.date.today().year
    while year > FIRST and not _has_data(year):  # newest year with published data
        year -= 1
    files, n = [], 0
    while year >= FIRST and (limit is None or n < limit):
        dest = out_dir / ("tri_basic_%d_US.csv" % year)
        if not dest.exists():
            http.download(URL % year, dest, max_bytes=SAMPLE_BYTES if limit else None, timeout=300)
        files.append(str(dest))
        n += 1
        year -= 1
    rows = 0
    for f in files:
        with open(f, "rb") as fh:
            rows += max(0, fh.read().count(b"\n") - 1)
    return {
        "files": files,
        "records": rows,
        "notes": "%d yearly files (rows counted in files as saved%s)" % (n, "; sample cut at 2 MB each" if limit else ""),
    }
