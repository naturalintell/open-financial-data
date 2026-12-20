"""Fetch fao-food-price-index: FAO Food Price Index (FFPI) monthly history.

The FFPI is a monthly index (2014-2016 = 100) of international prices of cereals, vegetable oils, dairy, meat and
sugar, from 1990. FAO publishes it as CSV and Excel files on https://www.fao.org/worldfoodsituation/foodpricesindex/en/.
The fetcher scrapes the page for the current download links (the URLs carry a version token that changes) and saves
the CSV plus the XLSX workbooks (index levels, and the nominal/real series).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N linked data files (the CSV comes first)
  limit=None -> all linked CSV/XLSX data files on the page
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

PAGE = "https://www.fao.org/worldfoodsituation/foodpricesindex/en/"
HREF = re.compile(r'href="([^"]+\.(?:csv|xlsx)[^"]*)"', re.I)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE, retries=3, timeout=90)
    urls, seen = [], set()
    for h in HREF.findall(html):
        u = urllib.parse.urljoin(PAGE, h.replace("&amp;", "&"))
        base = u.split("?")[0]
        if base not in seen:
            seen.add(base)
            urls.append(u)
    urls.sort(key=lambda u: 0 if u.split("?")[0].endswith(".csv") else 1)
    if limit:
        urls = urls[:limit]
    files = []
    for u in urls:
        dest = out_dir / u.split("?")[0].rsplit("/", 1)[-1]
        http.download(u, dest, retries=3, resume=False)  # snapshot files are rewritten monthly: always refresh
        files.append(str(dest))
    rows = 0
    for f in files:
        if f.endswith(".csv"):
            rows += max(sum(1 for _ in open(f, "rb")) - 4, 0)
    return {"files": files, "records": rows, "notes": "%d files" % len(files)}
