"""Fetch ritter-ipo-data: Jay Ritter's IPO data page (UF Warrington).

The page links ~70 files (xlsx/xls spreadsheets of IPO lists, founding dates, underwriter rankings,
and PDF statistic tables for the US and ~55 other countries). The fetcher reads the page, collects every
linked data file (xlsx, xls, pdf, csv, zip, txt) and saves each as is. Spreadsheets first, so a small
sample contains real tabular data.

fetch(out_dir, limit=None)
  limit=N    -> first N files (spreadsheets before PDFs)
  limit=None -> every linked file, skipping those already on disk
"""

import html
import re
from pathlib import Path
from urllib.parse import urljoin

from ofd import http

PAGE = "https://site.warrington.ufl.edu/ritter/ipo-data/"
LINK = re.compile(r'href="([^"]+\.(?:xlsx?|pdf|csv|zip|txt))"', re.I)


def list_files():
    page = http.get_text(PAGE)
    seen, out = set(), []
    for m in LINK.finditer(page):
        u = urljoin(PAGE, html.unescape(m.group(1)))
        if "warrington.ufl.edu" in u and u not in seen:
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
        dest = out_dir / Path(u.split("?")[0]).name
        if not dest.exists():
            try:
                http.download(u, dest)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d files of %d linked, %d bytes" % (len(files), len(urls), total)}
