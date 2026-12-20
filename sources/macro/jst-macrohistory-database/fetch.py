"""Fetch jst-macrohistory-database: Jorda-Schularick-Taylor Macrohistory Database (MacroFinance Lab, Univ. of Bonn).

Annual macro-financial panel for 18 advanced economies, 1870-present (credit, money, house prices, equity returns,
bond yields, banking crisis dummies, rates of return on everything). Links are discovered from
https://www.macrohistory.net/database/ (xlsx, dta, documentation PDFs, crisis chronology), so a new release is picked up.

fetch(out_dir, limit=None)
  limit=N    -> the xlsx plus the first N-1 documentation files; 1 = xlsx only
  limit=None -> every download linked on the page (xlsx, dta, PDFs); resumable
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.macrohistory.net/database/"
LINK = re.compile(r'href="(/app/download/\d+/[^"?]+)')


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = []
    for m in LINK.findall(http.get_text(PAGE)):
        if m not in links:
            links.append(m)
    links.sort(key=lambda p: (0 if p.endswith(".xlsx") else 1 if p.endswith((".pdf",)) else 2, p))
    if limit is not None:
        links = links[:limit]
    files = []
    for p in links:
        dest = out_dir / p.rsplit("/", 1)[1]
        if not dest.exists():
            http.download("https://www.macrohistory.net" + p, dest)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d files from %s" % (len(files), PAGE)}
