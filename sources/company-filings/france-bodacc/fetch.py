"""Fetch france-bodacc: BODACC (Bulletin officiel des annonces civiles et commerciales), DILA open data.

All BODACC notices (A: company creations, sales, modifications, collective proceedings; B: insolvency
proceedings; C: deposits of annual accounts) as one Opendatasoft dataset with 51M+ notices since 2008.
The Opendatasoft export endpoint streams a filtered JSON-lines file, so the full run is month by month.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest notices via the export endpoint (order_by dateparution desc)
  limit=None -> every month window from 2008-01 to today into bodacc/YYYY-MM.jsonl (resumable)
"""

import datetime as dt
from pathlib import Path

from ofd import http

EXPORT = "https://bodacc-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/annonces-commerciales/exports/jsonl"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "bodacc").mkdir(parents=True, exist_ok=True)
    if limit is not None:
        dest = out_dir / "bodacc" / "sample.jsonl"
        r = http.get(EXPORT, params={"limit": limit, "order_by": "dateparution desc"}, timeout=180)
        dest.write_bytes(r.content)
        n = r.content.count(b"\n")
        return {"files": [str(dest)], "records": n, "notes": "%d newest notices" % n}
    files = []
    day = dt.date.today().replace(day=1)
    while day.year >= 2008:
        nxt = (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        dest = out_dir / "bodacc" / ("%s.jsonl" % day.strftime("%Y-%m"))
        if not dest.exists() or day == dt.date.today().replace(day=1):
            http.download(
                EXPORT,
                dest,
                params={"where": 'dateparution >= "%s" AND dateparution < "%s"' % (day.isoformat(), nxt.isoformat())},
                resume=False,
                timeout=600,
            )
        files.append(str(dest))
        day = (day - dt.timedelta(days=1)).replace(day=1)
    return {"files": files[:20], "records": None, "notes": "%d monthly files" % len(files)}
