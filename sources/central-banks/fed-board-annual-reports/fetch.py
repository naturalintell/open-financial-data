"""Fetch fed-board-annual-reports: Annual Report of the Board of Governors of the Federal Reserve System (2010-present PDFs).

https://www.federalreserve.gov/publications/annual-report.htm links one PDF per year (path varies by year:
/publications/annual-report/files/<year>-annual-report.pdf for 2010-2015, /publications/files/<year>-annual-report.pdf later).
Earlier annual reports (1914-2009) are on FRASER (catalogued as 'fraser') and the Internet Archive.

fetch(out_dir, limit=None)
  limit=N    -> the N most recent annual report PDFs, each capped at 6 MB
  limit=None -> every annual report PDF linked on the page (resumable: existing files are skipped)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

PAGE = "https://www.federalreserve.gov/publications/annual-report.htm"
LINK = re.compile(r'href="([^"]*?(\d{4})-annual-report\.pdf)"')


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    found = {}
    for href, year in LINK.findall(http.get_text(PAGE)):
        found[year] = urllib.parse.urljoin(PAGE, href)
    years = sorted(found, reverse=True)
    if limit is not None:
        years = years[:limit]
    files = []
    for y in years:
        dest = out_dir / ("%s-annual-report.pdf" % y)
        if not dest.exists():
            http.download(found[y], dest, max_bytes=6_000_000 if limit is not None else None)
        files.append(str(dest))
    return {
        "files": files,
        "records": len(files),
        "notes": "%d annual report PDFs (%s to %s)" % (len(files), years[-1] if years else "", years[0] if years else ""),
    }
