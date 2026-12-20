"""Fetch fed-payments-study-data: Federal Reserve Payments Study (FRPS) data tables, reports and page text.

Starts from the FRPS index pages and downloads, from federalreserve.gov and frbservices.org research assets:
  - the data tables (xls/xlsx/csv): noncash payment counts and values by instrument (cards, ACH, checks, prepaid),
    the depository financial institutions payments study (DFIPS), top-100 institutions, fraud data, 2016-2024
  - the PDF reports back to 2001 and the survey instruments
  - the HTML pages with the detailed findings, methodology notes and topline results

  html/<name>.htm      page source of each FRPS page followed (findings, notes, tables)
  files/<name>         every data and report file linked from those pages (raw; xls/xlsx/pdf need third-party parsers)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the index pages plus the first N linked files
  limit=None -> all linked files (resumable: existing files are skipped)
"""

import re
from pathlib import Path
from urllib.parse import urljoin

from ofd import http

HOST = "https://www.federalreserve.gov"
INDEX = [
    "/paymentsystems/fr-payments-study.htm",
    "/paymentsystems/frps_previous.htm",
    "/paymentsystems/frps_related.htm",
    "/paymentsystems/frps_about.htm",
    "/paymentsystems/frps_survey.htm",
]
FILE_RE = re.compile(r'href="([^"#]+\.(?:xlsx|xls|csv|pdf))"', re.I)
PAGE_RE = re.compile(r'href="(/paymentsystems/frps[^"#]*\.htm)"', re.I)
OK_HOSTS = ("www.federalreserve.gov", "www.frbservices.org")
SKIP = ("researchgate.net",)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "html").mkdir(parents=True, exist_ok=True)
    (out_dir / "files").mkdir(parents=True, exist_ok=True)
    pages, files = [], []
    seen_pages = set(INDEX)
    queue = list(INDEX)
    while queue:
        path = queue.pop(0)
        html = http.get_text(HOST + path)
        dest = out_dir / "html" / path.strip("/").replace("/", "_")
        dest.write_text(html, encoding="utf-8")
        pages.append(str(dest))
        for m in PAGE_RE.findall(html):
            if m not in seen_pages:
                seen_pages.add(m)
                queue.append(m)
        for m in FILE_RE.findall(html):
            url = urljoin(HOST + path, m)
            host = url.split("/")[2]
            if host in OK_HOSTS and url not in files and not any(s in url for s in SKIP):
                files.append(url)
    got, nbytes = [], 0
    for url in files[: limit if limit is not None else len(files)]:
        dest = out_dir / "files" / url.split("/")[-1]
        if not dest.exists():
            try:
                http.download(url, dest, timeout=300)
            except http.FetchError:
                continue
        got.append(str(dest))
        nbytes += dest.stat().st_size
    return {
        "files": pages + got,
        "records": len(got),
        "notes": "%d pages followed, %d linked files found, %d downloaded (%d bytes)" % (len(pages), len(files), len(got), nbytes),
    }
