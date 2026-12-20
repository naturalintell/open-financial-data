"""Fetch fed-sloos: Federal Reserve Senior Loan Officer Opinion Survey on Bank Lending Practices.

Quarterly survey of ~80 US banks on credit standards, loan demand and terms. Two pieces:
  1. the full time-series data package (FRB_SLOOS_xml.zip: sloos_data.xml + XSDs), and
  2. the narrative survey-results pages (federalreserve.gov/data/sloos/sloos-YYYYMM.htm and the
     older .../sloos/YYYYMM/default.htm), linked from https://www.federalreserve.gov/data/sloos.htm.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the data zip plus the newest N survey pages
  limit=None -> the data zip plus every survey page linked (skips existing files)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.federalreserve.gov"
INDEX = BASE + "/data/sloos.htm"
ZIP = BASE + "/releases/sloos/data/FRB_SLOOS_xml.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    dz = out_dir / "FRB_SLOOS_xml.zip"
    if not dz.exists():
        http.download(ZIP, dz)
    files.append(str(dz))
    html = http.get_text(INDEX)
    pages = sorted(set(re.findall(r'href="(/data/sloos/(?:sloos-\d{6}\.htm|\d{6}/default\.htm))"', html)), reverse=True)
    if limit is not None:
        pages = pages[:limit]
    n = 0
    for href in pages:
        dest = out_dir / "pages" / (re.sub(r"[^A-Za-z0-9._-]+", "_", href.strip("/")))
        if not dest.exists():
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(http.get(BASE + href).content)
        files.append(str(dest))
        n += 1
    return {"files": files, "records": n, "notes": "records = survey pages; plus the data zip"}
