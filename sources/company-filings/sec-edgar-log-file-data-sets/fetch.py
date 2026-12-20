"""Fetch sec-edgar-log-file-data-sets: SEC's EDGAR web-server log files (who downloaded which filing), CSV per day.

Two releases: 2003-01-01 to 2017-06-30 and 2020-05-19 to 2025-06-30 (July 2017 - May 18 2020 withdrawn).
URL: /dera/data/Public-EDGAR-log-file-data/{yyyy}/Qtr{q}/log{yyyymmdd}.zip, each zip holds one CSV
(ip anonymised last octet, date, time, zone, cik, accession, extension, code, size, idx, norefer, noagent, find, crawler, browser).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest published day, first N*1000 rows via HTTP Range
  limit=None -> every daily zip in both windows, saved as-is (resumable). Expect roughly 2+ TB uncompressed.
"""

import datetime as dt
import io
from pathlib import Path

from ofd import http

URL = "https://www.sec.gov/dera/data/Public-EDGAR-log-file-data/%d/Qtr%d/log%s.zip"
WINDOWS = [(dt.date(2025, 6, 30), dt.date(2020, 5, 19)), (dt.date(2017, 6, 30), dt.date(2003, 1, 1))]


def _days():
    for hi, lo in WINDOWS:
        d = hi
        while d >= lo:
            yield d
            d -= dt.timedelta(days=1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, days, misses = [], 0, 0, 0
    for d in _days():
        stamp = d.strftime("%Y%m%d")
        url = URL % (d.year, (d.month - 1) // 3 + 1, stamp)
        dest = out_dir / str(d.year) / ("log%s.zip" % stamp)
        try:
            if limit is None:
                if not dest.exists():
                    http.download(url, dest)
                files.append(str(dest))
                days += 1
                continue
            z = http.open_remote_zip(url)
        except http.FetchError as e:
            if e.status in (403, 404):  # not every calendar day has a log file
                misses += 1
                if limit is not None and misses > 15:
                    raise
                continue
            raise
        name = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
        out = out_dir / str(d.year) / ("log%s.csv" % stamp)
        out.parent.mkdir(parents=True, exist_ok=True)
        with z.open(name) as src, open(out, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                if i > limit * 1000:
                    break
                fh.write(line)
                rows += 1
        files.append(str(out))
        days += 1
        break
    return {"files": files[:20], "records": rows, "notes": "%d day(s)" % days}
