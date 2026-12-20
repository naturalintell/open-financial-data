"""Fetch fed-stress-tests: Federal Reserve DFAST / CCAR stress test results and scenarios.

The Board publishes one page per cycle (supervisionreg/dfa-stress-tests-YYYY.htm, 2020 onward on
the current URL scheme) linking CSV tables (historic data, baseline and severely adverse scenario
paths, bank-by-bank projected losses and capital ratios, loan-portfolio loss rates), Excel
files (market shocks) and PDF reports (results, methodology, scenarios). This fetcher walks the year
pages and saves every CSV/XLSX/PDF they link under supervisionreg/files or publications/files.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N files of the newest cycle page that links data (CSV first)
  limit=None -> every data file on every year page 2020..next year (skips existing files)
"""

import datetime as dt
import re
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://www.federalreserve.gov"
PAGE = BASE + "/supervisionreg/dfa-stress-tests-%d.htm"
FIRST_YEAR = 2020
EXT = re.compile(r"\.(csv|xlsx|pdf|zip)$", re.I)


def _files_for_year(year):
    try:
        html = http.get_text(PAGE % year)
    except http.FetchError as e:
        if e.status == 404:
            return []
        raise
    out = []
    for href in sorted(set(re.findall(r'href="([^"]+)"', html))):
        full = urllib.parse.urljoin(BASE + "/supervisionreg/", href)
        if not full.startswith(BASE) or not EXT.search(full):
            continue
        if "/supervisionreg/files/" in full or "/publications/files/" in full:
            out.append(full)
    # csv first, then xlsx, then pdf
    out.sort(key=lambda u: ({"csv": 0, "zip": 1, "xlsx": 2, "pdf": 3}[u.rsplit(".", 1)[1].lower()], u))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for year in range(dt.date.today().year + 1, FIRST_YEAR - 1, -1):
        urls = _files_for_year(year)
        if not urls:
            continue
        for url in urls:
            if limit is not None and n >= limit:
                break
            dest = out_dir / str(year) / Path(urllib.parse.urlparse(url).path).name
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            n += 1
        if limit is not None:
            break
    return {"files": files, "records": n, "notes": "records = files downloaded"}
