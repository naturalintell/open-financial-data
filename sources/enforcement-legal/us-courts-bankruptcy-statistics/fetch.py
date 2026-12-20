"""Fetch us-courts-bankruptcy-statistics: US Courts quarterly bankruptcy filing statistics (tables F, F-2, F-5A and releases).

The landing page lists one release page per quarter (March 2007 to the latest); each release page links table pages (F, F-2, F-2 one-month/three-month, F-5A) that each link an Excel workbook of filings by chapter, by district, by business/non-business, with year-over-year change.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest quarterly releases, Excel files only
  limit=None -> every quarterly release (about 80) with every .xlsx or .xls (pre-2018 releases) linked from it; existing files are skipped
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.uscourts.gov"
LANDING = BASE + "/data-news/reports/statistical-reports/bankruptcy-filings-statistics"
MONTHS = {"march": 3, "june": 6, "september": 9, "december": 12}


def _order(link):
    m = re.search(r"/(march|june|september|december)-(\d{4})-", link)
    return (int(m.group(2)), MONTHS[m.group(1)]) if m else (0, 0)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(LANDING)
    pages = sorted(
        set(re.findall(r'href="(/data-news/reports/statistical-reports/bankruptcy-filing-statistics/[^"]+)"', html)),
        key=_order,
        reverse=True,
    )
    pages = [p for p in pages if _order(p) != (0, 0)]  # drop the data-visualizations page
    if limit is not None:
        pages = pages[:limit]
    files, seen = [], set()
    for p in pages:
        page = http.get_text(BASE + p)
        tables = sorted(set(re.findall(r'href="(/data-news/data-tables/[^"]+/bankruptcy-filings/[^"]+)"', page)))
        for t in tables:
            tpage = http.get_text(BASE + t)
            for href in re.findall(r'href="([^"]+\.xlsx?)"', tpage):
                if href in seen:
                    continue
                seen.add(href)
                dest = out_dir / href.rsplit("/", 1)[-1]
                if not dest.exists():
                    http.download(BASE + href if href.startswith("/") else href, dest)
                files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d quarterly release pages, %d Excel workbooks" % (len(pages), len(files))}
