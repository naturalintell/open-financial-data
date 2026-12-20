"""Fetch sec-fails-to-deliver: SEC consolidated fails-to-deliver (FTD) data from the NSCC.

Pipe-delimited text (SETTLEMENT DATE|CUSIP|SYMBOL|QUANTITY (FAILS)|DESCRIPTION|PRICE) in zips:
  2009-07 onward   /files/data/fails-deliver-data/cnsfails{YYYY}{MM}{a|b}.zip   (a = first half, b = second half)
  2004-Q1 to 2009-06 (quarterly) /files/data/frequently-requested-foia-document-fails-deliver-data/cnsp_sec_fails_{YYYY}q{N}.zip
Needs OFD_CONTACT in .env (sec.gov requires a contact in the User-Agent); without it the harness reports needs_setup.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent half-month files
  limit=None -> every file from 2004 (resumable: existing zips are skipped)
"""

import datetime as dt
from pathlib import Path

from ofd import http

# The SEC page links the same naming scheme from two folders depending on the period (checked against the page's
# hrefs: 2026-11 is in fails-deliver-data/, 2009-07 in frequently-requested-foia-document-fails-deliver-data/,
# 2009 Q2 in the foia folder, 2004 Q1 in fails-deliver-data/), so every name is tried in both folders.
FOLDERS = [
    "https://www.sec.gov/files/data/fails-deliver-data/",
    "https://www.sec.gov/files/data/frequently-requested-foia-document-fails-deliver-data/",
]
NEW = "cnsfails%04d%02d%s.zip"
OLD = "cnsp_sec_fails_%dq%d.zip"


def _urls():
    today = dt.date.today()
    y, m = today.year, today.month
    while (y, m) >= (2009, 7):
        for half in ("b", "a"):
            yield NEW % (y, m, half)
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    for yy in range(2009, 2003, -1):
        for q in (4, 3, 2, 1):
            if (yy, q) <= (2009, 2):
                yield OLD % (yy, q)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for name in _urls():
        if limit is not None and n >= limit:
            break
        dest = out_dir / name
        if not dest.exists():
            ok = False
            for folder in FOLDERS:
                try:
                    http.download(folder + name, dest, retries=1)
                    ok = True
                    break
                except http.FetchError as e:
                    if e.status in (403, 404):  # wrong folder, or period not yet published
                        continue
                    raise
            if not ok:
                continue
        files.append(str(dest))
        n += 1
    return {"files": files[:30], "records": n, "notes": "%d zip files" % n}
