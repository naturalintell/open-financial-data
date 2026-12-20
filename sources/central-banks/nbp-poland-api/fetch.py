"""Fetch nbp-poland-api: Narodowy Bank Polski public API (api.nbp.pl): official PLN exchange-rate tables and gold price.

  GET https://api.nbp.pl/api/exchangerates/tables/{A|B|C}/{start}/{end}/?format=json   (max 93 days per call)
        A = average rates of ~35 major currencies (daily, since 2002-01-02)
        B = average rates of ~115 other currencies (weekly, since 2002)
        C = bid/ask rates of ~13 currencies (daily, since 2002-01-02)
  GET https://api.nbp.pl/api/cenyzlota/{start}/{end}/?format=json                      (NBP gold price PLN/g, since 2013-01-02)
Keyless, no documented rate limit beyond the 93-day window.

fetch(out_dir, limit=None)
  limit=N    -> the N newest 90-day windows of each of the four series
  limit=None -> every window back to 2002 (about 4 x 100 requests); one JSON file per series-window, resumable
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

BASE = "https://api.nbp.pl/api"
SERIES = [
    ("table-a", "/exchangerates/tables/A/%s/%s/", dt.date(2002, 1, 2)),
    ("table-b", "/exchangerates/tables/B/%s/%s/", dt.date(2002, 7, 1)),
    ("table-c", "/exchangerates/tables/C/%s/%s/", dt.date(2002, 1, 2)),
    ("gold", "/cenyzlota/%s/%s/", dt.date(2013, 1, 2)),
]
WINDOW = 90


def _windows(first, today):
    end = today
    while end >= first:
        start = max(first, end - dt.timedelta(days=WINDOW - 1))
        yield start, end
        end = start - dt.timedelta(days=1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    today = dt.date.today()
    files, records = [], 0
    for name, path, first in SERIES:
        for i, (start, end) in enumerate(_windows(first, today)):
            if limit is not None and i >= limit:
                break
            dest = out_dir / ("%s_%s_%s.json" % (name, start, end))
            # the open window (ending today) always changes, so refetch it
            if not dest.exists() or end == today:
                try:
                    data = http.get_json(BASE + path % (start, end), params={"format": "json"})
                except http.FetchError as e:
                    if e.status in (400, 404):  # 404 = no publication in the window
                        continue
                    raise
                dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            else:
                data = json.loads(dest.read_text(encoding="utf-8"))
            files.append(str(dest))
            records += len(data)
    return {"files": files, "records": records, "notes": "records = published tables (A/B/C) or gold price days"}
