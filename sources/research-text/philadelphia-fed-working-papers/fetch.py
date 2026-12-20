"""Fetch philadelphia-fed-working-papers: Federal Reserve Bank of Philadelphia Working Papers (1990s to present) as PDFs.

PDFs live at https://www.philadelphiafed.org/-/media/frbp/assets/working-papers/<YYYY>/wp<YY>-<N>.pdf. The number is
zero-padded in some years (wp16-05) and not in others (wp10-5), so both spellings are tried; a missing paper
returns the site's HTML error page with status 200, so every candidate is checked for an application/pdf type.
A year ends after 6 consecutive missing numbers.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest N papers
  limit=None -> every year from this year back to 1995, resumable (existing files are skipped)
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://www.philadelphiafed.org/-/media/frbp/assets/working-papers/%d/wp%02d-%s.pdf"


def find(year, n):
    for tag in ("%02d" % n, "%d" % n):
        url = BASE % (year, year % 100, tag)
        try:
            if "pdf" in http.head(url).get("content-type", "").lower():
                return url
        except http.FetchError:
            continue
    return None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    this_year = dt.date.today().year
    for year in range(this_year, 1994, -1):
        # find the highest number in this year by probing upward, then take newest first
        found, misses, n = [], 0, 1
        while misses < 6:
            if limit is not None and len(files) + len(found) >= limit:
                break
            url = find(year, n)
            if url:
                found.append((n, url))
                misses = 0
            else:
                misses += 1
            n += 1
        for n, url in sorted(found, reverse=True):
            if limit is not None and len(files) >= limit:
                break
            dest = out_dir / str(year) / ("wp%02d-%03d.pdf" % (year % 100, n))
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            total += dest.stat().st_size
        if limit is not None and len(files) >= limit:
            break
    return {"files": files[:60], "records": len(files), "notes": "%.1f MB of PDFs" % (total / 1e6)}
