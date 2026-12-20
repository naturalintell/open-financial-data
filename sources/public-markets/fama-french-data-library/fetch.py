"""Fetch fama-french-data-library: Kenneth French's Data Library (factors and sorted portfolios).

The library page lists about 285 zip files of CSV (and the same in TXT): Fama/French 3, 5 and 6 factors
(daily, weekly, monthly, annual; US, developed and emerging regions), momentum, reversal factors,
and hundreds of sorted portfolio return sets (size/BM, industry 5-49, etc.).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N *_CSV.zip files listed on the library page
  limit=None -> every *_CSV.zip (resumable: existing files are skipped); the TXT zips are the same data
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/"
PAGE = BASE + "data_library.html"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    names = []
    for m in re.finditer(r"ftp/([A-Za-z0-9_\-]+_CSV\.zip)", html):
        if m.group(1) not in names:
            names.append(m.group(1))
    if not names:
        raise http.FetchError("no *_CSV.zip links found on the data library page (layout changed?)", None, PAGE)
    files, nbytes = [], 0
    for name in names[: limit if limit is not None else None]:
        dest = out_dir / name
        if not dest.exists():
            http.download(BASE + "ftp/" + name, dest)
        nbytes += dest.stat().st_size
        files.append(str(dest))
    return {
        "files": files[:30],
        "records": len(files),
        "notes": "%d zip files of %d listed (%d bytes zipped)" % (len(files), len(names), nbytes),
    }
