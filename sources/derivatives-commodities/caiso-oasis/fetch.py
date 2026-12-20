"""Fetch caiso-oasis: CAISO OASIS public market data (California ISO).

OASIS exposes a keyless REST API, https://oasis.caiso.com/oasisapi/SingleZip, that returns a zip holding one CSV
(resultformat=6). CAISO asks clients to keep to one request per 5 seconds, which the throttle below respects.
Per operating day (GMT 08:00 to 08:00, the Pacific operating day) the fetcher saves three raw zips:
  PRC_LMP   day-ahead market locational marginal prices, all aggregated pricing nodes (grp_type=ALL_APNODES), hourly
  PRC_AS    day-ahead ancillary service clearing prices (regulation, spinning, non-spinning) by region
  SLD_FCST  day-ahead load forecast by TAC area
The same endpoint serves real-time 15-minute LMPs (queryname=PRC_INTVL_LMP, market_run_id=RTM, one hour per request,
about 20 MB per hour compressed to a few MB) and dozens of other query names; add them to QUERIES for a bigger crawl.
Retention differs per query: PRC_LMP ALL_APNODES answers only for roughly the last 39 months (a rolling window; checked
2026-12: first available day 2023-08-31, earlier days return 'No data returned'), PRC_AS about the same, SLD_FCST back
to at least 2010. Errors arrive as a zip holding an XML body, which the fetcher detects and does not store.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest complete operating days, all three queries
  limit=None -> every day back to 2014-04-01 (resumable: finished zips are skipped; a query is dropped after 30 empty days in a row)
"""

import datetime as dt
import io
import re
import time
import zipfile
from pathlib import Path

from ofd import http

BASE = "https://oasis.caiso.com/oasisapi/SingleZip"
QUERIES = {
    "PRC_LMP": {"market_run_id": "DAM", "grp_type": "ALL_APNODES"},
    "PRC_AS": {"market_run_id": "DAM", "anc_type": "ALL", "anc_region": "ALL"},
    "SLD_FCST": {"market_run_id": "DAM"},
}
EARLIEST = dt.date(2014, 4, 1)
MIN_GAP = 5.2


def _error_text(content):
    """OASIS answers errors as a small zip holding an XML body (HTTP 200), so a zip is not proof of data.
    Returns the error description, or None when the zip holds a CSV."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            head = z.read(z.infolist()[0])[:4000]
    except zipfile.BadZipFile:
        return "not a zip: %r" % content[:80]
    if head.lstrip()[:5] != b"<?xml":
        return None
    m = re.search(rb"<m:ERR_DESC>([^<]*)", head)
    return m.group(1).decode("utf-8", "replace") if m else "xml without data"


def _fetch_day(out_dir, day, name, extra):
    """Returns (path or None, status) with status 'ok', 'empty' (no data for that day) or 'error' (try again later)."""
    dest = out_dir / name / ("%s_%s.zip" % (name, day.strftime("%Y%m%d")))
    if dest.exists() and dest.stat().st_size > 0:
        return dest, "ok"
    nxt = day + dt.timedelta(days=1)
    params = dict(
        extra,
        queryname=name,
        version=1,
        resultformat=6,
        startdatetime=day.strftime("%Y%m%dT08:00-0000"),
        enddatetime=nxt.strftime("%Y%m%dT08:00-0000"),
    )
    err = ""
    for attempt in range(3):
        time.sleep(MIN_GAP if attempt == 0 else 20)
        r = http.get(BASE, params=params, retries=3, timeout=180)
        err = _error_text(r.content)
        if err is None:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(r.content)
            return dest, "ok"
        if "No data returned" in err:
            return None, "empty"
        # "GroupZip DownLoad is in Processing" is returned both transiently and for days beyond the retention window
    return None, "empty" if "Processing" in err else "error"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    day = dt.date.today() - dt.timedelta(days=3)
    files, nbytes, days = [], 0, 0
    empty = {n: 0 for n in QUERIES}  # consecutive empty days per query; a query is dropped after 30
    while day >= EARLIEST and (limit is None or days < limit) and any(v < 30 for v in empty.values()):
        got = 0
        for name, extra in QUERIES.items():
            if empty[name] >= 30:
                continue
            p, status = _fetch_day(out_dir, day, name, extra)
            if p:
                files.append(str(p))
                nbytes += p.stat().st_size
                got += 1
                empty[name] = 0
            elif status == "empty":
                empty[name] += 1
        days += 1 if got else 0
        day -= dt.timedelta(days=1)
    return {
        "files": files[:40],
        "records": len(files),
        "notes": "%d zips for %d days, %d bytes compressed; queries dropped for lack of data: %s; oldest day tried %s"
        % (len(files), days, nbytes, [n for n, v in empty.items() if v >= 30], day + dt.timedelta(days=1)),
    }
