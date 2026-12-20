"""Fetch ebrd-investments-list: EBRD Investments 1991-2025 workbook (Cover, Summary, project List sheets).

One xlsx published by the EBRD: every operation with country, sector, signing date, net cumulative Bank investment,
portfolio, disbursements, in EUR million. The file name carries the end year and changes each year, so the
fetcher reads the EBRD projects page for the current link and falls back to the 1991-2025 URL.

fetch(out_dir, limit=None): limit is ignored (one 640 KB file); the same code path serves sample and full runs.
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.ebrd.com/home/what-we-do/projects.html"
FALLBACK = "/content/dam/ebrd_dxp/assets/pdfs/publications/ebrd-investments-1991-2025.xlsx"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE, timeout=120)
    m = re.search(r'href="([^"]*ebrd-investments-[0-9-]+\.xlsx)"', html)
    href = m.group(1) if m else FALLBACK
    url = href if href.startswith("http") else "https://www.ebrd.com" + href
    dest = out_dir / Path(href).name
    if not dest.exists():
        http.download(url, dest, resume=False)
    return {"files": [str(dest)], "records": 1, "notes": "xlsx from %s (%d bytes)" % (url, dest.stat().st_size)}
