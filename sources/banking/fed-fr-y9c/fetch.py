"""Fetch fed-fr-y9c: FR Y-9C / Y-9LP / Y-9SP bank holding company financial data, quarterly files 1986Q3-2021Q1.

The Federal Reserve Bank of Chicago still serves the historical "BHCF" quarterly CSVs (one file per quarter,
all holding companies, ~550 to ~2,500 columns of MDRM items) as plain links on
https://www.chicagofed.org/banking/financial-institution-reports/bhc-data. Newer quarters (2021Q2 onward)
exist only on www.ffiec.gov/npw, which answers scripted requests with a CAPTCHA page, so they are NOT collected.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest N quarterly files, each cut at 2 MB
  limit=None -> every quarterly CSV linked on the page, whole (skips existing files)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://www.chicagofed.org"
PAGE = BASE + "/banking/financial-institution-reports/bhc-data"
SAMPLE_BYTES = 2_000_000


def _links():
    html = http.get_text(PAGE)
    # the page mixes double- and single-quoted hrefs
    hrefs = set(re.findall(r"""href=["']([^"']*bhcf\d{4}\.csv)["']""", html, re.I))
    return sorted((urllib.parse.urljoin(BASE, h) for h in hrefs), reverse=True)  # newest quarter first within century


def _stamp(url):
    yy, mm = re.search(r"bhcf(\d\d)(\d\d)\.csv", url, re.I).groups()
    return ("19" if int(yy) >= 86 else "20") + yy + mm


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = sorted(_links(), key=_stamp, reverse=True)
    total = len(urls)
    if limit is not None:
        urls = urls[:limit]
    files = []
    for url in urls:
        dest = out_dir / ("bhcf_%s.csv" % _stamp(url))
        if limit is None:
            if not dest.exists():
                http.download(url, dest)
        else:
            http.download(url, dest, max_bytes=SAMPLE_BYTES, resume=False)
        files.append(str(dest))
    return {
        "files": files,
        "records": len(files),
        "notes": "records = quarterly BHCF files (page lists %d, 1986Q3-2021Q1); sample files cut at %d bytes" % (total, SAMPLE_BYTES),
    }
