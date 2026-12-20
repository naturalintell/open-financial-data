"""Fetch ecb-cspp-pepp-corporate-bond-holdings: Eurosystem asset-purchase holdings, security by security.

The ECB publishes, for the Corporate Sector Purchase Programme (CSPP) and the corporate part of the
Pandemic Emergency Purchase Programme (PEPP), a weekly ISIN-level CSV of every bond held
(NCB, ISIN, issuer, maturity, coupon), plus monthly history/breakdown files for APP (ABSPP, CBPP3,
CSPP, PSPP) and PEPP. All are linked from:
  https://www.ecb.europa.eu/mopo/implement/app/html/index.en.html
  https://www.ecb.europa.eu/mopo/implement/pepp/html/index.en.html

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the dated ISIN-level holdings CSV plus the first N breakdown files
  limit=None -> every /mopo/pdf/*.csv|xlsx file linked from the two pages (existing files skipped,
                dated holdings files keep their date so repeated runs build a weekly history)
"""

import re
from pathlib import Path
from urllib.parse import urljoin

from ofd import http

PAGES = [
    "https://www.ecb.europa.eu/mopo/implement/app/html/index.en.html",
    "https://www.ecb.europa.eu/mopo/implement/pepp/html/index.en.html",
]
LINK = re.compile(r'href="(/mopo/pdf/[^"?]+\.(?:csv|xlsx))(?:\?[^"]*)?"', re.I)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = []
    for p in PAGES:
        for m in LINK.findall(http.get_text(p)):
            u = urljoin(p, m)
            if u not in links:
                links.append(u)
    holdings = [u for u in links if "holdings_" in u]
    others = [u for u in links if u not in holdings]
    todo = holdings + others[: (limit if limit else len(others))]
    files, rows, notes = [], 0, []
    for u in todo:
        dest = out_dir / u.rsplit("/", 1)[-1]
        if not dest.exists():
            try:
                http.download(u, dest)
            except http.FetchError as e:
                notes.append("%s: HTTP %s" % (dest.name, e.status))
                continue
        files.append(str(dest))
        if dest.suffix == ".csv":
            rows += max(0, sum(1 for _ in open(dest, "rb")) - 1)
    return {"files": files, "records": rows, "notes": "%d linked files; %s" % (len(links), "; ".join(notes) or "no errors")}
