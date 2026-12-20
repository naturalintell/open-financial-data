"""Fetch fhfa-conforming-loan-limits: FHFA conforming loan limit values by county for every year published as a flat file.

https://www.fhfa.gov/data/conforming-loan-limit lists, per year, fullcountyloanlimitlist<YEAR>_hera-based_final_flat.csv/.xlsx
(one row per county: state, county FIPS, 1-4 unit limits). The fetcher scrapes the page for every such link and downloads CSV
when listed, else the workbook.
  limit=N    -> sample mode: the newest N year files (N capped at 2)
  limit=None -> every year listed (a few hundred kB each)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.fhfa.gov/data/conforming-loan-limit"
HOST = "https://www.fhfa.gov"


def links():
    html = http.get_text(PAGE, timeout=60)
    hrefs = re.findall(r'href="(/document/d/cll/[^"]+?\.(?:csv|xlsx|xls))"', html, re.I)
    by_year = {}
    for h in hrefs:
        m = re.search(r"(\d{4})", h)
        if not m:
            continue
        cur = by_year.get(m.group(1))
        if cur is None or (h.lower().endswith(".csv") and not cur.lower().endswith(".csv")):
            by_year[m.group(1)] = h
    if not by_year:
        raise http.FetchError("no loan limit files linked on %s" % PAGE, None, PAGE)
    return [(y, HOST + by_year[y]) for y in sorted(by_year, reverse=True)]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = links()
    if limit is not None:
        items = items[: max(1, min(limit, 2))]
    files = []
    for year, url in items:
        dest = out_dir / ("conforming_loan_limits_%s_%s" % (year, url.rsplit("/", 1)[1]))
        if not dest.exists():
            http.download(url, dest, timeout=120)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d yearly files" % len(files)}
