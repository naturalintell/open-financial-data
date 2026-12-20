"""Fetch us-courts-caseload-statistics: US Courts (AO) Federal Judicial Caseload Statistics data tables.

https://www.uscourts.gov/statistics-reports/caseload-statistics-data-tables links ~50 current-year Excel tables for the 12
months ended 30 September: judicial business (jb_*: appeals, district civil and criminal filings by nature of suit, pending cases,
bankruptcy filings by circuit and district) and bankruptcy filings (bf_*: by chapter, by district, business vs non-business,
F-2/F-5A county-level). Older years are published as separate pages (statistics-reports/analysis-reports/..., via the
same site); this fetcher takes whatever the data-tables page links.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N xlsx tables (default sample 6)
  limit=None -> every .xlsx linked from the page (resumable)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.uscourts.gov"
PAGE = BASE + "/statistics-reports/caseload-statistics-data-tables"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    page = http.get_text(PAGE)
    (out_dir / "data-tables-page.html").write_text(page, encoding="utf-8")
    links = list(dict.fromkeys(re.findall(r'href="(/sites/default/files/document/[^"]+\.xlsx?)"', page)))
    if limit is not None:
        links = links[:limit]
    files = [str(out_dir / "data-tables-page.html")]
    for rel in links:
        dest = out_dir / rel.rsplit("/", 1)[1]
        if not dest.exists():
            http.download(BASE + rel, dest, retries=2)
        files.append(str(dest))
    return {"files": files, "records": len(links), "notes": "%d Excel tables" % len(links)}
