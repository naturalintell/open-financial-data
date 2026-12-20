"""Fetch noaa-storm-events: NOAA NCEI Storm Events Database bulk CSV, 1950-present.

The bulk directory holds three gzip CSV families per year:
  details    one row per storm event: type, state/county FIPS, dates, injuries, deaths, damage (property and crop,
             US dollars as text like 25.00K), magnitude, and the free-text episode and event narratives
  fatalities one row per fatality
  locations  one row per event location (lat/lon)
Files are listed from the directory index, so new yearly revisions (the c<date> suffix changes) are picked up.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent years of each of the three families
  limit=None -> every year of every family (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/"
PATTERN = re.compile(r'href="(StormEvents_(details|fatalities|locations)-ftp_v1\.0_d(\d{4})_c\d+\.csv\.gz)"')


def _listing():
    html = http.get_text(BASE)
    seen = {}
    for name, kind, year in PATTERN.findall(html):
        seen[(kind, int(year))] = name  # the index lists one current revision per year and kind
    return seen


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    listing = _listing()
    if not listing:
        raise RuntimeError("no Storm Events files found in the NCEI index; the directory layout may have changed")
    years = sorted({y for (_, y) in listing}, reverse=True)
    if limit is not None:
        years = years[:limit]
    files, nbytes = [], 0
    for year in years:
        for kind in ("details", "fatalities", "locations"):
            name = listing.get((kind, year))
            if not name:
                continue
            dest = out_dir / name
            if not dest.exists():
                http.download(BASE + name, dest)
            files.append(str(dest))
            nbytes += dest.stat().st_size
    return {
        "files": files,
        "records": len(files),
        "notes": "%d files (%d years x 3 families), %d bytes gzip; records counts files" % (len(files), len(years), nbytes),
    }
