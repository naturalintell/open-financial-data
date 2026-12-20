"""Fetch treasury-ssbci2-reports: Treasury SSBCI 2.0 programme reports and capital-programme datasets.

The reports page links quarterly reports, annual reports, data releases and transaction-level xlsx datasets
(SSBCI Capital Program transactions for the 2022-2023 and 2022-2024 reporting years) under
home.treasury.gov/system/files/. The fetcher harvests every xlsx/csv/pdf link on the page and
downloads it, spreadsheets first.

fetch(out_dir, limit=None)
  limit=N    -> first N files (spreadsheets first)
  limit=None -> every linked file, skipping those on disk
"""

import html
import re
from pathlib import Path
from urllib.parse import urljoin

from ofd import http

PAGE = (
    "https://home.treasury.gov/policy-issues/small-business-programs/state-small-business-credit-initiative-ssbci/ssbci-2-program-reports"
)
LINK = re.compile(r'href=["\']?([^"\' >]*system/files/[^"\' >]+\.(?:xlsx?|csv|pdf))', re.I)


def list_files():
    page = http.get_text(PAGE)
    seen, out = set(), []
    for m in LINK.finditer(page):
        u = urljoin(PAGE, html.unescape(m.group(1)))
        if u not in seen:
            seen.add(u)
            out.append(u)
    out.sort(key=lambda u: (not re.search(r"\.(xlsx?|csv)$", u, re.I), u))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = list_files()
    files, total = [], 0
    for u in urls[: limit if limit else None]:
        dest = out_dir / Path(u).name
        if not dest.exists():
            try:
                http.download(u, dest)
            except http.FetchError as e:
                if e.status == 404:  # the page still links a few withdrawn files
                    continue
                raise
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d of %d linked files, %d bytes" % (len(files), len(urls), total)}
