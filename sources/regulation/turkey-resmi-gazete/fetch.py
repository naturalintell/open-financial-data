"""Fetch turkey-resmi-gazete: T.C. Resmi Gazete (Official Gazette of Turkey), daily issues.

Per day:
  https://www.resmigazete.gov.tr/eskiler/YYYY/MM/YYYYMMDD.pdf       whole issue as one text PDF (available from about 2014)
  https://www.resmigazete.gov.tr/eskiler/YYYY/MM/YYYYMMDD.htm       day index (windows-1254 HTML) linking the acts and the notices
  https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/YYYY/MM/YYYYMMDD-N.htm   notices section pages (court, tender, company notices; HTML to about 2018)
Mukerrer (extra) issues have suffixes and are not enumerated here.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N fixed sample days (2014, 2017, 2012, ...), whole-issue PDF capped at 15 MB, index and notice pages
  limit=None -> every day from 2011-01-01 to today (resumable: existing files skipped)
"""

import datetime as dt
import re
from pathlib import Path

from ofd import http

BASE = "https://www.resmigazete.gov.tr"
START = dt.date(2011, 1, 1)
SAMPLE = ["20140312", "20170315", "20120314", "20180314"]


def _days(limit):
    if limit is not None:
        return SAMPLE[: max(1, limit)]
    d, out = dt.date.today(), []
    while d >= START:
        out.append(d.strftime("%Y%m%d"))
        d -= dt.timedelta(days=1)
    return out


def _save(url, dest, max_bytes=None):
    if dest.exists():
        return True
    try:
        http.download(url, dest, max_bytes=max_bytes)
        return True
    except http.FetchError as e:
        if e.status in (403, 404):
            return False
        raise


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, n, nbytes = [], 0, 0
    for d in _days(limit):
        y, m = d[:4], d[4:6]
        idx = out_dir / y / m / (d + ".htm")
        if not _save("%s/eskiler/%s/%s/%s.htm" % (BASE, y, m, d), idx):
            continue
        got = [idx]
        pdf = out_dir / y / m / (d + ".pdf")
        if _save("%s/eskiler/%s/%s/%s.pdf" % (BASE, y, m, d), pdf, max_bytes=15_000_000 if limit is not None else None):
            got.append(pdf)
        html = idx.read_bytes().decode("cp1254", "replace")
        for k in sorted(set(re.findall(r"ilanlar/eskiilanlar/%s/%s/%s-(\d+)\.htm" % (y, m, d), html)), key=int):
            p = out_dir / y / m / ("ilan-%s-%s.htm" % (d, k))
            if _save("%s/ilanlar/eskiilanlar/%s/%s/%s-%s.htm" % (BASE, y, m, d, k), p):
                got.append(p)
        for p in got:
            nbytes += p.stat().st_size
            files.append(str(p))
        n += 1
    return {"files": files, "records": n, "notes": "%d issue days, %d bytes" % (n, nbytes)}
