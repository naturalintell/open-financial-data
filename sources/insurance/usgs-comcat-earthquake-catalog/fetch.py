"""Fetch usgs-comcat-earthquake-catalog: USGS ComCat earthquake catalogue through the FDSN event web service.

https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv — keyless, but a single query may return at most
20,000 events. Global M4.5+ since 1900 is ~314k events, so the fetcher walks one calendar year at a time
(newest first, so a limited sample is current) and skips years that already exist.

fetch(out_dir, limit=None)
  limit=N    -> sample: the most recent year window(s), cut to ~N events (same request, same parser)
  limit=None -> every year 1900..current, one CSV per year
"""

import datetime
from pathlib import Path

from ofd import http

URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
MINMAG = 4.5


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    this_year = datetime.date.today().year
    files, records, notes = [], 0, []
    for year in range(this_year, 1899, -1):
        dest = out_dir / ("comcat_m%s_%d.csv" % (MINMAG, year))
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        params = {
            "format": "csv",
            "minmagnitude": MINMAG,
            "orderby": "time",
            "starttime": "%d-01-01" % year,
            "endtime": "%d-01-01" % (year + 1),
        }
        if limit is not None:
            params["limit"] = limit
        text = http.get_text(URL, params=params, timeout=180)
        n = max(text.count("\n") - 1, 0)
        dest.write_text(text, encoding="utf-8")
        files.append(str(dest))
        records += n
        if limit is not None:
            notes.append("limit applied to %d window" % year)
            break
    return {"files": files, "records": records, "notes": "; ".join(notes) or "one CSV per year, M%s+" % MINMAG}
