"""Fetch nyfed-household-debt-credit: New York Fed Quarterly Report on Household Debt and Credit.

Each quarter the NY Fed (from the Equifax-based Consumer Credit Panel) publishes an Excel workbook
of aggregate balances and delinquency transitions by product (mortgage, HELOC, auto, credit card,
student loan, other), age, geography (state/county/ZIP series are separate workbooks), plus a PDF
narrative report. File names are predictable: HHD_C_Report_YYYYqN.xlsx and HHDC_YYYYQN.pdf under
newyorkfed.org/medialibrary/interactives/householdcredit/data/. The site answers 200 with a small
HTML error page for quarters that do not exist, so we check for the zip signature.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest quarters (xlsx + pdf)
  limit=None -> every quarter that exists back to 2010 (resumable)
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://www.newyorkfed.org/medialibrary/interactives/householdcredit/data/"
FILES = [("xls/HHD_C_Report_%dq%d.xlsx", b"PK"), ("pdf/HHDC_%dQ%d.pdf", b"%PDF")]
FIRST_YEAR = 2010


def _quarters():
    today = dt.date.today()
    y, q = today.year, (today.month - 1) // 3 + 1
    while y >= FIRST_YEAR:
        yield y, q
        q -= 1
        if q == 0:
            y, q = y - 1, 4


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, quarters = [], 0
    for y, q in _quarters():
        if limit is not None and quarters >= limit:
            break
        found = False
        for pattern, magic in FILES:
            url = BASE + pattern % (y, q)
            dest = out_dir / url.rsplit("/", 1)[-1]
            if dest.exists():
                files.append(str(dest))
                found = True
                continue
            try:
                head = http.get(url, max_bytes=8).content
                if not head.startswith(magic):
                    continue
                http.download(url, dest)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
            files.append(str(dest))
            found = True
        if found:
            quarters += 1
    return {"files": files[:20], "records": quarters, "notes": "%d quarters" % quarters}
