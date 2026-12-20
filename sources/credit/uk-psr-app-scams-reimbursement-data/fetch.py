"""Fetch uk-psr-app-scams-reimbursement-data: UK Payment Systems Regulator APP (authorised push payment) scam data.

Covers the quarterly reimbursement dashboard (HTML text), the per-firm APP fraud performance data pages (2022-2024 tables) and the
PDF reports they link (firm-level reimbursement rate, scams sent and received per GBP million of payments).

fetch(out_dir, limit=None):
  limit=N    -> sample: the first N documents of the list below (pages first, then PDFs)
  limit=None -> all pages and every PSR-hosted PDF linked from them; existing files are skipped
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.psr.org.uk"
PAGES = [
    "/information-for-consumers/app-scams-reimbursement-dashboard/",
    "/information-for-consumers/app-fraud-performance-data/",
    "/information-for-consumers/app-fraud-performance-data/app-fraud-performance-data-2023-tables/",
    "/our-work/app-scams/our-app-scams-performance-data-reports/",
    "/our-work/app-scams/app-scams-publications/",
]
PDF_PAT = re.compile(r'href="([^"]+\.pdf)"')


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, pdfs = [], {}
    for page in PAGES:
        if limit and len(files) >= limit:
            break
        name = page.strip("/").replace("/", "__") + ".html"
        dest = out_dir / name
        try:
            html = http.get_text(BASE + page) if not dest.exists() else dest.read_text(encoding="utf-8", errors="replace")
        except http.FetchError:
            continue
        if not dest.exists():
            dest.write_text(html, encoding="utf-8")
        files.append(str(dest))
        for href in PDF_PAT.findall(html):
            url = href if href.startswith("http") else BASE + href
            if not url.startswith(BASE + "/"):
                continue  # third-party PDFs (for example UK Finance) carry their own copyright; PSR documents only
            pdfs[url] = url.rsplit("/", 1)[1]
    for url, name in pdfs.items():
        if limit and len(files) >= limit:
            break
        dest = out_dir / name
        if not dest.exists():
            try:
                http.download(url, dest, timeout=180)
            except http.FetchError:
                continue
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d pages and linked PDFs" % len(files)}
