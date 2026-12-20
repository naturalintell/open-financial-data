"""Fetch nyse-trading-halts-history: NYSE Group trading halts and resumptions (LULD pauses, news pending, regulatory halts).

The NYSE site exposes a CSV download behind its trade-halts page:
  https://www.nyse.com/api/trade-halts/historical/download?haltDateFrom=YYYY-MM-DD&haltDateTo=YYYY-MM-DD
Columns: Halt Date, Halt Time, Symbol, Name, Exchange, Reason, Resume Date, NYSE Resume Time.
History begins in late 2019. One file per calendar month is written (resumable: existing files are skipped);
the current (open) halts are also saved as current.csv.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent months
  limit=None -> every month from 2019-12 to today
"""

import calendar
import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://www.nyse.com/api/trade-halts/"
START = (2019, 11)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    today = dt.date.today()
    y, m = today.year, today.month
    files, records, months = [], 0, 0
    while (y, m) >= START and (limit is None or months < limit):
        dest = out_dir / ("halts-%04d-%02d.csv" % (y, m))
        last = calendar.monthrange(y, m)[1]
        is_current = (y, m) == (today.year, today.month)
        if is_current or not dest.exists():
            r = http.get(
                BASE + "historical/download",
                params={"haltDateFrom": "%04d-%02d-01" % (y, m), "haltDateTo": "%04d-%02d-%02d" % (y, m, last)},
            )
            dest.write_bytes(r.content)
        n = max(dest.read_text(encoding="utf-8-sig", errors="replace").count("\n") - 1, 0)
        records += n
        files.append(str(dest))
        months += 1
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    cur = out_dir / "current.csv"
    cur.write_bytes(http.get(BASE + "current/download").content)
    files.append(str(cur))
    return {"files": files[:20], "records": records, "notes": "%d monthly files, %d halt rows" % (months, records)}
