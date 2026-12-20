"""Fetch openfema-ipaws-archived-alerts: IPAWS archived alerts: CAP emergency alert messages (text) with event codes and areas.

OpenFEMA keyless file download: https://www.fema.gov/api/open/v1/IpawsArchivedAlerts.jsonl?$filter=...
OpenFEMA publishes every dataset as a downloadable JSON-lines file, and the file endpoint honours $filter and $orderby.
Rows are about 9 KB each (the CAP XML plus parsed copies). Downloading the whole 46 GB as one stream cannot be resumed,
and a plain $skip walk over all 4.9M rows fails (503 once $skip passes roughly 1-2 million). So the fetcher partitions
by the `sent` timestamp (one calendar-month window, bisected until a window holds at most MAX_WINDOW rows) and downloads
each window as one .jsonl file in a single request (about 400 requests in all instead of about 4,900 paged ones).
Each window file is named by its start time, so an interrupted run resumes by skipping files that already exist.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N records of the oldest non-empty window (same request; the stream is cut after N lines)
  limit=None -> every record from 2012-06 to now, window by window, resumable
"""

import datetime
import urllib.parse
from pathlib import Path

from ofd import http

URL = "https://www.fema.gov/api/open/v1/IpawsArchivedAlerts"
MAX_WINDOW = 20000  # bisect a window with more rows than this: about 190 MB per file download
START = datetime.datetime(2012, 6, 1)


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _count(t0, t1):
    flt = "sent ge '%s' and sent lt '%s'" % (_iso(t0), _iso(t1))
    first = http.get_json(URL, params={"$top": 1, "$inlinecount": "allpages", "$select": "id", "$filter": flt}, timeout=120)
    return flt, int(first.get("metadata", {}).get("count") or 0)


def _month_windows():
    now = datetime.datetime.utcnow()
    t = START
    while t <= now:
        nxt = datetime.datetime(t.year + (t.month == 12), t.month % 12 + 1, 1)
        yield t, nxt
        t = nxt


def _windows():
    for t0, t1 in _month_windows():
        stack = [(t0, t1)]
        while stack:
            a, b = stack.pop()
            flt, n = _count(a, b)
            if n == 0:
                continue
            if n > MAX_WINDOW and (b - a) > datetime.timedelta(hours=1):
                mid = a + (b - a) / 2
                mid = mid.replace(microsecond=0)
                stack.extend([(mid, b), (a, mid)])  # (a, mid) is popped first
                continue
            yield a, b, flt, n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, windows = [], 0, 0
    for a, b, flt, n in _windows():
        windows += 1
        dest = out_dir / ("IpawsArchivedAlerts_%s.jsonl" % a.strftime("%Y%m%dT%H%M%S"))
        url = URL + ".jsonl?" + urllib.parse.urlencode({"$filter": flt, "$orderby": "sent,id"})
        if limit is not None:
            want = min(limit - records, n)
            raw = http.get(url, max_bytes=want * 20000 + 20000, timeout=300).content
            lines = raw.decode("utf-8", "replace").splitlines()[:want]
            # drop a final line cut off by max_bytes
            lines = [ln for ln in lines if ln.endswith("}")]
            dest.write_text("".join(ln + "\n" for ln in lines), encoding="utf-8")
            records += len(lines)
        else:
            if not dest.exists():
                http.download(url, dest, timeout=900, retries=6)
            records += n
        files.append(str(dest))
        if limit is not None and records >= limit:
            break
    return {
        "files": files,
        "records": records,
        "notes": "%d time windows (month, bisected when large), one .jsonl download each; published with a 24 h delay" % windows,
    }
