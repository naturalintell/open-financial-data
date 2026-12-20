"""Fetch phil-fed-large-bank-credit-data: Philadelphia Fed Large Bank Credit Card and Mortgage Data.

Quarterly aggregates built from the confidential FR Y-14M loan-level reports of the largest US banks: credit card
balances, accounts, credit-score and utilisation distributions, delinquency and charge-off rates, originations, and
first-lien mortgage balances and originations. Each CSV on the data page holds the full quarterly history, so the
current four files are the whole dataset; the page also carries the quarterly Insights Report text.

fetch(out_dir, limit=None)
  limit is ignored: four small CSVs and one HTML page.
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.philadelphiafed.org/surveys-and-data/large-bank-credit-card-and-mortgage-data"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    (out_dir / "data_page.html").write_text(html, encoding="utf-8")
    files = [str(out_dir / "data_page.html")]
    links = sorted(set(re.findall(r'href="([^"]+\.csv)"', html)))
    if not links:
        raise http.FetchError("no CSV links found on the data page", 200, PAGE)
    rows = 0
    for href in links:
        url = "https://www.philadelphiafed.org" + href if href.startswith("/") else href
        dest = out_dir / href.rsplit("/", 1)[-1]
        http.download(url, dest, max_bytes=50_000_000)
        rows += max(dest.read_text(encoding="utf-8-sig").count("\n") - 1, 0)
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "%d CSVs, %d quarterly rows" % (len(links), rows)}
