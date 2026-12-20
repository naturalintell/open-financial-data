"""Fetch cftc-swaps-report: every weekly CFTC Swaps Report workbook (2012-present).

The Archive page lists each weekly edition as an .xlsx link (the link locations changed over the
years: /idc/groups/public/@swapsreport/..., /sites/default/files/idc/..., /sites/default/files/YYYY-MM/...).
This fetcher scrapes all .xlsx links from the page, dedupes by file name, and downloads newest first.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest workbooks
  limit=None -> every workbook (about 1,300 links, resumable: existing files are skipped)
Raw .xlsx files are saved untouched (parsing needs a spreadsheet reader, not in the stdlib helpers).
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://www.cftc.gov"
ARCHIVE = BASE + "/MarketReports/SwapsReports/Archive/index.htm"
LINK = re.compile(r'href="([^"]+?\.xlsx)"', re.I)
DATE = re.compile(r"(\d{1,2})_(\d{1,2})_(\d{4})")


def _sort_key(item):
    name = item[0]
    m = DATE.search(name)
    if m:  # newest first
        mm, dd, yy = (int(x) for x in m.groups())
        return (-(yy * 10000 + mm * 100 + dd), name)
    return (0, name)


def list_workbooks():
    html = http.get_text(ARCHIVE)
    found = {}
    for href in LINK.findall(html):
        url = urllib.parse.urljoin(BASE, href)
        name = urllib.parse.unquote(url.rsplit("/", 1)[1])
        found.setdefault(name, url)
    return sorted(found.items(), key=_sort_key)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = list_workbooks()
    if not items:
        raise RuntimeError("no .xlsx links on %s (page layout changed?)" % ARCHIVE)
    chosen = items if limit is None else items[:limit]
    files, nbytes, skipped = [], 0, 0
    for name, url in chosen:
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
        dest = out_dir / safe
        if not dest.exists():
            try:
                http.download(url, dest, retries=2)
            except http.FetchError as e:
                if e.status == 404:  # a few archive links are dead
                    skipped += 1
                    continue
                raise
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {
        "files": files[:20],
        "records": len(files),
        "notes": "%d of %d workbook links fetched (%d dead links skipped), %d bytes" % (len(files), len(items), skipped, nbytes),
    }
