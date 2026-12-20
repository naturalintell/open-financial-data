"""Fetch house-clerk-roll-call-votes: official US House roll-call vote XML from the Clerk (1990-present).

One XML file per roll call: https://clerk.house.gov/evs/{year}/roll{NNN}.xml
Each file holds the vote metadata (Congress, session, legis-num such as "H R 7023", question, result,
date, party totals) and a recorded-vote element per member with the bioguide id (name-id), party,
state and the vote cast.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N roll calls of the latest complete calendar year
  limit=None -> every roll call 1990 .. current year, resumable (existing files are skipped);
                a year ends after 3 consecutive missing roll numbers
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://clerk.house.gov/evs/%d/roll%03d.xml"
FIRST_YEAR = 1990


def _roll(year, n, dest):
    if dest.exists():
        return True
    try:
        raw = http.get(BASE % (year, n)).content
    except http.FetchError as e:
        if e.status in (404, 500):
            return False
        raise
    if not raw.lstrip().startswith(b"<?xml") or b"<rollcall-vote" not in raw:
        return False  # the Clerk answers 200 with an <xml>Error...</xml> stub past the last roll
    dest.write_bytes(raw)
    return True


def _year(year, out_dir, max_n):
    d = out_dir / "votes" / str(year)
    d.mkdir(parents=True, exist_ok=True)
    files, misses, n = [], 0, 1
    while max_n is None or n <= max_n:
        dest = d / ("roll%03d.xml" % n)
        if _roll(year, n, dest):
            files.append(str(dest))
            misses = 0
        else:
            misses += 1
            if misses >= 3:
                break
        n += 1
    return files


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    this_year = dt.date.today().year
    if limit is not None:
        files = _year(this_year - 1, out_dir, limit)
        return {"files": files, "records": len(files), "notes": "sample: first %d roll calls of %d" % (limit, this_year - 1)}
    files = []
    for y in range(this_year, FIRST_YEAR - 1, -1):
        files += _year(y, out_dir, None)
    return {"files": files[:50], "records": len(files), "notes": "full: %d roll-call files" % len(files)}
