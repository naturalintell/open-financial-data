"""Fetch sba-sbic-program-reports: SBA's published SBIC program statistics workbooks and PDFs.

Two SBA document pages list the files:
  * SBIC Program Overview Report (quarterly and fiscal-year xlsx, 2020 onwards)
  * SBIC financings to businesses by state (xlsx FY2020-2025 and older PDFs FY2012-2019)
The fetcher reads both pages (www.sba.gov), harvests every xlsx/pdf linked from the SBA's file CDN
(https://cdn.www.sba.gov/app/uploads/...) and downloads them, spreadsheets first.

fetch(out_dir, limit=None)
  limit=N    -> first N files
  limit=None -> every linked file, skipping those on disk
"""

import html
import re
from pathlib import Path
from urllib.parse import quote, unquote, urljoin

from ofd import http

PAGES = [
    "https://www.sba.gov/document/report-small-business-investment-company-sbic-program-overview-report/",
    "https://www.sba.gov/document/report-sbic-state-state-financing-report/",
]
LINK = re.compile(r'href="((?:https://cdn\.www\.sba\.gov)?/app/uploads/[^"?]+\.(?:xlsx?|pdf|csv))(?:\?[^"]*)?"', re.I)


def list_files():
    seen, out = set(), []
    for page in PAGES:
        h = http.get_text(page)
        for m in LINK.finditer(h):
            u = quote(urljoin(page, html.unescape(m.group(1))), safe=":/%")
            if u not in seen:
                seen.add(u)
                out.append(u)
    out.sort(key=lambda u: (not re.search(r"\.xlsx?$", u, re.I), u))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = list_files()
    files, total = [], 0
    for u in urls[: limit if limit else None]:
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", unquote(u.rsplit("/", 1)[1]))
        dest = out_dir / (u.rsplit("/", 2)[1] + "_" + name)
        if not dest.exists():
            try:
                http.download(u, dest)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d of %d linked files, %d bytes" % (len(files), len(urls), total)}
