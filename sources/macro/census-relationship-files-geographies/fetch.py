"""Fetch census-relationship-files-geographies: Census 2020 geographic relationship files (national).

Files live under https://www2.census.gov/geo/docs/maps-data/data/rel2020/<dir>/ as pipe-delimited text.
Directories handled here: zcta520, tract, place, cbsa, puma520, ua (plus the loose Tract->PUMA file).
Legislative-district files (cd-sld/) are a separate source (census-relationship-files-legislative).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: every national file is cut to its first N rows (Range request on the first
                ~N*300 bytes), so each relationship type is exercised once
  limit=None -> every national (*_natl.txt) file in the directories above, resumable (existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/"
DIRS = ["zcta520", "tract", "place", "cbsa", "puma520", "ua"]
LOOSE = ["2020_Census_Tract_to_2020_PUMA.txt"]


def _natl_files(d):
    html = http.get_text(BASE + d + "/")
    names = re.findall(r'href="([^"?/][^"]*_natl\.txt)"', html)
    # the ua/ directory also holds congressional and legislative-district files: those belong to
    # census-relationship-files-legislative
    return sorted(n for n in set(names) if not n.startswith(("tab20_cd", "tab20_sld")))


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
