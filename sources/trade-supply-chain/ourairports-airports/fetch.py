"""Fetch ourairports-airports: OurAirports public-domain airport reference tables (daily CSV dumps).

fetch(out_dir, limit=None): limit=N keeps only the first N rows of the big tables (airports, runways,
frequencies, navaids); the small lookup tables (countries, regions) are always complete.
"""

from pathlib import Path

from ofd import http

BASE = "https://davidmegginson.github.io/ourairports-data/"
TABLES = ["airports.csv", "airport-frequencies.csv", "runways.csv", "navaids.csv", "countries.csv", "regions.csv"]
BIG = {"airports.csv", "airport-frequencies.csv", "runways.csv", "navaids.csv"}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for t in TABLES:
        dest = out_dir / t
        if limit and t in BIG:
            # one code path: fetch only the first slice of bytes, then cut at a line boundary
            raw = http.get(BASE + t, max_bytes=max(2000, limit * 400)).content
            raw = raw[: raw.rfind(b"\n") + 1]
            dest.write_bytes(raw)
        else:
            if not dest.exists():
                http.download(BASE + t, dest, resume=False)
        n = dest.read_bytes().count(b"\n") - 1
        if n < 1:
            raise http.FetchError("no rows in %s" % t, None, BASE + t)
        rows += n
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "csv dumps from davidmegginson/ourairports-data"}
