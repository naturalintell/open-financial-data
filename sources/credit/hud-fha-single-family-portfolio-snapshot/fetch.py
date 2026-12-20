"""Fetch hud-fha-single-family-portfolio-snapshot: HUD FHA Single Family Portfolio Snapshot (loan-level monthly endorsements).

https://www.hud.gov/stat/sfh/fha-sf-portfolio-snapshot links one workbook per month (Excel since Aug 2017, WinZip before, back to
Feb 2010) plus a Data Definitions PDF. Each workbook has Purchase and Refinance data sheets with one row per newly
endorsed FHA loan: state, county, city, ZIP, sponsor, originating mortgagee id/name, down-payment source, loan type, product,
interest rate, loan amount, endorsement year/month. The workbooks are saved as they are (parsing needs an xlsx reader, which the
standard library does not include).

  limit=N    -> sample mode: the N newest monthly workbooks (about 9 MB each)
  limit=None -> every monthly workbook plus the data-definitions PDF, resumable (existing files are skipped)
"""

import re
from pathlib import Path
from urllib.parse import urljoin, unquote

from ofd import http

PAGE = "https://www.hud.gov/stat/sfh/fha-sf-portfolio-snapshot"


def _links():
    html = http.get_text(PAGE, timeout=120)
    seen, out = set(), []
    for href in re.findall(r'href="([^"]+)"', html):
        low = href.lower()
        if low.endswith((".xlsx", ".xls", ".zip")) or "doc_16618" in low:
            url = urljoin(PAGE, href)
            if url not in seen:
                seen.add(url)
                out.append(url)
    return out  # page order is newest first


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = _links()
    data = [u for u in links if not u.lower().endswith(".pdf")]
    pdfs = [u for u in links if u.lower().endswith(".pdf")]
    todo = data[:limit] if limit is not None else data + pdfs
    files = []
    for url in todo:
        dest = out_dir / unquote(url.rsplit("/", 1)[1])
        if not dest.exists():
            http.download(url, dest, timeout=300, retries=5)
        files.append(str(dest))
    return {
        "files": files,
        "records": len(files),
        "notes": "records = workbooks; the page lists %d monthly files (newest first)" % len(data),
    }
