"""Fetch bu-gdp-chinese-overseas-lending: Boston University Global Development Policy Center China lending databases.

  Chinese Loans to Africa (CLA) Database 2000-2025: loan-level commitments by Chinese lenders to African governments
  and SOEs (lender, borrower, sector, amount, year, terms).
  China's Overseas Development Finance (CODF) Database 2025: Chinese policy-bank and state-lender finance worldwide
  (English and Chinese editions).
The xlsx links are read from the two BU download pages (their file names change with each release); the 2026/02 CLA and
2025/06 CODF URLs are the fallback. Note: BU's server answers HEAD with 403 but serves GET.

fetch(out_dir, limit=None): limit ignored (three small files, 0.2 to 0.5 MB each).
"""

import re
from pathlib import Path

from ofd import http

PAGES = [
    "https://www.bu.edu/gdp/chinese-loans-to-africa-database-data-download/",
    "https://www.bu.edu/gdp/chinas-overseas-development-finance-database-data-download",
]
FALLBACK = [
    "https://www.bu.edu/gdp/files/2026/02/CLA-Database-Raw-Data-Public-2025-FIN.xlsx",
    "https://www.bu.edu/gdp/files/2025/06/CODF-Database-Dataset-2025-EN.xlsx",
    "https://www.bu.edu/gdp/files/2025/06/CODF-Database-Dataset-2025-CN.xlsx",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = []
    for page in PAGES:
        try:
            html = http.get_text(page, timeout=120)
        except http.FetchError:
            continue
        for h in re.findall(r'href="([^"]+\.xlsx)"', html):
            urls.append(h if h.startswith("http") else "https://www.bu.edu" + h)
    urls = list(dict.fromkeys(urls)) or FALLBACK
    files = []
    for u in urls:
        dest = out_dir / Path(u).name
        if not dest.exists():
            http.download(u, dest, resume=False)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "xlsx workbooks: " + ", ".join(Path(f).name for f in files)}
