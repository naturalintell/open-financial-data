"""Fetch uk-house-price-index: UK House Price Index (HM Land Registry, ONS, Registers of Scotland, LPS Northern Ireland).

The monthly 'full file' CSV (UK-HPI-full-file-YYYY-MM.csv, ~60 MB) holds the average price, index, percentage changes, sales volumes
and prices by property type, buyer status, tenure, new/existing and financing for every UK country, region and local authority since 1968.
The latest file is found by probing recent months (newest first) on publicdata.landregistry.gov.uk.
  limit=N    -> sample mode: first N MB of the latest file
  limit=None -> the whole file
"""

import datetime as dt
from pathlib import Path

from ofd import http

URL = "https://publicdata.landregistry.gov.uk/market-trend-data/house-price-index-data/UK-HPI-full-file-%04d-%02d.csv"


def latest():
    d = dt.date.today().replace(day=1)
    for _ in range(8):
        url = URL % (d.year, d.month)
        try:
            http.get(url, max_bytes=1, retries=0)
            return url
        except http.FetchError as e:
            if e.status not in (403, 404):
                raise
        d = (d - dt.timedelta(days=1)).replace(day=1)
    raise http.FetchError("no UK-HPI full file found for the last 8 months", None, URL)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    url = latest()
    dest = out_dir / url.rsplit("/", 1)[1]
    if limit is not None:
        dest = dest.with_suffix(".sample.csv")
    if not dest.exists():
        http.download(url, dest, max_bytes=max(1, limit) * 1_000_000 if limit is not None else None)
    with open(dest, "rb") as fh:
        n = sum(1 for _ in fh) - 1
    return {"files": [str(dest)], "records": n, "notes": "source %s" % url}
