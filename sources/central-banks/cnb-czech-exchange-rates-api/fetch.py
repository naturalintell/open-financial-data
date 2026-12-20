"""Fetch cnb-czech-exchange-rates-api: Czech National Bank official CZK exchange-rate fixings (api.cnb.cz/cnbapi).

  GET https://api.cnb.cz/cnbapi/exrates/daily-year?year=YYYY          daily fixings, ~30 major currencies, 1991-
  GET https://api.cnb.cz/cnbapi/fxrates/daily-year?year=YYYY          monthly-month-end fixings of ~150 other currencies, 1991-
One JSON file per year and endpoint. Keyless, no documented rate limit. (The CNB's policy-rate and monetary series sit in the
keyed ARAD database and are not part of this source.)

fetch(out_dir, limit=None)
  limit=N    -> the newest N years of both endpoints
  limit=None -> 1991 to the current year, resumable (the current year is refetched)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

BASE = "https://api.cnb.cz/cnbapi"
ENDPOINTS = [("exrates", "/exrates/daily-year"), ("fxrates", "/fxrates/daily-year")]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    this = dt.date.today().year
    years = list(range(this, 1990, -1))
    if limit is not None:
        years = years[:limit]
    files, rows = [], 0
    for year in years:
        for name, path in ENDPOINTS:
            dest = out_dir / ("%s_%d.json" % (name, year))
            if dest.exists() and year != this:
                data = json.loads(dest.read_text(encoding="utf-8"))
            else:
                try:
                    data = http.get_json(BASE + path, params={"year": year})
                except http.FetchError as e:
                    if e.status in (400, 404):
                        continue
                    raise
                dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            files.append(str(dest))
            rows += len(data.get("rates", []))
    return {"files": files, "records": rows, "notes": "rate rows (one per currency per fixing date)"}
