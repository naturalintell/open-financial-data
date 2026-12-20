"""Fetch census-relationship-files-legislative: Census 2020 relationship files for congressional and state legislative districts.

Files live under https://www2.census.gov/geo/docs/maps-data/data/rel2020/<dir>/ as pipe-delimited text.
Directory handled here: cd-sld (118th and 119th Congress districts, 2022 and 2024 state house and senate districts
against county, county subdivision, place, tract, ZCTA, urban area, AIANNH and school districts, plus the
CD/SLD land-area and urban-rural population-area tables). Geography-to-geography files are census-relationship-files-geographies.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: every national file is cut to its first N rows (Range request on the first
                ~N*300 bytes), so each relationship type is exercised once
  limit=None -> every national (*_natl.txt) and LANDAREA/UR_POPAREA file in cd-sld/ and the CD/SLD-to-urban-area files in ua/, resumable (existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/"
DIRS = ["cd-sld", "ua"]
LOOSE = []


def _natl_files(d):
    html = http.get_text(BASE + d + "/")
    names = re.findall(r'href="([^"?/][^"]*(?:_natl|_LANDAREA|_UR_POPAREA)\.txt)"', html)
    if d == "ua":  # ua/ also holds urban-area-to-geography files that belong to the other relationship source
        names = [n for n in names if n.startswith(("tab20_cd", "tab20_sld"))]
    return sorted(set(names))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = []
    for d in DIRS:
        for n in _natl_files(d):
            jobs.append((d + "/" + n, n))
    for n in LOOSE:
        jobs.append((n, n))
    files, rows = [], 0
    for rel, name in jobs:
        dest = out_dir / name
        url = BASE + rel
        if limit is None:
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            continue
        raw = http.get(url, max_bytes=max(2000, limit * 300)).content
        text = raw.decode("utf-8-sig", errors="replace")
        lines = text.split("\n")[: limit + 1]
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        files.append(str(dest))
        rows += len(lines) - 1
    return {"files": files, "records": rows, "notes": "%d national relationship files" % len(jobs)}
