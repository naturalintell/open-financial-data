"""Fetch census-acs-summary-file: American Community Survey Summary File, table-based format (2022 vintage onward).

https://www2.census.gov/programs-surveys/acs/summary_file/{year}/table-based-SF/data/{1YRData|5YRData}/{1YRData|5YRData}.zip
Each zip holds one pipe-delimited .dat per ACS table and race/ethnicity iteration (e.g. acsdt5y2024-b19013g.dat), rows keyed
by GEO_ID (nation, state, county, place, tract, block group, ZCTA, ...), columns estimate (_E) and margin of error (_M).
A 5-Year zip is about 12 GB compressed (48 GB raw, 1,200 tables); a 1-Year zip is 0.56 GB (1.35 GB raw).
Companion directories: .../table-based-SF/documentation/ (table shells, geography, templates).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of the median household income table (b19013g) and of the B01001 sex-by-age
                table from the newest 5-Year zip, read through HTTP Range from inside the remote zip (zip64: members
                are located via the central directory)
  limit=None -> every 1-Year and 5-Year zip for every vintage found (resumable)
"""

import io
import re
from pathlib import Path

from ofd import http

B = "https://www2.census.gov/programs-surveys/acs/summary_file/"
SAMPLE_TABLES = ("b19013g", "b01001")


def _vintages():
    names = re.findall(r'<a href="(\d{4})/"', http.get_text(B))
    return sorted((int(y) for y in names), reverse=True)


def _zip_url(year, period):
    return "%s%d/table-based-SF/data/%s/%s.zip" % (B, year, period, period)


def _available():
    out = []
    for y in _vintages():
        for period in ("5YRData", "1YRData"):
            if http.content_length(_zip_url(y, period)):
                out.append((y, period))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    avail = _available()
    files, rows = [], 0
    if limit is not None:
        y, period = [a for a in avail if a[1] == "5YRData"][0]
        z = http.open_remote_zip(_zip_url(y, period))
        for t in SAMPLE_TABLES:
            member = [m for m in z.namelist() if m.lower().endswith("-%s.dat" % t)][0]
            dest = out_dir / Path(member).name
            with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
                for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                    if i > limit:
                        break
                    fh.write(line)
                    rows += 1
            files.append(str(dest))
        return {"files": files, "records": rows, "notes": "%d %s, vintages with zips: %s" % (y, period, sorted({a[0] for a in avail}))}
    for y, period in avail:
        dest = out_dir / str(y) / ("%s.zip" % period)
        if not dest.exists():
            http.download(_zip_url(y, period), dest)
        files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d zips" % len(files)}
