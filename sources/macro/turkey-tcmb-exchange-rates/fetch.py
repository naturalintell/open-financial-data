"""Fetch turkey-tcmb-exchange-rates: Central Bank of the Republic of Turkey (TCMB) daily indicative exchange-rate bulletins.

URL pattern: https://www.tcmb.gov.tr/kurlar/YYYYMM/DDMMYYYY.xml  (one XML per business day: forex and banknote buy/sell
for ~20 currencies against TRY, plus cross rates). Weekends and public holidays return 404. The archive starts in mid-1996; today's file is /kurlar/today.xml.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N existing bulletins on or after 2024-12-02
  limit=None -> every weekday from 1996-01-01 to today (404s skipped; first file exists from mid-1996); one XML per day; resumable (existing files skipped)
"""

import datetime as dt
from pathlib import Path

from ofd import http

URL = "https://www.tcmb.gov.tr/kurlar/%s/%s.xml"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    day = dt.date(2024, 12, 2) if limit is not None else dt.date(1996, 1, 1)
    today = dt.date.today()
    files, n = [], 0
    while day <= today and (limit is None or n < limit):
        if day.weekday() < 5:
            dest = out_dir / ("%d" % day.year) / ("%s.xml" % day.strftime("%Y%m%d"))
            if dest.exists():
                files.append(str(dest))
                n += 1
            else:
                try:
                    raw = http.get(URL % (day.strftime("%Y%m"), day.strftime("%d%m%Y"))).content
                except http.FetchError as e:
                    if e.status != 404:
                        raise
                    raw = None  # holiday
                if raw and raw.lstrip().startswith(b"<?xml"):
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(raw)
                    files.append(str(dest))
                    n += 1
        day += dt.timedelta(days=1)
    return {"files": files, "records": n, "notes": "one bulletin per business day"}
