"""Fetch au-apra-insurance-statistics: APRA statistical publications for insurers (Australia).

APRA (Australian Prudential Regulation Authority) posts Excel databases for each insurance sector:
  quarterly-general-insurance-performance-statistics      general insurers: premiums, claims, reserves, capital, by class
  quarterly-life-insurance-performance-statistics         life insurers (current and historical 2008-)
  quarterly-private-health-insurance-performance-statistics  private health insurers (financials)
  quarterly-private-health-insurance-statistics           health fund membership, benefits, hospital and medical services
  life-insurance-claims-and-disputes-statistics           life claims, declined claims and disputes
Each page links the current database workbook, historical workbooks and a specification file.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N workbooks found (pages are visited in the order above)
  limit=None -> every .xlsx linked from the five pages (resumable: existing files are skipped)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://www.apra.gov.au/news-and-publications/"
PAGES = [
    "quarterly-general-insurance-performance-statistics",
    "quarterly-life-insurance-performance-statistics",
    "quarterly-private-health-insurance-performance-statistics",
    "quarterly-private-health-insurance-statistics",
    "life-insurance-claims-and-disputes-statistics",
]
LINK = re.compile(r'href="([^"]+\.xlsx)"', re.I)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    targets = []
    for page in PAGES:
        html = http.get_text(BASE + page)
        for href in LINK.findall(html):
            url = urllib.parse.urljoin(BASE + page, href.replace("&amp;", "&"))
            if (page, url) not in targets:
                targets.append((page, url))
        if limit is not None and len(targets) >= limit:
            break
    if not targets:
        raise RuntimeError("no .xlsx links found on APRA pages; layout may have changed")
    if limit is not None:
        targets = targets[:limit]
    files, nbytes = [], 0
    for page, url in targets:
        name = urllib.parse.unquote(url.rsplit("/", 1)[-1])
        dest = out_dir / page / re.sub(r"[^A-Za-z0-9._ ()-]", "_", name)
        if not dest.exists():
            http.download(url, dest)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d workbooks, %d bytes; records counts files" % (len(files), nbytes)}
