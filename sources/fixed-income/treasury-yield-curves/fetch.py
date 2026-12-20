"""Fetch treasury-yield-curves: Treasury daily interest-rate CSVs, one file per rate type and year.

Rate types (home.treasury.gov Interest Rate Statistics):
  daily_treasury_yield_curve        par yield curve (CMT), 1990-
  daily_treasury_bill_rates         bank-discount and coupon-equivalent bill rates, 2002-
  daily_treasury_long_term_rate     long-term rates and extrapolation factors, 2000-
  daily_treasury_real_yield_curve   par real yield curve (TIPS), 2003-
  daily_treasury_real_long_term     real long-term average rate, 2000-

fetch(out_dir, limit=None)
  limit=N    -> sample: N year-files, newest year first, cycling through the five rate types
  limit=None -> every year of every type (about 150 small CSVs), resumable
"""

import datetime as dt
from pathlib import Path

from ofd import http

URL = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/%d/all"
TYPES = {  # type -> first year with data
    "daily_treasury_yield_curve": 1990,
    "daily_treasury_bill_rates": 2002,
    "daily_treasury_long_term_rate": 2000,
    "daily_treasury_real_yield_curve": 2003,
    "daily_treasury_real_long_term": 2000,
}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    this_year = dt.date.today().year
    jobs = []
    for year in range(this_year, 1989, -1):
        for typ, first in TYPES.items():
            if year >= first:
                jobs.append((typ, year))
    if limit is not None:
        jobs = jobs[:limit]
    files, rows = [], 0
    for typ, year in jobs:
        dest = out_dir / ("%s_%d.csv" % (typ, year))
        current = year == this_year
        if not dest.exists() or current:
            resp = http.get(URL % year, params={"type": typ, "field_tdr_date_value": year, "page": "", "_format": "csv"})
            text = resp.text
            if not text.lstrip().lower().startswith("date"):
                raise http.FetchError("unexpected body for %s %d: %r" % (typ, year, text[:120]))
            dest.write_text(text, encoding="utf-8")
        files.append(str(dest))
        rows += max(0, sum(1 for _ in open(dest, encoding="utf-8")) - 1)
    return {"files": files, "records": rows, "notes": "%d year-files" % len(files)}
