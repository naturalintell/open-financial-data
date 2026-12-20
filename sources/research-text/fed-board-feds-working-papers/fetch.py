"""Fetch fed-board-feds-working-papers: the Federal Reserve Board's Finance and Economics Discussion Series (FEDS), 1996 onwards.

Paper ids are YYYYNNN (FEDS 2026-001); the PDF location changed over time, so each id is tried against the known templates:
  2014 and earlier  /pubs/feds/<YYYY>/<YYYY><NN>/<YYYY><NN>pap.pdf      (two-digit number)
  2015 to 2017      /econresdata/feds/<YYYY>/files/<YYYY><NNN>pap.pdf
  2018 onwards      /econres/feds/files/<YYYY><NNN>pap.pdf
A year ends after 8 consecutive misses (missing numbers occur when a paper was withdrawn).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N papers of the current year, counting down to earlier years if needed
  limit=None -> every paper 1996 to now, resumable (existing PDFs are skipped)
"""

import datetime as dt
from pathlib import Path

from ofd import http

HOST = "https://www.federalreserve.gov"


def templates(year, n):
    if year <= 2014:
        return ["/pubs/feds/%d/%d%02d/%d%02dpap.pdf" % (year, year, n, year, n)]
    if year <= 2017:
        return ["/econresdata/feds/%d/files/%d%03dpap.pdf" % (year, year, n)]
    return ["/econres/feds/files/%d%03dpap.pdf" % (year, n), "/econresdata/feds/%d/files/%d%03dpap.pdf" % (year, year, n)]


def find(year, n):
    for path in templates(year, n):
        try:
            if "pdf" in http.head(HOST + path).get("content-type", "").lower():
                return HOST + path
        except http.FetchError:
            continue
    return None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    this_year = dt.date.today().year
    files, total = [], 0
    for year in range(this_year, 1995, -1):
        n, misses = 1, 0
        while misses < 8:
            if limit is not None and len(files) >= limit:
                break
            dest = out_dir / ("%d" % year) / ("feds%d%03d.pdf" % (year, n))
            url = None if dest.exists() else find(year, n)
            if dest.exists() or url:
                if url:
                    http.download(url, dest)
                files.append(str(dest))
                total += dest.stat().st_size
                misses = 0
            else:
                misses += 1
            n += 1
        if limit is not None and len(files) >= limit:
            break
    return {"files": files[:40], "records": len(files), "notes": "%d papers, %.1f MB" % (len(files), total / 1e6)}
