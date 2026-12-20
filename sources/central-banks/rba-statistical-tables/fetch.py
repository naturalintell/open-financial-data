"""Fetch rba-statistical-tables: every CSV statistical table of the Reserve Bank of Australia.

https://www.rba.gov.au/statistics/tables/ lists ~230 CSV files (interest rates, exchange rates, money and credit,
financial aggregates, balance sheet and open market operations, payments, banking, Australian household/business
finance, international). Each is a static CSV with a header block describing series ids and units.

fetch(out_dir, limit=None)
  limit=N    -> first N CSV tables on the page
  limit=None -> all tables (about 233 files); resumable
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.rba.gov.au"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "tables").mkdir(parents=True, exist_ok=True)
    html = http.get_text(BASE + "/statistics/tables/")
    links = list(dict.fromkeys(re.findall(r'href="(/statistics/tables/csv/[^"]+\.csv)"', html)))
    if limit:
        links = links[:limit]
    files, rows = [], 0
    for link in links:
        dest = out_dir / "tables" / link.rsplit("/", 1)[-1]
        if not dest.exists():
            http.download(BASE + link, dest)
        files.append(str(dest))
        with open(dest, "rb") as fh:
            rows += sum(1 for _ in fh)
    return {"files": files, "records": rows, "notes": "%d CSV tables (records = lines)" % len(links)}
