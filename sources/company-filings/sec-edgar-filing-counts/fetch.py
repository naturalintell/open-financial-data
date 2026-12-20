"""Fetch sec-edgar-filing-counts: SEC DERA's count of public EDGAR filings by year and form type, 1993-present.

One CSV (Year,Type,Count) refreshed quarterly; the file name carries the refresh month (MMYY). The
fetcher reads the data-library page and takes the newest CSV link, with a fallback list of guesses.

fetch(out_dir, limit=None): same either way, the file is 190 KB.
"""

import re
import datetime as dt
from pathlib import Path

from ofd import http

PAGE = "https://www.sec.gov/dera/data/dera_edgarfilingcounts"
BASE = "https://www.sec.gov/files/dera/data/number-edgar-filings-form-type/"


def _candidates():
    try:
        html = http.get_text(PAGE)
        links = re.findall(r'href="([^"]*filings_type_year_[0-9]+\.csv)"', html)
        for href in links:
            yield href if href.startswith("http") else "https://www.sec.gov" + href
    except http.FetchError:
        pass
    today = dt.date.today()
    y, m = today.year, today.month
    for _ in range(24):  # quarter-end months, newest first
        if m in (3, 6, 9, 12):
            yield "%sfilings_type_year_%02d%02d.csv" % (BASE, m, y % 100)
        m -= 1
        if m == 0:
            y, m = y - 1, 12


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for url in _candidates():
        dest = out_dir / "filings_type_year.csv"
        try:
            http.download(url, dest, resume=False)
        except http.FetchError as e:
            if e.status in (403, 404):
                continue
            raise
        rows = max(0, dest.read_text(encoding="utf-8-sig", errors="replace").count("\n") - 1)
        return {"files": [str(dest)], "records": rows, "notes": url}
    raise http.FetchError("no filings_type_year CSV found")
