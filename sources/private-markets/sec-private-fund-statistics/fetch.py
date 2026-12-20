"""Fetch sec-private-fund-statistics: SEC Division of Investment Management quarterly Private Funds Statistics
(aggregates from Form PF and Form ADV): a PDF report and an XLSX of supporting data per quarter.

File names and folders are irregular (2025 Q4 is "private-fund-statistics-...", 2023 Q2/Q3 carry dates, the 2025 Q1
workbook lacks "-supporting-data", paths sit under /files/investment/ and /divisions/investment/...), so the
fetcher reads every real link from the archive page (45 quarters, 2014 Q4 onward) instead of building names.
"Accessible"/"508" duplicates of the same PDF are skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest quarters (PDF + XLSX each)
  limit=None -> every quarter on the page, resumable (existing files are skipped)

Needs OFD_CONTACT in .env (sec.gov requires a contact email in the User-Agent).
"""

import re
from pathlib import Path

from ofd import http
from ofd.kit import edgar

ARCHIVE = "https://www.sec.gov/data-research/investment-management-data/division-investment-management-private-fund-statistics"
LINK = r"private-?funds?-?stat[^/]*\.(pdf|xlsx)(\?.*)?$"
DUP = re.compile(r"accessible|508", re.I)
QUARTER = re.compile(r"(20\d\d)[-_]?q([1-4])", re.I)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = [u for u in edgar.page_links(ARCHIVE, LINK) if not DUP.search(u.rsplit("/", 1)[-1])]  # page order = newest first
    files, quarters = [], []
    for url in urls:
        m = QUARTER.search(url.rsplit("/", 1)[-1])
        key = (m.group(1), m.group(2)) if m else url
        if key not in quarters:
            if limit is not None and len(quarters) >= limit:
                continue
            quarters.append(key)
        try:
            files.append(str(edgar.save_download(url, out_dir)))
        except http.FetchError as e:
            if e.status not in (403, 404):
                raise
    return {
        "files": files,
        "records": len(quarters),
        "notes": "%d quarters, %d files from %d links" % (len(quarters), len(files), len(urls)),
    }
